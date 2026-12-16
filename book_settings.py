"""Remember each book's voice, settings, title, author and cover in its chapters folder, and the last book opened."""
import json
import re
import threading
from pathlib import Path

BOOK_FILE = "audiobook-settings.json"  # saved in the chapters folder, next to the chapter files
PRONUNCIATIONS_FILE = "pronunciations.txt"  # word = how to say it, in the chapters folder; never read as a chapter
WHO_SAID_WHAT = "who said what.txt"  # the Cast window's list of who says each line; never read as a chapter
NOT_CHAPTERS = {PRONUNCIATIONS_FILE, WHO_SAID_WHAT}  # the app's own .txt files in a chapters folder
CHAPTER_TYPES = (".md", ".txt")
APP_STATE = Path("app_state.json")  # in the project folder: which book to open at launch

# Allowed range of each slider; values outside are clamped, so a hand-edited file can't break the app.
RANGES = {
    "speed": (0.5, 2.0),
    "paragraph_pause": (0.0, 2.0),
    "title_pause": (0.0, 3.0),
}


def read_json(path):
    """The file's JSON object, or {} if it is missing, unreadable or not an object."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path, data):
    path = Path(path)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def clean(data, voices):
    """Keep only valid settings: known voices, numbers in range, a cover that still exists.

    Returns (settings, problems), where problems lists what was dropped, in words for the log."""
    settings, problems = {}, []
    voice_a, voice_b = data.get("voice_a"), data.get("voice_b")
    if voice_a in voices:
        settings["voice_a"] = voice_a
        settings["voice_b"] = voice_b if voice_b in voices and voice_b != voice_a else None
    for name, (low, high) in RANGES.items():
        value = data.get(name)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            settings[name] = round(min(max(float(value), low), high), 2)
    if isinstance(data.get("cast"), dict):
        c = data["cast"]
        settings["cast"] = {"enabled": c.get("enabled") is True,
                            "dialogue": c.get("dialogue") if c.get("dialogue") in voices else None,
                            "voices": {str(name): voice for name, voice in (c.get("voices") or {}).items()
                                       if voice in voices} if isinstance(c.get("voices"), dict) else {}}
    for name in ("title", "author"):
        if isinstance(data.get(name), str):
            settings[name] = data[name]
    path = data.get("cover")
    if isinstance(path, str) and path and not Path(path).is_file():
        problems.append(f"The saved cover image is missing: {path}")
    settings["cover"] = path if isinstance(path, str) and path and Path(path).is_file() else None
    return settings, problems


def load_book(folder, voices):
    """(settings, problems) for the book in folder; settings is {} if it was never saved."""
    data = read_json(Path(folder) / BOOK_FILE)
    return clean(data, voices) if data else ({}, [])


def save_book(folder, settings):
    if Path(folder).is_dir():
        # Kept as they are: the chapters left out in Browse, the file name claimed by library.claim_output, where
        # the audiobook was saved (library.record_output).
        saved = read_json(Path(folder) / BOOK_FILE)
        kept = {name: saved[name] for name in ("skip", "output", "saved") if saved.get(name)}
        write_json(Path(folder) / BOOK_FILE, {**settings, **kept})


def is_chapter(path):
    """True for a file that can be a chapter: .md or .txt, but not pronunciations.txt or a hidden file."""
    path = Path(path)
    return (path.suffix.lower() in CHAPTER_TYPES and path.name.lower() not in NOT_CHAPTERS
            and not path.name.startswith("."))


def natural_key(name):
    """A sort key that orders names the way Finder does: numbers inside a name count as numbers, so
    "Chapter 2" comes before "Chapter 10", and capital letters don't come first."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.casefold()) for part in re.split(r"(\d+)", name) if part]


def all_chapter_files(folder):
    """Every chapter file in folder in reading order (see natural_key), including any left out when the chapters
    were chosen."""
    folder = Path(folder)
    return sorted((f for f in folder.iterdir() if f.is_file() and is_chapter(f)),
                  key=lambda f: (natural_key(f.name), f.name)) if folder.is_dir() else []


def chapter_files(folder):
    """The book's chapters in reading order: the chapter files in folder, minus any left out when they were chosen."""
    folder = Path(folder)
    skip = read_json(folder / BOOK_FILE).get("skip")
    skip = {name for name in skip if isinstance(name, str)} if isinstance(skip, list) else set()
    return [f for f in all_chapter_files(folder) if f.name not in skip]


def read_text(path):
    """A chapter or pronunciations file as text, whatever it was saved as.

    A file that starts with a UTF-32 or UTF-16 byte order mark is read as that (UTF-32 first, since its little-endian
    mark starts with UTF-16's); a cut-off last character becomes a replacement mark instead of an error. Otherwise
    UTF-8 is tried (a byte order mark, which Windows Notepad adds, is dropped), and anything else is read as
    Windows-1252, the usual encoding of older Windows files."""
    data = Path(path).read_bytes()
    if data.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        text = data.decode("utf-32", errors="replace")
    elif data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def choose_chapters(folder, names):
    """Narrate only the chapter files named; the folder's other chapter files are skipped. Choosing all clears it.
    Files added to the folder later are read too, since only the left-out ones are remembered."""
    folder = Path(folder)
    names = set(names)
    skip = [f.name for f in all_chapter_files(folder) if f.name not in names]
    data = read_json(folder / BOOK_FILE)
    data.pop("skip", None)
    if skip:
        data["skip"] = skip
    if data or (folder / BOOK_FILE).exists():
        write_json(folder / BOOK_FILE, data)


COVER_FILE = "cover.jpg"  # the book's own copy of its cover, in the chapters folder
COVER_MAX = 2400  # pixels; bigger covers are made smaller, which Books doesn't need and the file doesn't want


def keep_cover(folder, path):
    """Copy the chosen cover into the chapters folder as cover.jpg, a JPEG at most COVER_MAX pixels across, so moving
    or deleting the original never loses it. Returns the copy's path (the same path if it already is the copy)."""
    from PIL import Image, ImageOps

    target, source = Path(folder) / COVER_FILE, Path(path)
    if source.resolve() == target.resolve():
        return target
    with Image.open(source) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((COVER_MAX, COVER_MAX))
    tmp = target.with_name("cover.part.jpg")
    image.save(tmp, "JPEG", quality=90)
    tmp.replace(target)
    return target


def set_skipped(folder, name, skip):
    """Tick or untick one chapter on the Book step: skip (or narrate again) the chapter file called name."""
    folder = Path(folder)
    data = read_json(folder / BOOK_FILE)
    skipped = [n for n in data.get("skip") or [] if isinstance(n, str) and n != name]
    if skip:
        skipped.append(name)
    data.pop("skip", None)
    if skipped:
        data["skip"] = skipped
    write_json(folder / BOOK_FILE, data)


_state_lock = threading.Lock()


def app_state():
    """Everything in app_state.json, as a dict ({} when it is missing or unreadable)."""
    return read_json(APP_STATE)


def update_state(**changes):
    """Change some keys of app_state.json and keep the rest. All writes to it go through here, one at a time,
    so two changes made close together never undo each other."""
    with _state_lock:
        write_json(APP_STATE, {**read_json(APP_STATE), **changes})


def last_folder():
    folder = app_state().get("last_folder")
    return folder if isinstance(folder, str) and Path(folder).is_dir() else None


def remember_folder(folder):
    update_state(last_folder=str(folder))


def forget_folder():
    update_state(last_folder=None)


def gentle():
    """Whether gentle mode is on; a setting for this Mac rather than for one book, and on unless turned off."""
    return app_state().get("gentle") is not False


def remember_gentle(on):
    update_state(gentle=bool(on))


LARGER_TEXT = 1.15  # how much bigger Larger text makes everything


def larger_text():
    """Whether the window is drawn larger, for easier reading; off unless turned on in Settings."""
    return app_state().get("larger_text") is True


def remember_larger_text(on):
    update_state(larger_text=bool(on))


def notify_when_done():
    """Whether to say when a book finishes or stops (a notification, a sound, the Dock icon); on unless turned off."""
    return app_state().get("notify") is not False


def remember_notify(on):
    update_state(notify=bool(on))
