"""Where the app keeps its files.

The app works in one folder (the working directory) that holds build/, samples/ and app_state.json, and
saves finished audiobooks in OUT, the audiobooks folder. A copy run from its project folder that already has those files keeps using it,
as it always has. A fresh copy (and a packaged app, which can't write inside itself) uses the usual places instead:
the app data folder for its own files and Music/Audiobook Maker for the audiobooks.

The user can choose another audiobooks folder (Settings, or Save to on the Create step); it is kept in
app_state.json as "audiobooks_folder". Only new audiobooks go there: each book remembers where its own file was saved.

Until configure() runs (in tests and on the command line), everything is relative to the current folder."""
import os
from pathlib import Path

APP_NAME = "Audiobook Maker"
OUT = Path("out")  # finished audiobooks, MP3 folders and check reports: the audiobooks folder in use
DEFAULT_OUT = Path("out")  # the audiobooks folder when none was chosen; the library looks for audiobooks only here
OUT_KEY = "audiobooks_folder"  # in app_state.json: the folder the user chose, or None for DEFAULT_OUT


def configure(project):
    """Choose the working folder and OUT for the app, and change into the working folder. Returns the working folder."""
    global DEFAULT_OUT
    project = Path(project).resolve()
    if any((project / name).exists() for name in ("app_state.json", "out", "build")):
        work, DEFAULT_OUT = project, Path("out")
    else:
        import platformdirs

        work = Path(platformdirs.user_data_dir(APP_NAME, appauthor=False))
        DEFAULT_OUT = Path(platformdirs.user_music_dir()) / APP_NAME
    work.mkdir(parents=True, exist_ok=True)
    os.chdir(work)
    import book_settings

    use_out(book_settings.app_state().get(OUT_KEY))
    return work


def use_out(folder):
    """Save new audiobooks in folder (None, or anything that isn't a full path: the default folder)."""
    global OUT
    OUT = Path(folder) if isinstance(folder, str) and folder and Path(folder).is_absolute() else DEFAULT_OUT


def choose_out(folder):
    """The user chose folder as the audiobooks folder (None: back to the default). Kept for the next launch."""
    import book_settings

    folder = str(Path(folder).resolve()) if folder else None
    if folder and Path(folder) == DEFAULT_OUT.resolve():
        folder = None
    use_out(folder)
    book_settings.update_state(**{OUT_KEY: folder})


def is_default_out():
    return OUT.resolve() == DEFAULT_OUT.resolve()


def out_problem(folder=None):
    """Why audiobooks can't be saved in folder (OUT if None), in words for the window, or None if they can.

    The default folder is made if it is missing. A folder the user chose must already exist: if it doesn't, it is
    usually on a drive that isn't plugged in, and making it would only hide that. Writing a small test file also
    brings up the macOS permission prompt now, for Desktop, Documents or a drive, rather than hours later."""
    folder = Path(OUT if folder is None else folder)
    if folder.resolve() == DEFAULT_OUT.resolve():
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return f"The folder {label(folder)} can't be made ({e.strerror or e})."
    if not folder.is_dir():
        return f"The folder {label(folder)} isn't there. If it's on a drive, plug the drive in."
    test = folder / ".audiobook-maker-test"
    try:
        test.write_bytes(b"")
        test.unlink()
    except OSError:
        return f"Audiobook Maker isn't allowed to save in {label(folder)}."
    return None


def log_file():
    """Where the app writes its log (app.log): the system's usual place for logs, which a packaged app can write to.
    ~/Library/Logs/Audiobook Maker on a Mac (Console can open it), the app's Logs folder in AppData on Windows."""
    import platformdirs

    return Path(platformdirs.user_log_dir(APP_NAME, appauthor=False)) / "app.log"


LOG_LIMIT = 5_000_000  # bytes; a bigger log is moved to app.log.1 at launch, replacing the one before


def rotate_log(log=None):
    """Keep the log from growing without limit: past LOG_LIMIT, start a fresh one and keep one old copy."""
    log = Path(log or log_file())
    try:
        if log.stat().st_size > LOG_LIMIT:
            log.replace(log.with_name(log.name + ".1"))
    except OSError:  # no log yet
        pass


def label(folder):
    """A folder or file in words for the window: ~/Music/Audiobook Maker rather than the full path."""
    folder = Path(folder).resolve()
    home = Path.home()
    return f"~/{folder.relative_to(home)}" if folder.is_relative_to(home) else str(folder)


def out_label():
    """Where new audiobooks are saved, in words for the window."""
    return label(OUT)
