"""Getting back on track after the app closed in the middle of something: a crash, a power cut, a forced quit.

- An audiobook that was being made when the app closed is noticed at the next launch (see unfinished).
- Half-written files the app was making when it closed are deleted at launch (see remove_part_files).
- An error on a background thread is written to app.log and reported (see catch_errors), and a hard crash of
  Python itself leaves its details in app.log too (see record_hard_crashes)."""
import faulthandler
import os
import sys
import threading
import time
import traceback
from contextlib import suppress
from pathlib import Path

import book_settings

RUN_KEY = "unfinished_run"  # in app_state.json: the audiobook being made, until the run ends in a way the app sees


def run_started(folder, title):
    """An audiobook is being made from the chapters in folder: remember it until run_ended."""
    book_settings.update_state(**{RUN_KEY: {"folder": str(folder), "title": title, "started": time.time()}})


def run_ended():
    """The run finished, was cancelled or stopped with an error the app showed: nothing to tell next time."""
    book_settings.update_state(**{RUN_KEY: None})


def unfinished():
    """The audiobook that was being made when the app last closed, as {"folder", "title", "started"}, or None.

    A run whose chapters folder is gone (or a broken entry) is forgotten, since there is nothing to carry on with."""
    run = book_settings.app_state().get(RUN_KEY)
    if run is None:
        return None
    folder = run.get("folder") if isinstance(run, dict) else None
    if not isinstance(folder, str) or not folder or not Path(folder).is_dir():
        run_ended()
        return None
    title = run.get("title")
    return {**run, "title": title if isinstance(title, str) and title.strip() else Path(folder).name}


def remove_part_files(build):
    """Delete the half-written files (.part) left in build when the app closed mid-run: saved paragraphs, chapter
    WAVs and levelled chapters. Finished ones are kept. Returns how many were deleted. Only call it while nothing is
    being narrated, since a run writes its files as .part first."""
    count = 0
    if not Path(build).is_dir():
        return count
    for folder, _, names in os.walk(build):
        for name in names:
            if name.endswith(".part"):
                with suppress(OSError):
                    os.unlink(os.path.join(folder, name))
                    count += 1
    return count


def record_hard_crashes(stream):
    """When Python itself crashes (a segmentation fault in the audio or GUI libraries), write where each thread was
    to stream, which must be a real file (app.log, or the console). Keep it open for as long as the app runs.
    Returns whether it could be turned on."""
    if stream is None:
        return False
    try:
        faulthandler.enable(file=stream, all_threads=True)
    except (AttributeError, OSError, ValueError):  # a stream with no file behind it
        return False
    return True


def catch_errors(report):
    """Write any error nobody else caught to the log with its full details, and call report(message) with a line
    for the window. An error on a background thread is caught too. report is called on that thread, so it must not
    touch the window itself (gui.py puts the message on the App's queue)."""
    def handle(exc_type, exc, tb):
        if issubclass(exc_type, (SystemExit, KeyboardInterrupt)):
            return
        with suppress(Exception):  # reporting an error must never raise another
            traceback.print_exception(exc_type, exc, tb)
        with suppress(Exception):
            report(f"Unexpected error: {exc}")

    sys.excepthook = handle
    threading.excepthook = lambda args: handle(args.exc_type, args.exc_value, args.exc_traceback)
