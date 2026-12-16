"""Tests for recovery.py: the unfinished-run notice, tidying half-written files, and catching stray errors."""
import sys
import threading

import pytest

import book_settings
import recovery


@pytest.fixture(autouse=True)
def own_state(tmp_path, monkeypatch):
    monkeypatch.setattr(book_settings, "APP_STATE", tmp_path / "app_state.json")


def test_nothing_unfinished_at_first():
    assert recovery.unfinished() is None


def test_a_run_that_never_ended_is_noticed(tmp_path):
    book = tmp_path / "book"
    book.mkdir()
    recovery.run_started(book, "The Night Watch")
    run = recovery.unfinished()
    assert run["folder"] == str(book) and run["title"] == "The Night Watch"
    assert isinstance(run["started"], float)


def test_a_run_that_ended_is_forgotten(tmp_path):
    book_settings.update_state(last_folder="kept")
    recovery.run_started(tmp_path, "Book")
    recovery.run_ended()
    assert recovery.unfinished() is None
    assert book_settings.app_state()["last_folder"] == "kept"  # the rest of the file is left alone


def test_a_run_whose_folder_is_gone_is_forgotten(tmp_path):
    recovery.run_started(tmp_path / "deleted", "Book")
    assert recovery.unfinished() is None
    assert book_settings.app_state()[recovery.RUN_KEY] is None


@pytest.mark.parametrize("saved", ["a string", {"title": "no folder"}, {"folder": 5}, ["list"]])
def test_a_broken_entry_is_forgotten(saved):
    book_settings.update_state(**{recovery.RUN_KEY: saved})
    assert recovery.unfinished() is None
    assert book_settings.app_state()[recovery.RUN_KEY] is None


def test_a_run_with_no_title_is_named_after_its_folder(tmp_path):
    book = tmp_path / "Moby Dick"
    book.mkdir()
    recovery.run_started(book, "  ")
    assert recovery.unfinished()["title"] == "Moby Dick"


def test_half_written_files_are_deleted_and_finished_ones_kept(tmp_path):
    build = tmp_path / "build"
    (build / "book-abc123" / "paragraphs").mkdir(parents=True)
    (build / "book-abc123" / "leveled").mkdir()
    kept = [build / "book-abc123" / "01.wav", build / "book-abc123" / "paragraphs" / "a.flac",
            build / "book-abc123" / "leveled" / "01.wav"]
    parts = [build / "book-abc123" / "02.part", build / "book-abc123" / "paragraphs" / "b.part",
             build / "book-abc123" / "leveled" / "02.part"]
    for path in kept + parts:
        path.write_bytes(b"x")
    assert recovery.remove_part_files(build) == 3
    assert all(path.exists() for path in kept)
    assert not any(path.exists() for path in parts)


def test_no_build_folder_is_fine(tmp_path):
    assert recovery.remove_part_files(tmp_path / "build") == 0


def test_hard_crashes_go_to_a_real_file(tmp_path):
    import faulthandler

    with open(tmp_path / "app.log", "w") as log:
        assert recovery.record_hard_crashes(log)
        assert faulthandler.is_enabled()
    faulthandler.disable()


def test_hard_crashes_without_a_file_dont_break():
    import io

    assert not recovery.record_hard_crashes(None)
    assert not recovery.record_hard_crashes(io.StringIO())


def test_an_error_on_a_thread_is_logged_and_reported(monkeypatch, capsys):
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    reports = []
    recovery.catch_errors(reports.append)

    def fail():
        raise ValueError("the worker broke")

    thread = threading.Thread(target=fail)
    thread.start()
    thread.join()
    assert reports == ["Unexpected error: the worker broke"]
    assert "ValueError: the worker broke" in capsys.readouterr().err


def test_a_failing_report_never_raises(monkeypatch):
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)

    def broken(message):
        raise RuntimeError("no window")

    recovery.catch_errors(broken)
    sys.excepthook(ValueError, ValueError("x"), None)  # doesn't raise
