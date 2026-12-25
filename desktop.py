"""What differs between macOS, Windows and Linux: opening files, showing them in the file manager, and their names."""
import os
import subprocess
import sys
from pathlib import Path

IS_MAC = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"
MOD_KEY = "Command" if IS_MAC else "Control"  # for Tk key bindings, e.g. <Command-Return>
MOD = "⌘" if IS_MAC else "Ctrl+"  # in words, e.g. ⌘F
SELECT_ALL = "⌘A" if IS_MAC else "Ctrl+A"
FILE_MANAGER = "Finder" if IS_MAC else "Explorer" if IS_WINDOWS else "the file manager"
TEXT_EDITOR = "TextEdit" if IS_MAC else "Notepad" if IS_WINDOWS else "your text editor"
TRASH = "Recycle Bin" if IS_WINDOWS else "Trash"  # where Delete moves files
VENV_PYTHON = r".venv\Scripts\python.exe" if IS_WINDOWS else ".venv/bin/python"


def open_text(path):
    """Open a text file in the default text editor."""
    path = str(path)
    if IS_MAC:
        subprocess.run(["open", "-t", path], check=False)
    elif IS_WINDOWS:
        os.startfile(path)  # noqa: S606  (the file's default app; Notepad for .txt)
    else:
        subprocess.run(["xdg-open", path], check=False)


OPEN_AUDIOBOOK = "Open in Books" if IS_MAC else "Open"  # the button that opens a finished audiobook


def open_audiobook(path):
    """Open the .m4b in Apple Books on a Mac (it is added to the Books library), else in its default app."""
    path = str(path)
    if IS_MAC:
        subprocess.run(["open", "-a", "Books", path], check=False)
    elif IS_WINDOWS:
        os.startfile(path)  # noqa: S606  (the default app for .m4b)
    else:
        subprocess.run(["xdg-open", path], check=False)


def notify(title, message):
    """Show a notification with a short sound (macOS Notification Center, or notify-send on Linux)."""
    if IS_MAC:
        quote = lambda text: '"' + one_line(text).replace("\\", "\\\\").replace('"', '\\"') + '"'
        script = f"display notification {quote(message)} with title {quote(title)} sound name \"Glass\""
        subprocess.Popen(["osascript", "-e", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif not IS_WINDOWS:
        subprocess.Popen(["notify-send", title, message], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def one_line(text):
    """A notification is one line, and a line break would end the AppleScript string early."""
    return " ".join(str(text).split())


def bounce(window):
    """Bounce the Dock icon until the app is clicked (macOS); elsewhere a beep."""
    if IS_MAC:
        window.attributes("-notify", True)  # stops by itself when the app comes to the front
    else:
        window.bell()


def reveal(path):
    """Show the file or folder in Finder (or Explorer, or the file manager)."""
    path = Path(path)
    if IS_MAC:
        subprocess.run(["open", "-R", str(path)], check=False)
    elif IS_WINDOWS:
        subprocess.run(["explorer", f"/select,{path}"], check=False)
    else:
        subprocess.run(["xdg-open", str(path if path.is_dir() else path.parent)], check=False)  # a folder opens itself


def install_hint(package):
    """How to install an optional package, in words for the log."""
    shell = "PowerShell" if IS_WINDOWS else "Terminal"
    return f"In {shell}, in the project folder, run: uv pip install --python {VENV_PYTHON} {package}"
