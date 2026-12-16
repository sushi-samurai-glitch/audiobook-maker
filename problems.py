"""The reason a preview or audiobook failed, in one plain sentence for the red banner. No Tk needed, so it is tested.

The full error stays in the log (Show details) and in app.log."""
import re

REASONS = [
    (r"No space left on device|Errno 28|ENOSPC|disk is full", "The disk is full."),
    (r"Permission denied|Operation not permitted|Errno 13|Errno 1\b",
     "The app wasn't allowed to write a file it needed. Check the audiobooks folder in Settings."),
    (r"out of memory|MPS backend out of memory|MemoryError|Cannot allocate memory",
     "The computer ran out of memory. Close some other apps and try again."),
    (r"No such file or directory: '?ffmpeg|ffmpeg.*not found", "FFmpeg couldn't be found."),
    (r"Command '\[.*ffmpeg|returned non-zero exit status", "FFmpeg couldn't finish the audio file."),
    (r"Input/output error|Errno 5\b", "A file couldn't be read or written. If the book is on a drive, check it's plugged in."),
    (r"No such file or directory|Errno 2\b", "A file the book needs has been moved or deleted."),
]


def plain_reason(message):
    """One sentence for the banner: a known problem in plain words, else the error itself, shortened."""
    for pattern, reason in REASONS:
        if re.search(pattern, message, re.I):
            return reason
    first = message.removeprefix("Error: ").strip().splitlines()[0] if message.strip() else "Unknown error"
    first = first[:1].upper() + first[1:]
    first = first if len(first) <= 140 else first[:139] + "…"
    return first if first.endswith((".", "!", "?", "…")) else first + "."
