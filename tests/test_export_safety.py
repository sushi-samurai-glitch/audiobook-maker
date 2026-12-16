"""Tests for FFmpeg runs that print a lot or print non-English text, MP3 exports that are stopped half way,
very long titles, and Kokoro edge cases in load_engine."""
import subprocess
import sys
import threading
import types
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

import audiobook
import library
import tools


def fake_program(tmp_path, body):
    """A stand-in for ffmpeg: a script that ignores its arguments and runs body (Python)."""
    script = tmp_path / "prog.py"
    script.write_text(body, encoding="utf-8")
    return [sys.executable, str(script)]


def test_run_ffmpeg_does_not_hang_when_ffmpeg_prints_many_warnings(tmp_path, monkeypatch):
    prog = fake_program(tmp_path, "import sys\nsys.stderr.write('warning\\n' * 40000)\nsys.stderr.flush()\n"
                                  "print('out_time_us=1000000')\nprint('progress=end')\n")
    # run_ffmpeg puts its -progress flags after the program name; the stand-in ignores them.
    monkeypatch.setattr(tools, "cmd", lambda args: prog)
    seen = []
    worker = threading.Thread(target=audiobook.run_ffmpeg, args=(["ffmpeg"], 1000, lambda d, t: seen.append(d)),
                              daemon=True)
    worker.start()
    worker.join(10)
    assert not worker.is_alive(), "run_ffmpeg hung with 320 KB of warnings on stderr"
    assert seen[-1] == 1000


def test_run_ffmpeg_reports_ffmpegs_error(tmp_path, monkeypatch):
    prog = fake_program(tmp_path, "import sys\nsys.stderr.write('x' * 100000 + 'Bad input – café')\nsys.exit(1)\n")
    monkeypatch.setattr(tools, "cmd", lambda args: prog)
    caught = []

    def run():
        try:
            audiobook.run_ffmpeg(["ffmpeg"], 1000, lambda d, t: None)
        except subprocess.CalledProcessError as error:
            caught.append(error)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(10)
    assert not worker.is_alive(), "run_ffmpeg hung with 100 KB of errors on stderr"
    assert caught[0].stderr.endswith("Bad input – café")


def test_text_output_is_read_as_utf8_whatever_the_computers_encoding(tmp_path, monkeypatch):
    # The Windows default (cp1252) can't read "–" written as UTF-8; ffprobe writes chapter titles that way.
    prog = fake_program(tmp_path, "import sys\nsys.stdout.buffer.write('title=Café – Ch 1\\n'.encode())\n"
                                  "sys.stdout.buffer.write(b'bad byte \\xff\\n')\n")
    monkeypatch.setattr(tools, "cmd", lambda args: prog)
    real_popen = subprocess.Popen

    def popen_like_windows(args, **kw):
        if kw.get("encoding") is None and kw.get("text"):
            kw["encoding"] = "cp1252"  # what Python picks on Windows when no encoding is given
        return real_popen(args, **kw)

    monkeypatch.setattr(tools.subprocess, "Popen", popen_like_windows)
    out = tools.run(["ffprobe"], capture_output=True, text=True).stdout
    assert out.splitlines() == ["title=Café – Ch 1", "bad byte �"]


def silence(path, seconds=0.2):
    sf.write(path, np.zeros(int(44100 * seconds), dtype=np.float32), 44100)
    return path


def test_failed_mp3_export_keeps_the_last_complete_one(tmp_path):
    wav = silence(tmp_path / "a.wav")
    args = SimpleNamespace(title="Book", author="A. Writer", out_dir=str(tmp_path / "out"))
    folder = audiobook.export_mp3([("One", []), ("Two", [])], [wav, wav], args)
    before = {f.name: f.read_bytes() for f in folder.iterdir()}
    with pytest.raises(subprocess.CalledProcessError):  # chapter 2's audio is missing: FFmpeg fails
        audiobook.export_mp3([("Uno", []), ("Dos", [])], [wav, tmp_path / "missing.wav"], args)
    assert {f.name: f.read_bytes() for f in folder.iterdir()} == before


def test_cancelled_mp3_export_keeps_the_last_complete_one(tmp_path):
    wav = silence(tmp_path / "a.wav")
    args = SimpleNamespace(title="Book", author="A. Writer", out_dir=str(tmp_path / "out"))
    folder = audiobook.export_mp3([("One", []), ("Two", [])], [wav, wav], args)
    cancel = threading.Event()
    with pytest.raises(audiobook.Cancelled):
        audiobook.export_mp3([("New one", []), ("New two", [])], [wav, wav], args,
                             progress=lambda done, total: cancel.set(), cancel=cancel)
    assert sorted(f.name for f in folder.iterdir()) == ["01 - One.mp3", "02 - Two.mp3"]


def test_mp3_export_swaps_in_the_new_files_at_the_end(tmp_path, monkeypatch):
    wav = silence(tmp_path / "a.wav")
    args = SimpleNamespace(title="Book", author="A. Writer", out_dir=str(tmp_path / "out"))
    folder = audiobook.export_mp3([("One", []), ("Two", []), ("Three", [])], [wav] * 3, args)
    seen = []
    real = audiobook.ffmpeg

    def watch(cmd, cancel=None, **kw):
        assert cmd[-1].endswith(".mp3.part")  # written under a name that never looks finished
        seen.append(sorted(f.name for f in folder.glob("*.mp3")))
        return real(cmd, cancel, **kw)

    monkeypatch.setattr(audiobook, "ffmpeg", watch)
    audiobook.export_mp3([("One", []), ("Renamed", [])], [wav] * 2, args)
    assert seen[-1] == ["01 - One.mp3", "02 - Two.mp3", "03 - Three.mp3"]  # old export untouched until the end
    assert sorted(f.name for f in folder.iterdir()) == ["01 - One.mp3", "02 - Renamed.mp3"]


def test_half_exported_mp3s_are_removed_at_launch(tmp_path):
    mp3s = tmp_path / "Book (MP3)"
    mp3s.mkdir()
    (mp3s / "01 - One.mp3").write_bytes(b"whole")
    (mp3s / "02 - Two.mp3.part").write_bytes(b"half")
    audiobook.remove_leftovers(tmp_path)
    assert [p.name for p in mp3s.iterdir()] == ["01 - One.mp3"]


def test_long_titles_make_file_names_that_fit(tmp_path):
    long = "The Extraordinarily Long and Winding Account of " * 10
    assert len(audiobook.safe_name(long)) <= audiobook.NAME_CHARS
    accented = "Ça été l’époque — " * 20  # letters outside plain English take more bytes
    assert len(audiobook.safe_name(accented).encode("utf-8")) <= audiobook.NAME_BYTES
    assert audiobook.safe_name("Title...   " + "x" * 200)[-1] == "x"
    assert audiobook.safe_name("A" * 119 + " .....") == "A" * 119  # no trailing dot or space after the cut
    assert audiobook.safe_name("Short: title?") == "Short title"
    wav = silence(tmp_path / "a.wav")
    args = SimpleNamespace(title=long, author="A. Writer", out_dir=str(tmp_path / "out"), cover=None)
    folder = audiobook.export_mp3([(long, [])], [wav], args)
    assert len(list(folder.glob("*.mp3"))) == 1
    assert audiobook.build_m4b([(long, [])], [wav], args).is_file()


def test_a_long_claimed_name_with_a_number_is_kept(tmp_path):
    # "Title (2)" for a book whose title was cut to the limit is still the name it claimed.
    folder = tmp_path / "book"
    folder.mkdir()
    name = "T" * audiobook.NAME_CHARS + " (2)"
    (folder / "audiobook-settings.json").write_text(f'{{"output": "{name}"}}', encoding="utf-8")
    assert library.output_name({"m4b": None, "folder": str(folder), "title": "T" * 300}) == name


class FakeAudio:
    def __init__(self, n):
        self.n = n

    def numpy(self):
        return np.ones(self.n, dtype=np.float32)


@pytest.fixture
def fake_kokoro(monkeypatch):
    made = []

    class KPipeline:
        def __init__(self, lang_code, repo_id, model=None):
            made.append(lang_code)
            self.model = object()

        def __call__(self, text, voice, speed):
            assert voice == voice.strip() and ", " not in voice
            yield "graphemes", "phonemes", None  # Kokoro gives no audio for a piece it can't sound out
            yield "graphemes", "phonemes", FakeAudio(3)

    monkeypatch.setitem(sys.modules, "kokoro", types.SimpleNamespace(KPipeline=KPipeline))
    monkeypatch.setattr(audiobook, "limit_threads", lambda gentle: None)
    monkeypatch.setattr(audiobook, "use_short_espeak_path", lambda: None)
    return made


def test_load_engine_skips_pieces_without_audio(fake_kokoro):
    rate, synth = audiobook.load_engine(SimpleNamespace(voice="am_michael", speed=1.0))
    assert rate == 24000 and synth("Hello.").tolist() == [1.0, 1.0, 1.0]


def test_load_engine_ignores_spaces_around_the_voice(fake_kokoro):
    _, synth = audiobook.load_engine(SimpleNamespace(voice=" am_michael , bm_george ", speed=1.0))
    assert fake_kokoro == ["a"]  # the accent comes from the first letter of the voice, not from a space
    synth("Hi.", voice=" bf_emma")
    assert fake_kokoro == ["a", "b"]
