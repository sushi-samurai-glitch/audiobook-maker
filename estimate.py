"""How long a book will take and how much disk space it needs, worked out from its words. No Tk needed, so it is tested.

The audio length comes from the words and pauses. How fast this computer narrates is learned from the chapters it has
narrated (kept in app_state.json as "narrate_rate"), and how fast it puts a book together (levelling the volume and
building the .m4b) from the books it has finished ("finish_rate"); until then typical Apple silicon speeds are
assumed."""
import shutil
from pathlib import Path

import book_settings
import desktop

WORDS_PER_MINUTE = 160  # Kokoro reading at speed 1.0
NARRATE_RATE = 18.0  # minutes of audio narrated per minute: an 18-minute chapter takes about a minute (help.md)
GENTLE_SLOWER = 1.35  # Gentle mode takes about a third longer
FINISH_RATE = 8.0  # minutes of audio levelled and built into the .m4b per minute, until this computer's is learned
LOAD_VOICE = 0.5  # minutes to load the voice before the first paragraph, when anything needs narrating
# Megabytes per minute of audio for each kind of file a book makes.
CHAPTER_WAV = 2.9  # build/: the narrated chapter, 24 kHz 16-bit mono
PARAGRAPH_CACHE = 1.6  # build/paragraphs: every paragraph again, as FLAC
LEVELLED_WAV = 5.3  # build/leveled: the chapter at 44.1 kHz 16-bit mono
M4B = 0.5  # 64 kbps AAC
MP3 = 1.5  # 192 kbps
SPARE = 200  # MB kept free on top, so the Mac isn't left with a full disk


def words(text):
    return len(text.split())


def audio_minutes(paragraphs, speed):
    """Minutes of audio for paragraphs, as audiobook.prepare makes them: (text, pause[, voice]) items."""
    spoken = sum(words(text) for text, *_ in paragraphs) / (WORDS_PER_MINUTE * max(speed, 0.1))
    return spoken + sum(pause for _, pause, *_ in paragraphs) / 60


def narrate_rate():
    """Minutes of audio this computer narrates per minute, outside Gentle mode."""
    rate = book_settings.app_state().get("narrate_rate")
    return float(rate) if isinstance(rate, (int, float)) and 0.5 <= rate <= 500 else NARRATE_RATE


def remember_chapter(audio, took, gentle):
    """A chapter of audio minutes was narrated in took minutes: learn this computer's speed from it."""
    if took < 0.05 or audio < 0.2:  # too short to say anything (mostly the time it took to load the voice)
        return
    rate = audio / took * (GENTLE_SLOWER if gentle else 1)
    known = book_settings.app_state().get("narrate_rate")
    if isinstance(known, (int, float)) and 0.5 <= known <= 500:
        rate = 0.7 * known + 0.3 * rate  # move gently, so one odd chapter doesn't throw it off
    book_settings.update_state(narrate_rate=round(rate, 2))


def learned(key, default):
    rate = book_settings.app_state().get(key)
    return float(rate) if isinstance(rate, (int, float)) and 0.5 <= rate <= 500 else default


def finish_rate():
    """Minutes of audio this computer levels and builds into the .m4b per minute."""
    return learned("finish_rate", FINISH_RATE)


def remember_finish(audio, took):
    """A book of audio minutes was levelled and built in took minutes: learn this computer's speed from it."""
    if took < 0.05 or audio < 1:
        return
    rate = audio / took
    known = book_settings.app_state().get("finish_rate")
    if isinstance(known, (int, float)) and 0.5 <= known <= 500:
        rate = 0.6 * known + 0.4 * rate
    book_settings.update_state(finish_rate=round(rate, 2))


def plan(chapters, made, speed, gentle, mp3=False):
    """For chapters (audiobook.book_plan) of which the numbers in made are narrated already:
    {"audio": minutes of audio in the book, "narrate": minutes narrating will take (with loading the voice),
     "finish": minutes levelling the volume and building the .m4b will take, "total": both,
     "work": megabytes needed in the working folder, "out": megabytes needed in the audiobooks folder}."""
    lengths = [audio_minutes(paragraphs, speed) for _, paragraphs in chapters]
    audio = sum(lengths)
    todo = sum(length for i, length in enumerate(lengths, 1) if i not in made)
    narrate = todo / narrate_rate() * (GENTLE_SLOWER if gentle else 1) + (LOAD_VOICE if todo else 0)
    finish = audio / finish_rate()
    work = todo * (CHAPTER_WAV + PARAGRAPH_CACHE) + audio * LEVELLED_WAV
    out = audio * (M4B + (MP3 if mp3 else 0))
    return {"audio": audio, "narrate": narrate, "finish": finish, "total": narrate + finish, "work": work, "out": out}


def short_time(minutes):
    """'2 hours 5 minutes', '40 minutes', 'under a minute'."""
    minutes = round(minutes)
    if minutes < 1:
        return "under a minute"
    hours, minutes = divmod(minutes, 60)
    parts = [f"{hours} hour{'s' if hours != 1 else ''}"] if hours else []
    if minutes and (not hours or hours < 10):
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    return " ".join(parts)


def size(megabytes):
    return f"{megabytes / 1000:.1f} GB" if megabytes >= 950 else f"{max(round(megabytes), 1)} MB"


def existing(folder):
    """folder, or the nearest folder above it that exists (a working folder may not be made yet)."""
    folder = Path(folder).resolve()
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    return folder


def space_problem(needs, work=".", out="."):
    """Why there isn't room for the book, in words for the window, or None when there is.

    needs: plan()'s result. The working folder and the audiobooks folder may be on different disks."""
    disks = {}  # device: (free MB, MB needed on it)
    for folder, megabytes in ((work, needs["work"]), (out, needs["out"])):
        folder = existing(folder)
        try:
            device, free = folder.stat().st_dev, shutil.disk_usage(folder).free / 1e6
        except OSError:
            continue
        disks[device] = (free, disks.get(device, (free, 0))[1] + megabytes)
    for free, total in disks.values():
        if free < total + SPARE:
            return (f"This book needs about {size(total + SPARE)} of free disk space, and there is only {size(free)}. "
                    f"Empty the {desktop.TRASH} or delete some files, then click Create audiobook again.")
    return None
