"""desktop.py: notifications and showing files, checked without opening anything (2026-11-26)."""
import subprocess

import desktop


def test_a_notification_with_line_breaks_stays_one_applescript_string(monkeypatch):
    calls = []
    monkeypatch.setattr(desktop, "IS_MAC", True)
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kw: calls.append(args))
    desktop.notify('Book "One"\nPart two', "Line one\r\nLine two")
    script = calls[0][2]
    assert "\n" not in script and "\r" not in script
    assert 'with title "Book \\"One\\" Part two"' in script
    assert 'notification "Line one Line two"' in script


def test_revealing_a_folder_on_linux_opens_that_folder(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(desktop, "IS_MAC", False)
    monkeypatch.setattr(desktop, "IS_WINDOWS", False)
    monkeypatch.setattr(subprocess, "run", lambda args, **kw: calls.append(args))
    book = tmp_path / "Wagon"
    book.mkdir()
    (book / "01.md").write_text("Hi")
    desktop.reveal(book)
    desktop.reveal(book / "01.md")
    assert calls == [["xdg-open", str(book)], ["xdg-open", str(book)]]
