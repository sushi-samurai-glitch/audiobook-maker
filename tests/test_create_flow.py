"""Opening a book and pressing Create audiobook, in the real window (needs a display: CI runs the tests under xvfb).

The step mixins share one App object, so two of them using the same attribute name for different things breaks the
app only when both have run, which no single-module test sees. 2026-11-25: the Book step's chapter tick boxes and the
Creating screen's chapter list were both self.chapter_rows, and Create audiobook failed with
"'list' object has no attribute 'winfo_children'" after any book was opened."""
import ast
import threading
import time
from pathlib import Path

import pytest

import audiobook
import paths
import tools

ROOT = Path(__file__).resolve().parent.parent
MIXINS = ["book_step.py", "voice_step.py", "sound_step.py", "create_step.py", "library_actions.py", "runner.py"]


def attributes_set(path):
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        targets = node.targets if isinstance(node, ast.Assign) else [getattr(node, "target", None)]
        for target in targets:
            for part in ast.walk(target) if target is not None else ():
                if isinstance(part, ast.Attribute) and isinstance(part.value, ast.Name) and part.value.id == "self":
                    names.add(part.attr)
    return names


def test_no_two_steps_use_one_attribute_for_different_things():
    """An attribute set by more than one step must be shared state, which App.__init__ in gui.py sets up first."""
    shared = attributes_set(ROOT / "gui.py")
    seen = {}
    clashes = []
    for module in MIXINS:
        for name in attributes_set(ROOT / module) - shared:
            if name in seen:
                clashes.append(f"self.{name} in {seen[name]} and {module}")
            seen[name] = module
    assert not clashes


@pytest.fixture
def app(tmp_path, monkeypatch):
    ctk = pytest.importorskip("customtkinter")
    import tkinter

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_MUSIC_DIR", str(tmp_path / "music"))
    work = tmp_path / "work"
    work.mkdir()
    (work / "app_state.json").write_text("{}")
    monkeypatch.chdir(tmp_path)
    paths.configure(work)
    import gui

    try:
        window = gui.App()
    except tkinter.TclError:
        pytest.skip("no display")
    ctk.set_appearance_mode("dark")
    window.update()
    yield window
    window.destroy()


def import_from_welcome(app, tmp_path, monkeypatch):
    """2026-11-25: choosing one Word book on the welcome screen imported it but stayed on welcome. Choose a book…
    asked for the Book step while the import was still running (no folder yet), and the import never showed it."""
    import shutil
    from tkinter import filedialog

    source = tmp_path / "Night Train.docx"
    shutil.copy(ROOT / "tests" / "fixtures" / "sample.docx", source)
    monkeypatch.setattr(filedialog, "askopenfilenames", lambda **kw: (str(source),))
    app.show_view("welcome")
    app.choose_files()  # what Choose a book… does
    for _ in range(200):
        app.poll_once()
        if not app.importing:
            break
        time.sleep(0.05)
    app.update()
    assert not app.importing
    assert app.folder == str(tmp_path / "Night Train chapters")
    assert (app.view, app.step) == ("setup", "book")
    assert app.setup.winfo_ismapped() and not app.welcome.winfo_ismapped()


def cover_changes(app, tmp_path):
    """2026-11-25: after a book with a cover, opening a book without one (or importing one) failed with
    'image "pyimage4" does not exist', and so did picking a cover after that."""
    import gc

    from PIL import Image

    cover = tmp_path / "cover.png"
    Image.new("RGB", (300, 300), "teal").save(cover)
    app.show_step("create")  # the Voice and Create steps show the cover too
    app.set_cover(str(cover))
    app.update()
    app.clear_cover()
    gc.collect()  # frees the old picture, as happens sooner or later in the app
    app.update()
    app.set_cover(str(cover))
    app.clear_cover()
    gc.collect()
    app.refresh_summary()
    app.update()
    app.show_step("book")
    assert app.cover_path is None
    assert not app.cover_thumb._label.cget("image")


def nothing_switches_books_while_importing(app, tmp_path, monkeypatch):
    """2026-11-26: only a running narration blocked Create, New, Open, switching and deleting books. During a long PDF
    import they all went ahead, and the import's end (finish_import) then opened the imported book over them."""
    import library

    other = tmp_path / "other book"
    other.mkdir()
    (other / "01.md").write_text("# One\n\nHi.\n")
    key = library.add_folder(str(other))
    said = []
    app.notify = said.append
    before = (app.folder, app.view, app.current_book)
    app.importing = True
    try:
        app.open_book(key)
        app.new_book()
        app.choose_files()
        app.pick_files()  # the Book step's Browse…
        app.delete_book(key)
        app.start(sample=False)
        app.start(sample=True)
        app.update()
        assert (app.folder, app.view, app.current_book) == before
        assert not app.running
        assert len(said) == 7 and all("being imported" in s for s in said)
    finally:
        app.importing = False
        del app.notify


def cast_window_stays_with_its_book(app, tmp_path, monkeypatch):
    """2026-11-26: the Cast window doesn't block the main window, so with it open the user could open another book
    in the library; its changes, Done and Who said what then wrote into that other book."""
    import book_settings
    import desktop

    first, second = tmp_path / "cast one", tmp_path / "cast two"
    for folder in (first, second):
        folder.mkdir()
        (folder / "01.md").write_text('# One\n\n{Mara} "Hello," she said.\n')
    opened = []
    monkeypatch.setattr(desktop, "open_text", opened.append)  # undone when the test ends, like the others
    app.set_folder(str(first))
    app.open_cast()
    window = app.cast_window
    window.switch.select()
    window.changed()
    app.set_folder(str(second))  # what clicking another book in the library does
    app.update()
    assert not window.winfo_exists() and app.cast_window is None
    assert book_settings.read_json(first / book_settings.BOOK_FILE)["cast"]["enabled"]
    assert not app.cast["enabled"]

    # A window left open some other way still only ever touches its own book.
    app.open_cast()
    stray = app.cast_window
    app.folder = str(first)  # as if the book changed without close_cast
    stray.switch.select()
    stray.changed()
    stray.show_report()
    stray.close()
    assert not app.cast["enabled"]
    assert opened == [second / book_settings.WHO_SAID_WHAT]
    assert not (first / book_settings.WHO_SAID_WHAT).exists()
    app.folder = str(second)
    app.cast_window = None


def finished_with_a_broken_cover(app, tmp_path):
    """2026-11-26: the Finished screen crashed when the cover had been deleted or wasn't a picture (an EPUB's SVG
    cover saved as cover.jpg). It draws the title cover instead."""
    out = tmp_path / "Done.m4b"
    out.write_bytes(b"")
    broken = tmp_path / "cover.jpg"
    broken.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
    for cover in (broken, tmp_path / "gone.jpg"):
        app.show_finished(out, "Ready.", "Wagon", "Ann Lee", str(cover))
        app.update()
        assert app.view == "done"
        texts = [app.cover.itemcget(item, "text") for item in app.cover.find_all() if app.cover.type(item) == "text"]
        assert "Wagon" in texts
    app.show_view("setup")


def no_book_shows_no_details(app, tmp_path):
    """2026-11-26: after the last book was deleted (clear_book), or when the book to open was gone, its title, author
    and cover stayed on the Book step and in the step bar."""
    from PIL import Image

    cover = tmp_path / "details cover.png"
    Image.new("RGB", (300, 300), "teal").save(cover)
    for leave in (app.clear_book, lambda: app.set_folder(str(tmp_path / "moved away"))):
        app.book_title.insert(0, "Old Title")
        app.author.insert(0, "Old Author")
        app.set_cover(str(cover))
        app.refresh_summary()
        leave()
        app.update()
        assert (app.book_title.get(), app.author.get(), app.cover_path) == ("", "", None)
        assert "Old Title" not in app.step_title.cget("text")
        assert app.current_book is None
    assert app.chapter_ticks == []


def shortcuts_stay_in_the_main_window(app):
    """2026-11-26: ⌘N, ⌘O, ⌘L and ⌘/ also worked from other windows and behind the Delete window, and Space played
    or paused the player while a CustomTkinter button, tick box or switch had the keyboard."""
    from types import SimpleNamespace

    import customtkinter as ctk

    def key(widget):
        return SimpleNamespace(widget=widget)

    other = ctk.CTkToplevel(app)
    inside = ctk.CTkButton(other, text="OK")
    inside.pack()
    app.update()
    try:
        assert app.shortcut_allowed(key(app.step_title))
        assert not app.shortcut_allowed(key(inside))
        other.grab_set()  # what the Delete window does
        app.update()
        assert not app.shortcut_allowed(key(app.step_title))
        other.grab_release()
    finally:
        other.destroy()

    toggled = []
    app.player_bar.toggle = lambda: toggled.append(True)
    app.player_bar.player.path = "book.m4b"
    try:
        tick = app.chapter_ticks[0][1] if app.chapter_ticks else ctk.CTkCheckBox(app.setup)
        for widget in (tick._canvas, app.build_btn._canvas, app.book_title._entry):
            assert app.space_pressed(key(widget)) is None
        assert app.space_pressed(key(app.step_title)) == "break"
        assert toggled == [True]
    finally:
        app.player_bar.player.path = None
        del app.player_bar.toggle


def window_size_survives_display_scaling(app):
    """On Windows and Linux at 150%, the saved window size must come back the same, not 1.5 times bigger each launch
    (CustomTkinter's geometry() gives and takes sizes without the scaling)."""
    import customtkinter as ctk

    import book_settings

    ctk.set_window_scaling(1.5)
    app.winfo_screenwidth = lambda: 5000  # a screen big enough for any size the window can be
    app.winfo_screenheight = lambda: 3000
    try:
        app.geometry("1500x900+20+20")
        app.update()
        size = app.geometry().split("+")[0]  # at least the smallest size the window allows
        for _ in range(3):  # three quits and launches
            app.remember_window()
            app.restore_window()
            app.update()
        assert book_settings.app_state()[app.WINDOW_KEY]["geometry"].split("+")[0] == size
        assert app.winfo_width() == round(int(size.split("x")[0]) * 1.5)
    finally:
        del app.winfo_screenwidth, app.winfo_screenheight
        ctk.set_window_scaling(1.0)
        app.update()


def small_window_edge_cases(app, tmp_path, monkeypatch):
    """2026-11-26: the Book step turned any copy of the home folder's path into ~, even in the middle of a path."""
    home = Path.home()
    inside = tmp_path / "copy" / str(home).strip("/") / "book"
    inside.mkdir(parents=True)
    app.set_folder(str(inside))
    assert "~" not in app.folder_parent.cget("text")  # the home folder's path is only in the middle


def test_create_audiobook_after_opening_a_book(app, tmp_path, monkeypatch):
    """Starts from the welcome screen with an imported book (see import_from_welcome).

    Also, 2026-11-25: a one-chapter book sat at 0% for minutes, then jumped to 75%, so it looked stuck. Each
    paragraph now moves the ring and the chapter's row, and the time left comes from how fast it is going.
    (One test, because a second App in the same process can't find its images.)"""
    book = tmp_path / "book"
    book.mkdir()
    (book / "01.md").write_text("# Chapter One\n\nHello there.\n")
    (book / "02.md").write_text("# Chapter Two\n\nAnd again.\n")
    started, release, finished = threading.Event(), threading.Event(), threading.Event()
    runs = []

    def narrate(args, log, cancel, progress):  # no Kokoro in tests: wait for the test, then fail mid-chapter
        runs.append(args)
        if len(runs) > 1:
            raise audiobook.Cancelled
        started.set()
        release.wait(10)
        finished.set()
        raise RuntimeError("Kokoro stopped")

    monkeypatch.setattr(audiobook, "run", narrate)
    monkeypatch.setattr(tools, "missing", lambda: False)
    import_from_welcome(app, tmp_path, monkeypatch)
    cover_changes(app, tmp_path)
    nothing_switches_books_while_importing(app, tmp_path, monkeypatch)
    cast_window_stays_with_its_book(app, tmp_path, monkeypatch)
    finished_with_a_broken_cover(app, tmp_path)
    no_book_shows_no_details(app, tmp_path)
    shortcuts_stay_in_the_main_window(app)
    window_size_survives_display_scaling(app)
    small_window_edge_cases(app, tmp_path, monkeypatch)
    app.set_folder(str(book))
    app.update()
    app.start(sample=False)  # what the Create audiobook button does
    app.update()
    try:
        assert len(app.chapters) == 2  # the Creating screen lists both chapters
        assert started.wait(10)
        for step in [("narrate", 0, 2), ("voice", 0, 1)]:
            app.messages.put(("progress", *step))
        app.poll_once()
        assert "Getting the voice ready" in app.creating_sub.cget("text")
        app.messages.put(("progress", "voice", 1, 1))
        app.messages.put(("progress", "text", 200, 1000, {"chapter": 1, "share": 0.4}))
        app.poll_once()
        # Two chapters keep a quarter of the ring for building the file: 20% of the text is 15% of the ring.
        assert app.ring.itemcget("percent", "text") == "15%"
        assert app.chapters[0]["status"].cget("text") == "Narrating… 40%"
        assert "Getting the voice ready" not in app.creating_sub.cget("text")
        # A finished chapter doesn't pull the ring to its chapter count (50%): the text narrated still leads.
        app.messages.put(("progress", "chapter", 1, 2, {"audio": 3.0, "took": 1.0}))
        app.messages.put(("progress", "narrate", 1, 2))
        app.poll_once()
        assert app.ring.itemcget("percent", "text") == "15%"

        # A minute in, 300 characters after the first paragraph: 500 more take 100 s, plus the build.
        begun, clock = app.text_from[0], time.monotonic
        monkeypatch.setattr("time.monotonic", lambda: begun + 60)
        app.text = (500, 1000)
        assert app.text_left(1.0) == pytest.approx(60 / 300 * 500 / 60 + 1.0)
        monkeypatch.setattr("time.monotonic", lambda: begun + 5)  # too soon to tell
        assert app.text_left(1.0) is None
        monkeypatch.setattr("time.monotonic", clock)
        app.messages.put(("progress", "text", 700, 1000, {"chapter": 2, "share": 0.5}))
        app.poll_once()
        assert app.chapters[1]["status"].cget("text") == "Narrating… 50%"
        # The run narrates the chapter files as they were when Create was pressed, so one added meanwhile can't
        # give it more chapters than the Creating screen lists.
        assert [Path(f).name for f in runs[0].files] == ["01.md", "02.md"]
        app.chapter_state(5, "done", {"kept": True})  # and a chapter number past the list is ignored
    finally:
        monkeypatch.setattr("time.monotonic", clock)
        release.set()
    assert finished.wait(10)
    for _ in range(100):
        app.poll_once()
        if not app.running:
            break
        time.sleep(0.05)
    # 2026-11-26: once a paragraph had reported "Narrating… 50%", a failure blamed building the file.
    assert app.banner_title.cget("text") == "Narrating stopped in chapter 2"
    mp3_keeps_the_audiobook_name(app, book, tmp_path, runs)
    deleting_the_cache_forgets_made_chapters(app, monkeypatch)


def deleting_the_cache_forgets_made_chapters(app, monkeypatch):
    """2026-11-26: after Delete in Settings > Narration cache, the Create step still said the chapters were narrated
    already (its plan was kept until a chapter file changed), and the disk space check counted nothing to narrate."""
    from tkinter import messagebox

    args = app.render_args()
    chapters, _ = app.book_plan(args)
    app.plan = (chapters, {1, 2})  # as if both chapters had been narrated
    assert app.book_plan(args)[1] == {1, 2}
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **kw: True)
    app.show_settings()
    app.settings_window.delete("cache")
    app.settings_window.destroy()
    assert app.book_plan(args)[1] == set()


def mp3_keeps_the_audiobook_name(app, book, tmp_path, runs):
    """2026-11-26: exporting MP3s of a book saved before the audiobooks folder changed claimed a name in the new
    folder; a file of the same name there made the book "Title (2)" and its MP3s were looked for under that name."""
    import book_settings
    import library

    elsewhere = tmp_path / "old audiobooks"
    elsewhere.mkdir()
    (elsewhere / "Wagon.m4b").write_bytes(b"made by the app")
    paths.OUT.mkdir(parents=True, exist_ok=True)
    (paths.OUT / "Wagon.m4b").write_bytes(b"someone else's")
    app.book_title.set("Wagon")
    app.save_book()
    data = book_settings.read_json(book / book_settings.BOOK_FILE)
    book_settings.write_json(book / book_settings.BOOK_FILE, {**data, "output": "Wagon"})
    library.record_output(book, elsewhere / "Wagon.m4b")
    app.start(sample=False, mp3=True)  # what Export MP3s does
    for _ in range(100):
        app.poll_once()
        if not app.running:
            break
        time.sleep(0.05)
    assert len(runs) == 2
    assert runs[1].out_dir == str(elsewhere)
    assert runs[1].output_name == "Wagon"
