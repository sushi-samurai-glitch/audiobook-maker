"""Tests for player.py with a silent fake sound card; needs ffmpeg, like the rest of the app."""
import subprocess
import time
from types import SimpleNamespace

import pytest

import player


class FakeStream:
    """Stands in for sounddevice.RawOutputStream: takes audio as fast as real playback would at 20x speed."""
    def __init__(self, **kw):
        self.aborted = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def write(self, data):
        time.sleep(len(data) / 4 / player.RATE / 20)

    def abort(self):
        self.aborted = True


@pytest.fixture
def book(tmp_path, monkeypatch):
    """A 6-second .m4b with chapters at 0, 2 and 4 seconds."""
    monkeypatch.setattr(player, "sd", SimpleNamespace(RawOutputStream=FakeStream))
    meta = tmp_path / "meta.txt"
    meta.write_text(";FFMETADATA1\n" + "".join(
        f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={s * 1000}\nEND={(s + 2) * 1000}\ntitle=Part {i}\n" for i, s in enumerate((0, 2, 4), 1)))
    path = tmp_path / "book.m4b"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-i", str(meta),
                    "-map_metadata", "1", "-c:a", "aac", str(path)], check=True)
    return path


def wait_until(condition, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end and not condition():
        time.sleep(0.02)
    return condition()


def test_probe_reads_duration_and_chapters(book):
    duration, chapters = player.probe(book)
    assert duration == pytest.approx(6, abs=0.1)
    assert [title for _, title in chapters] == ["Part 1", "Part 2", "Part 3"]
    assert player.chapter_at(chapters, 3.0) == 1 and player.chapter_at(chapters, 0) == 0


def test_plays_to_the_end_and_stops(book):
    p = player.Player()
    p.load(book)
    p.play()
    assert wait_until(lambda: not p.playing)
    assert p.error is None and p.position == pytest.approx(p.duration)


def test_pause_seek_and_resume_position(book):
    p = player.Player()
    p.load(book, position=4.0)
    assert p.position == 4.0
    p.play()
    assert wait_until(lambda: p.position > 4.5)
    p.pause()
    paused = p.position
    time.sleep(0.1)
    assert not p.playing and p.position == paused
    p.seek(1.0)
    assert p.position == 1.0 and not p.playing  # seeking while paused stays paused


def test_speed_moves_position_faster(book):
    p = player.Player()
    p.load(book)
    p.set_speed(2.0)
    p.play()
    assert wait_until(lambda: not p.playing)
    assert p.position == pytest.approx(p.duration)


class CountingStream(FakeStream):
    """A FakeStream that counts how many are open at once."""
    open_now = 0
    most = 0
    opened = 0

    def __enter__(self):
        cls = CountingStream
        cls.open_now += 1
        cls.opened += 1
        cls.most = max(cls.most, cls.open_now)
        return self

    def __exit__(self, *exc):
        CountingStream.open_now -= 1
        return False


@pytest.fixture
def slow_start(book, monkeypatch):
    """ffmpeg takes 0.3 s to start (as on a busy computer), and every ffmpeg started is kept for the test to check."""
    for name in ("open_now", "most", "opened"):
        setattr(CountingStream, name, 0)
    monkeypatch.setattr(player, "sd", SimpleNamespace(RawOutputStream=CountingStream))
    started = []
    real = player.tools.popen

    def popen(args, **kw):
        if args[0] != "ffmpeg":  # ffprobe, when a book is loaded
            return real(args, **kw)
        time.sleep(0.3)
        proc = real(args, **kw)
        started.append(proc)
        return proc

    monkeypatch.setattr(player.tools, "popen", popen)
    return started


def test_pause_while_ffmpeg_is_starting_ends_that_play(book, slow_start):
    p = player.Player()
    p.load(book, position=1.0)
    p.play()
    thread = p._thread
    p.pause()  # before the play's ffmpeg is running, so pause() has no ffmpeg to end
    assert not p.playing and p.position == 1.0
    assert wait_until(lambda: not thread.is_alive())
    assert len(slow_start) == 1 and slow_start[0].poll() is not None  # the play ended its own ffmpeg
    assert slow_start[0].stdout.closed
    assert CountingStream.opened == 0  # and never started playing
    assert not p.playing and p.position == 1.0


def test_quick_play_pause_play_has_one_play_at_a_time(book, slow_start):
    p = player.Player()
    p.load(book)
    for _ in range(3):
        p.play()
        p.pause()
    p.play()
    assert wait_until(lambda: p.position > 1.0)
    assert p.playing and CountingStream.most == 1
    p.pause()
    assert wait_until(lambda: all(proc.poll() is not None for proc in slow_start))


def test_ffmpeg_that_cannot_start_leaves_the_player_paused(book, monkeypatch):
    def broken(args, **kw):
        raise OSError("ffmpeg: permission denied")

    p = player.Player()
    p.load(book, position=2.0)
    monkeypatch.setattr(player.tools, "popen", broken)
    p.play()
    assert wait_until(lambda: not p.playing)
    assert "permission denied" in p.error and p.position == 2.0
