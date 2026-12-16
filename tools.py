"""The outside programs the app runs: FFmpeg and ffprobe.

Every call goes through here so that one place decides which copy is used (a copy bundled next to the app wins over
one installed on the computer) and so that, on Windows, no black console window flashes up for each call."""
import shutil
import subprocess
import sys
import weakref
from pathlib import Path

# On Windows a program started from a windowless app opens its own console window unless told not to.
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}

MISSING_FFMPEG = ("FFmpeg isn't installed, and Audiobook Maker needs it to put the audiobook together. "
                  + ("Install it with Homebrew (brew install ffmpeg) and open the app again."
                     if sys.platform == "darwin" else
                     "Install it (winget install Gyan.FFmpeg) and open the app again." if sys.platform == "win32" else
                     "Install it with your package manager and open the app again."))


def _bundled_dirs():
    """Folders a packaged app keeps its own FFmpeg in: next to the executable, or in PyInstaller's unpack folder."""
    dirs = []
    if getattr(sys, "frozen", False):
        dirs.append(Path(sys.executable).parent)
        if hasattr(sys, "_MEIPASS"):
            dirs.append(Path(sys._MEIPASS))
    return dirs


def find(name):
    """The full path of an outside program (ffmpeg or ffprobe), or None if it can't be found."""
    exe = f"{name}.exe" if sys.platform == "win32" else name
    for folder in _bundled_dirs():
        if (folder / exe).is_file():
            return str(folder / exe)
    return shutil.which(name)


def missing():
    """The names of the programs the app needs but can't find, e.g. ["ffmpeg", "ffprobe"]; empty when all is well."""
    return [name for name in ("ffmpeg", "ffprobe") if not find(name)]


def cmd(args):
    """args with its first item (a program name) replaced by the full path to use, if one is found."""
    return [find(args[0]) or args[0], *args[1:]]


_running = weakref.WeakSet()  # every FFmpeg or ffprobe started, so stop_all can end those still running


def run(args, input=None, capture_output=False, timeout=None, check=False, cancel=None, **kwargs):
    """subprocess.run for FFmpeg or ffprobe, without a console window on Windows.

    cancel: a threading.Event; once it is set, the program is stopped and Stopped is raised."""
    if capture_output:
        kwargs["stdout"] = kwargs["stderr"] = subprocess.PIPE
    with popen(args, stdin=subprocess.PIPE if input is not None else None, **kwargs) as proc:
        try:
            if cancel is None:
                out, err = proc.communicate(input, timeout=timeout)
            else:
                out, err = wait(proc, cancel, input)
        except BaseException:
            proc.kill()
            proc.wait()
            raise
    if check and proc.returncode:
        raise subprocess.CalledProcessError(proc.returncode, args, out, err)
    return subprocess.CompletedProcess(args, proc.returncode, out, err)


class Stopped(Exception):
    """The program was stopped because the run was cancelled."""


def wait(proc, cancel, input=None):
    """Wait for proc, checking cancel twice a second; stop proc and raise Stopped once it is set."""
    first = True
    while True:
        if cancel.is_set():
            proc.kill()
            proc.wait()
            raise Stopped
        try:
            return proc.communicate(input if first else None, timeout=0.5)
        except subprocess.TimeoutExpired:
            first = False


def popen(args, **kwargs):
    """subprocess.Popen for FFmpeg or ffprobe, without a console window on Windows.

    Text output is read as UTF-8 (what FFmpeg writes), not in the computer's own encoding: on Windows that is
    usually cp1252, which fails on, or garbles, chapter titles and file names outside plain English letters.
    A byte that isn't UTF-8 becomes � instead of stopping the run."""
    if (kwargs.get("text") or kwargs.get("universal_newlines")) and not kwargs.get("encoding"):
        kwargs["encoding"] = "utf-8"
        kwargs.setdefault("errors", "replace")
    proc = subprocess.Popen(cmd(args), **NO_WINDOW, **kwargs)
    _running.add(proc)
    return proc


def stop_all():
    """End every FFmpeg the app started that is still running (the app is quitting)."""
    for proc in list(_running):
        if proc.poll() is None:
            proc.kill()
