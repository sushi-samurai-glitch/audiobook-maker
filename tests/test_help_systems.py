"""help.md is written once for Mac and Windows: [Mac]/[Windows] tags and the Windows word swaps."""
import re

import pytest

pytest.importorskip("customtkinter")
import help_window  # noqa: E402


def test_tags_keep_only_this_systems_text():
    line = "Free too. [Mac] Open the .dmg. [Windows] Run the installer. [All] Your books stay."
    assert help_window.for_system(line, "Mac") == "Free too. Open the .dmg. Your books stay."
    assert help_window.for_system(line, "Windows") == "Free too. Run the installer. Your books stay."
    assert help_window.for_system("[Mac] - Only on a Mac.", "Windows") == ""


def test_windows_words():
    assert help_window.for_system("Press ⌘A, then Show in Finder.", "Windows") == "Press Ctrl+A, then Show in Explorer."
    assert help_window.for_system("Press ⌘A.", "Mac") == "Press ⌘A."


@pytest.mark.parametrize("system", ["Mac", "Windows"])
def test_no_tags_left_in_help(system):
    topics = help_window.load_topics(system)
    assert ("iPhone & Books" in topics) == (system == "Mac")
    for name, lines in topics.items():
        for line in [name, *lines]:
            assert not help_window.TAG.search(line), line
            if system == "Windows":
                assert not re.search(r"⌘|Finder|TextEdit|macOS|\bMac\b|Homebrew|\.dmg|Dock", line), line
