"""Make the files the Windows build needs from the Mac ones: packaging/icon.ico (from icon.png, which make_icon.py
draws) and packaging/version_info.txt (the version, name and licence shown in the .exe's Properties).

python packaging/make_windows_files.py"""
import re
from pathlib import Path

from PIL import Image

HERE = Path(__file__).parent
VERSION = re.search(r'^VERSION = "([^"]+)"', (HERE.parent / "version.py").read_text(), re.M).group(1)


def version_tuple(version):
    """'0.9.0' or '1.2' as four whole numbers, e.g. (0, 9, 0, 0), as Windows wants them."""
    numbers = [int(n) for n in re.findall(r"\d+", version)][:4]
    return tuple(numbers + [0] * (4 - len(numbers)))


def icon():
    # Windows shows the small sizes in Explorer and the taskbar, the big one in large-icon views. Windows icons fill
    # more of their square than macOS ones, so most of the Mac icon's empty margin is cut off.
    Image.open(HERE / "icon.png").crop((80, 80, 944, 944)).save(HERE / "icon.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])


def version_info():
    v = version_tuple(VERSION)
    strings = {
        "CompanyName": "Audiobook Maker",
        "FileDescription": "Audiobook Maker",
        "FileVersion": VERSION,
        "InternalName": "Audiobook Maker",
        "LegalCopyright": "Free software under the GNU GPL, version 3.",
        "OriginalFilename": "Audiobook Maker.exe",
        "ProductName": "Audiobook Maker",
        "ProductVersion": VERSION,
    }
    entries = ",\n".join(f"          StringStruct({k!r}, {s!r})" for k, s in strings.items())
    (HERE / "version_info.txt").write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={v}, prodvers={v}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,
                    date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
{entries}
    ])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""", encoding="utf-8")


if __name__ == "__main__":
    icon()
    version_info()
