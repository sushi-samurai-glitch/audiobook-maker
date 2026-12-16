"""Covers are read with the file closed again: a file left open stays locked on Windows (2026-11-26)."""
import os
from pathlib import Path

import pytest

pytest.importorskip("customtkinter")
from PIL import Image  # noqa: E402

from gui_common import open_picture  # noqa: E402


# Linux lists a process's open files in /proc/self/fd, macOS in /dev/fd; Windows has neither.
FD_DIR = next((d for d in ("/proc/self/fd", "/dev/fd") if Path(d).is_dir()), None)


@pytest.mark.skipif(FD_DIR is None, reason="no folder listing this process's open files")
def test_reading_a_cover_leaves_no_file_open(tmp_path):
    cover = tmp_path / "cover.png"
    Image.new("RGB", (40, 40), "teal").save(cover)
    before = len(os.listdir(FD_DIR))
    for _ in range(20):
        assert open_picture(cover).size == (40, 40)
    assert len(os.listdir(FD_DIR)) == before


def test_a_cover_that_isnt_a_picture_raises(tmp_path):
    cover = tmp_path / "cover.jpg"
    cover.write_text("<svg/>")
    with pytest.raises(Image.UnidentifiedImageError):
        open_picture(cover)
