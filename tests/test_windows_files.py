"""packaging/make_windows_files.py: the version numbers Windows shows in the .exe's Properties."""
import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("PIL")
spec = importlib.util.spec_from_file_location("make_windows_files",
                                              Path(__file__).parent.parent / "packaging" / "make_windows_files.py")
make_windows_files = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_windows_files)


@pytest.mark.parametrize(("version", "numbers"), [("0.9.0", (0, 9, 0, 0)), ("1.2", (1, 2, 0, 0)),
                                                  ("0.10.0-beta", (0, 10, 0, 0)), ("1.2.3.4.5", (1, 2, 3, 4))])
def test_version_tuple(version, numbers):
    assert make_windows_files.version_tuple(version) == numbers
