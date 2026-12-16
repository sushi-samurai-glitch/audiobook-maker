"""The books in the library pane: chapters folders the app has opened, and finished .m4b files found in out/.

out/ here means the audiobooks folder (paths.OUT). A book's settings record where its finished .m4b was saved
("saved"), so changing the audiobooks folder later never loses books made before. Only the default audiobooks folder
is searched for audiobooks the library doesn't know: a folder the user chose may hold other people's audiobooks.

Kept in app_state.json as a list of entries:
  folder    the chapters folder (None for an .m4b found in out/ whose folder isn't known)
  m4b       the .m4b file, only for those found-in-out/ books
  name      a name given with Rename; None shows the book's title
  pinned, archived, opened (when it was last opened, for the order)"""
import os
import re
import time
from pathlib import Path

import audiobook
import book_settings
import desktop
import paths



def load():
    books = book_settings.app_state().get("books")
    if not isinstance(books, list):
        return []
    clean = []
    for b in books:
        if not isinstance(b, dict) or not (isinstance(b.get("folder"), str) or isinstance(b.get("m4b"), str)):
            continue
        clean.append({"folder": b.get("folder") if isinstance(b.get("folder"), str) else None,
                      "m4b": b.get("m4b") if isinstance(b.get("m4b"), str) else None,
                      "name": b.get("name") if isinstance(b.get("name"), str) and b.get("name").strip() else None,
                      "pinned": b.get("pinned") is True, "archived": b.get("archived") is True,
                      "opened": b.get("opened") if isinstance(b.get("opened"), (int, float)) else 0})
    return clean


def save(books):
    book_settings.update_state(books=books)


def key(book):
    return book["folder"] or book["m4b"]


def find(books, book_key):
    return next((b for b in books if key(b) == book_key), None)


def add_folder(folder, now=time.time):
    """Put the chapters folder in the library (or mark it opened now); returns its key."""
    folder = str(Path(folder).resolve())
    books = load()
    book = find(books, folder)
    if not book:
        book = {"folder": folder, "m4b": None, "name": None, "pinned": False, "archived": False, "opened": 0}
        books.append(book)
    book["opened"] = now()
    save(books)
    return folder


def update(book_key, **changes):
    books = load()
    book = find(books, book_key)
    if book:
        book.update(changes)
        save(books)


def book_title(book):
    """The title the .m4b is named after: the one typed in the Book card, else the folder name (as in gui.render_args)."""
    if book["folder"]:
        title = book_settings.read_json(Path(book["folder"]) / book_settings.BOOK_FILE).get("title")
        return title.strip() if isinstance(title, str) and title.strip() else Path(book["folder"]).name
    return Path(book["m4b"]).stem


def display_name(book):
    return book["name"] or book_title(book)


def output_name(book):
    """The name the book's files in out/ share (see audiobook.out_name): the one claimed when it was last created,
    else its title made safe for a file name."""
    if book["m4b"]:
        return Path(book["m4b"]).stem
    name = book_settings.read_json(Path(book["folder"]) / book_settings.BOOK_FILE).get("output")
    return name if isinstance(name, str) and name and name == audiobook.safe_name(name, cut=False) else audiobook.safe_name(book_title(book))


def same_file(a, b):
    """Whether a and b are one file. On a Mac or Windows disk "the hobbit.m4b" and "The Hobbit.m4b" are, though
    their resolved paths still differ in capitals."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


SAVED = "saved"  # in the book's settings: the full path of its finished .m4b, written when it is created


def saved_file(folder):
    """Where the book in folder last saved its audiobook, if that file is still there; else None."""
    saved = book_settings.read_json(Path(folder) / book_settings.BOOK_FILE).get(SAVED)
    return Path(saved) if isinstance(saved, str) and saved and Path(saved).is_file() else None


def record_output(folder, m4b):
    """The book in folder has just saved its audiobook as m4b: remember where."""
    settings_file = Path(folder) / book_settings.BOOK_FILE
    data = book_settings.read_json(settings_file)
    if Path(folder).is_dir() and data.get(SAVED) != str(Path(m4b).resolve()):
        book_settings.write_json(settings_file, {**data, SAVED: str(Path(m4b).resolve())})


def output(book, out=None):
    """The book's finished .m4b, whether or not it exists yet: where it was saved, else where it would be saved in out."""
    out = paths.OUT if out is None else Path(out)
    if book["m4b"]:
        return Path(book["m4b"])
    name = f"{output_name(book)}.m4b"
    saved = saved_file(book["folder"])
    return saved if saved and saved.name == name else Path(out) / name


def planned_output(folder, title, out=None):
    """Where creating the book would save it, for the Create step: the name it has claimed while it still fits the
    title (as claim_output keeps it), else the title made safe. Changes nothing."""
    out = paths.OUT if out is None else Path(out)
    base = audiobook.safe_name(title)
    current = book_settings.read_json(Path(folder) / book_settings.BOOK_FILE).get("output") if folder else None
    keep = isinstance(current, str) and re.fullmatch(re.escape(base) + r"( \(\d+\))?", current)
    return Path(out) / f"{current if keep else base}.m4b"


def claim_output(folder, title, out=None):
    """Choose the name the book in folder creates its files under, one that no other book in the library uses, and
    remember it in the book's settings. Two books with the same title get "Title" and "Title (2)", so creating one
    never overwrites the other's audiobook, and deleting one never takes the other's with it."""
    out = paths.OUT if out is None else Path(out)
    folder = str(Path(folder).resolve())
    base = audiobook.safe_name(title)
    settings_file = Path(folder) / book_settings.BOOK_FILE
    data = book_settings.read_json(settings_file)
    current = data.get("output")
    mine = f"{current if isinstance(current, str) and current else base}.m4b".lower()
    taken = set()
    # The book's own audiobook, which creating it again may replace: where it was saved, else (books made before
    # that was recorded) the file it claimed in out, or in the default folder the file named after its title.
    saved = saved_file(folder)
    if saved:
        mine_now = saved.resolve()
    elif isinstance(current, str) and current:
        mine_now = (Path(out) / f"{current}.m4b").resolve()
    elif Path(out).resolve() == paths.DEFAULT_OUT.resolve():
        mine_now = (Path(out) / f"{base}.m4b").resolve()
    else:
        mine_now = None
    for b in load():
        if key(b) == folder:
            continue
        name = output(b, out).name.lower()
        claimed = b["m4b"] or isinstance(book_settings.read_json(Path(b["folder"]) / book_settings.BOOK_FILE).get("output"), str)
        # A book that never claimed a name only holds one once its audiobook exists. Books made before names were
        # claimed may share a file: the first to be created again keeps it, and the other moves to "Title (2)".
        if claimed or (output(b, out).is_file() and name != mine):
            taken.add(name)

    def free(name):
        """No other book uses the name, and no file the app didn't make for this book has it in out (a folder
        the user chose may already hold an audiobook of the same name, which must never be overwritten)."""
        target = Path(out) / f"{name}.m4b"
        return f"{name}.m4b".lower() not in taken and (not target.exists() or target.resolve() == mine_now or
                                                         (mine_now is not None and same_file(target, mine_now)))

    # Keep the name already claimed while it still belongs to this title and no other book has taken it.
    if isinstance(current, str) and re.fullmatch(re.escape(base) + r"( \(\d+\))?", current) \
            and free(current):
        return current
    name, n = base, 2
    while not free(name):
        name, n = f"{base} ({n})", n + 1
    if name != current:
        changes = {"output": name}
        if isinstance(current, str) and current:
            # The finished files are renamed where they are, which may be an earlier audiobooks folder.
            where = saved.parent if saved and saved.stem == current else Path(out)
            rename_output(where, current, name)
            if data.get(SAVED) and (where / f"{name}.m4b").is_file():
                changes[SAVED] = str((where / f"{name}.m4b").resolve())
        book_settings.write_json(settings_file, {**data, **changes})
    return name


def rename_output(out, old, new):
    """The book's title changed: give its finished files in out the new name, so creating it again replaces them
    rather than leaving the old audiobook behind as a second book. Where playback stopped moves with the .m4b.
    A file that can't be renamed is left as it was; the book is then simply created under the new name."""
    out = Path(out)
    for ending in (".m4b", " (MP3)", " - check report.txt"):
        source, target = out / f"{old}{ending}", out / f"{new}{ending}"
        if not source.exists() or (target.exists() and not same_file(source, target)):
            continue
        try:
            if old.lower() == new.lower():
                # Only the capitals change. A Mac or Windows disk sees one file under both names, so it goes
                # through a name of its own first.
                step = out / f"{old}{ending}.renaming"
                source.rename(step)
                try:
                    step.rename(target)
                except OSError:
                    step.rename(source)
                    raise
            else:
                source.rename(target)
        except OSError:
            continue
        if ending == ".m4b":
            state = book_settings.app_state()
            positions = state.get("positions") if isinstance(state.get("positions"), dict) else {}
            if str(source.resolve()) in positions:
                positions[str(target.resolve())] = positions.pop(str(source.resolve()))
                book_settings.update_state(positions=positions)


def status(book, out=None):
    """One short line under the book's name."""
    out = paths.OUT if out is None else Path(out)
    if book["folder"] and not Path(book["folder"]).is_dir():
        return "Folder not found"
    count = len(book_settings.chapter_files(book["folder"])) if book["folder"] else 0
    chapters = f" · {count} chapter{'s' if count != 1 else ''}" if count else ""
    if output(book, out).is_file():
        return "Finished" + chapters
    return "Draft" + chapters


def discover(out=None):
    """Add finished .m4b files in the default audiobooks folder that no book in the library made, and drop those whose
    file is gone. A folder the user chose isn't searched: it may hold audiobooks the app didn't make, which Delete
    would then send to the Trash."""
    out = paths.DEFAULT_OUT if out is None else Path(out)
    books = load()
    made = {output(b, out).resolve() for b in books if b["folder"]}
    books = [b for b in books if b["folder"] or (Path(b["m4b"]).is_file() and Path(b["m4b"]).resolve() not in made)]
    known = {Path(b["m4b"]).resolve() for b in books if b["m4b"]}
    for m4b in sorted(Path(out).glob("*.m4b")) if Path(out).is_dir() else []:
        path = m4b.resolve()
        if path not in made and path not in known:
            books.append({"folder": None, "m4b": str(path), "name": None, "pinned": False, "archived": False,
                          "opened": m4b.stat().st_mtime})
    save(books)


def sections(books):
    """(pinned, recent, archived), each with the most recently opened first."""
    books = sorted(books, key=lambda b: b["opened"], reverse=True)
    return ([b for b in books if b["pinned"] and not b["archived"]],
            [b for b in books if not b["pinned"] and not b["archived"]],
            [b for b in books if b["archived"]])


def audio_files(book, out=None):
    """What Delete always moves to the Trash: the .m4b, its MP3 folder and check report, and the book's saved narration."""
    m4b = output(book, out)
    found = [m4b, m4b.with_name(f"{m4b.stem} (MP3)"), m4b.with_name(f"{m4b.stem} - check report.txt")]
    if book["folder"]:
        found.append(audiobook.book_folder(book["folder"]))
    return [p for p in found if p.exists()]


def delete(book_key, chapters_too=False, out=None, trash=None):
    """Move the book's audio (and its chapters folder, if asked) to the Trash and drop it from the library.

    Returns the paths moved. Stops at the first one that can't be moved, leaving the book in the library."""
    out = paths.OUT if out is None else Path(out)
    if trash is None:
        from send2trash import send2trash as trash
    books = load()
    book = find(books, book_key)
    if not book:
        return []
    found = audio_files(book, out)
    if chapters_too and book["folder"] and Path(book["folder"]).is_dir():
        found.append(Path(book["folder"]))
    for path in found:
        trash(str(path))
    remember = book_settings.app_state()
    positions = remember.get("positions") if isinstance(remember.get("positions"), dict) else {}
    positions.pop(str(output(book, out).resolve()), None)
    save([b for b in books if key(b) != book_key])
    book_settings.update_state(positions=positions)
    return found


reveal = desktop.reveal  # Show in Finder (or Explorer)


def position(path):
    """Where playback of this file stopped last time, in seconds (0 if never played)."""
    seconds = book_settings.app_state().get("positions", {}).get(str(Path(path).resolve()))
    return float(seconds) if isinstance(seconds, (int, float)) else 0.0


def remember_position(path, seconds):
    state = book_settings.app_state()
    positions = state.get("positions") if isinstance(state.get("positions"), dict) else {}
    positions[str(Path(path).resolve())] = round(seconds, 1)
    book_settings.update_state(positions=positions)


def play_speed():
    speed = book_settings.app_state().get("play_speed")
    return speed if isinstance(speed, (int, float)) and 0.5 <= speed <= 2.0 else 1.0


def remember_play_speed(speed):
    book_settings.update_state(play_speed=speed)
