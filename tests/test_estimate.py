"""Tests for estimate.py and problems.py: time and disk-space estimates, and plain reasons for the banner."""
import json
from collections import namedtuple

import pytest

import book_settings
import estimate
import problems


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(book_settings, "APP_STATE", tmp_path / "app_state.json")
    return tmp_path / "app_state.json"


def chapter(words, paragraphs=10, pause=0.6):
    text = " ".join(["word"] * (words // paragraphs))
    return ("Chapter", [(text, pause)] * paragraphs)


def test_audio_length_comes_from_words_speed_and_pauses():
    one_minute = chapter(160, paragraphs=1, pause=0)
    assert estimate.audio_minutes(one_minute[1], 1.0) == pytest.approx(1.0)
    assert estimate.audio_minutes(one_minute[1], 2.0) == pytest.approx(0.5)
    assert estimate.audio_minutes([("", 30.0)], 1.0) == pytest.approx(0.5)  # a pause only


def test_plan_counts_only_chapters_still_to_narrate():
    chapters = [chapter(1600, pause=0), chapter(1600, pause=0)]  # 10 minutes each
    whole = estimate.plan(chapters, set(), 1.0, gentle=False)
    half = estimate.plan(chapters, {1}, 1.0, gentle=False)
    assert whole["audio"] == pytest.approx(20) and half["audio"] == pytest.approx(20)
    assert whole["narrate"] == pytest.approx(20 / estimate.NARRATE_RATE + estimate.LOAD_VOICE)
    assert half["narrate"] == pytest.approx(10 / estimate.NARRATE_RATE + estimate.LOAD_VOICE)
    # Putting the book together always takes time, even with every chapter narrated.
    done = estimate.plan(chapters, {1, 2}, 1.0, gentle=False)
    assert done["narrate"] == 0 and done["finish"] == pytest.approx(20 / estimate.FINISH_RATE)
    assert whole["total"] == pytest.approx(whole["narrate"] + whole["finish"])
    assert half["work"] < whole["work"]
    assert estimate.plan(chapters, set(), 1.0, gentle=True)["narrate"] > whole["narrate"]
    assert estimate.plan(chapters, set(), 1.0, False, mp3=True)["out"] > whole["out"]


def test_the_speed_of_this_computer_is_learned(state):
    estimate.remember_chapter(audio=20, took=0.01, gentle=False)  # too short to count
    assert estimate.narrate_rate() == estimate.NARRATE_RATE
    estimate.remember_chapter(audio=20, took=2, gentle=False)  # 10x
    assert estimate.narrate_rate() == 10
    estimate.remember_chapter(audio=20, took=1, gentle=False)  # 20x, taken in gently
    assert 10 < estimate.narrate_rate() < 20
    state.write_text(json.dumps({"narrate_rate": "fast"}))  # a broken value is ignored
    assert estimate.narrate_rate() == estimate.NARRATE_RATE


def test_times_and_sizes_in_words():
    assert estimate.short_time(0.4) == "under a minute"
    assert estimate.short_time(1) == "1 minute"
    assert estimate.short_time(125) == "2 hours 5 minutes"
    assert estimate.short_time(60) == "1 hour"
    assert estimate.short_time(12 * 60 + 7) == "12 hours"
    assert estimate.size(40) == "40 MB" and estimate.size(2100) == "2.1 GB"


def test_space_problem_says_when_the_disk_is_too_full(tmp_path, monkeypatch):
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(estimate.shutil, "disk_usage", lambda folder: usage(0, 0, 1_000_000_000))  # 1 GB free
    assert estimate.space_problem({"work": 300, "out": 100}, tmp_path, tmp_path) is None
    problem = estimate.space_problem({"work": 600, "out": 300}, tmp_path, tmp_path / "not made yet")
    assert "1.1 GB" in problem and "1.0 GB" in problem


def test_plain_reasons_for_the_banner():
    assert problems.plain_reason("Error: [Errno 28] No space left on device: 'build/x.wav'") == "The disk is full."
    assert "memory" in problems.plain_reason("RuntimeError: MPS backend out of memory (MPS allocated: 12 GB)")
    assert problems.plain_reason("Error: Command '['ffmpeg', '-y']' returned non-zero exit status 1.") == \
        "FFmpeg couldn't finish the audio file."
    assert problems.plain_reason("Error: something odd happened") == "Something odd happened."
    assert len(problems.plain_reason("Error: " + "x" * 500)) <= 141


def test_the_time_to_put_a_book_together_is_learned(state):
    assert estimate.finish_rate() == estimate.FINISH_RATE
    estimate.remember_finish(audio=30, took=0.01)  # too short to count
    assert estimate.finish_rate() == estimate.FINISH_RATE
    estimate.remember_finish(audio=30, took=5)  # 6x
    assert estimate.finish_rate() == 6
    estimate.remember_finish(audio=30, took=1)  # 30x, taken in gently
    assert 6 < estimate.finish_rate() < 30
