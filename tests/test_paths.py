"""Tests for paths.py: which folders the app works in."""
from pathlib import Path

import pytest

import paths


@pytest.fixture(autouse=True)
def restore(monkeypatch):
    monkeypatch.setattr(paths, "OUT", paths.OUT)
    monkeypatch.setattr(paths, "DEFAULT_OUT", paths.DEFAULT_OUT)
    monkeypatch.chdir(Path.cwd())


def test_an_existing_project_folder_keeps_its_files(tmp_path):
    (tmp_path / "app_state.json").write_text("{}")
    assert paths.configure(tmp_path) == tmp_path.resolve()
    assert Path.cwd() == tmp_path.resolve() and paths.OUT == Path("out")


def test_a_fresh_copy_uses_the_usual_places(tmp_path, monkeypatch):
    import platformdirs
    monkeypatch.setattr(platformdirs, "user_data_dir", lambda name, appauthor=None: str(tmp_path / "data" / name))
    monkeypatch.setattr(platformdirs, "user_music_dir", lambda: str(tmp_path / "Music"))
    project = tmp_path / "app"
    project.mkdir()
    assert paths.configure(project) == tmp_path / "data" / "Audiobook Maker"
    assert paths.OUT == tmp_path / "Music" / "Audiobook Maker"
    assert not (project / "out").exists()


def test_a_big_log_is_started_afresh(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "LOG_LIMIT", 10)
    log = tmp_path / "app.log"
    log.write_text("short")
    paths.rotate_log(log)
    assert log.read_text() == "short"
    log.write_text("x" * 20)
    paths.rotate_log(log)
    assert not log.exists() and (tmp_path / "app.log.1").read_text() == "x" * 20
    paths.rotate_log(tmp_path / "missing.log")  # no log yet: nothing to do


def test_a_chosen_audiobooks_folder_is_kept_for_the_next_launch(tmp_path):
    (tmp_path / "app_state.json").write_text("{}")
    paths.configure(tmp_path)
    assert paths.is_default_out()
    chosen = tmp_path / "Drive" / "Audiobooks"
    chosen.mkdir(parents=True)
    paths.choose_out(chosen)
    assert paths.OUT == chosen.resolve() and not paths.is_default_out()
    paths.use_out(None)  # as at the next launch, before configure reads the choice
    paths.configure(tmp_path)
    assert paths.OUT == chosen.resolve()
    paths.choose_out(None)
    assert paths.OUT == Path("out") and paths.is_default_out()
    paths.configure(tmp_path)
    assert paths.is_default_out()


def test_choosing_the_default_folder_counts_as_the_default(tmp_path):
    (tmp_path / "app_state.json").write_text("{}")
    paths.configure(tmp_path)
    (tmp_path / "out").mkdir()
    paths.choose_out(tmp_path / "out")
    assert paths.is_default_out()
    assert '"audiobooks_folder": null' in (tmp_path / "app_state.json").read_text()


def test_out_problem_says_when_audiobooks_cant_be_saved(tmp_path):
    (tmp_path / "app_state.json").write_text("{}")
    paths.configure(tmp_path)
    assert paths.out_problem() is None and (tmp_path / "out").is_dir()  # the default folder is made
    missing = tmp_path / "Unplugged" / "Audiobooks"
    assert "isn't there" in paths.out_problem(missing)
    assert not missing.exists()  # a chosen folder is never made: it may be on a drive that isn't plugged in
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o500)
    try:
        import os
        if os.access(locked, os.W_OK):  # running as root: permissions don't stop writing
            pytest.skip("can't make an unwritable folder here")
        assert "isn't allowed" in paths.out_problem(locked)
    finally:
        locked.chmod(0o700)
    assert not list(tmp_path.glob("out/.audiobook-maker-test"))
