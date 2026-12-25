# PyInstaller recipe for the Mac and Windows apps. Run through packaging/build_mac.sh or packaging/build_windows.ps1,
# which install what it needs first.
# -*- mode: python -*-
import importlib.util
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata

ROOT = Path(SPECPATH).parent  # noqa: F821  (SPECPATH is set by PyInstaller)
VERSION = re.search(r'^VERSION = "([^"]+)"', (ROOT / "version.py").read_text(), re.M).group(1)
BUNDLE_ID = "io.github.sushi-samurai.audiobook-maker"
WINDOWS = sys.platform == "win32"

# THIRD-PARTY-LICENSES.txt is made by the build script just before this runs, and so is icon.ico on Windows (the
# window's icon; a Mac app takes its icon from the .app instead).
datas = [(str(ROOT / name), ".") for name in ("help.md", "LICENSE", "THIRD-PARTY-NOTICES.md",
                                               "THIRD-PARTY-LICENSES.txt")]
if WINDOWS:
    datas.append((str(ROOT / "packaging" / "icon.ico"), "."))
EXE_SUFFIX = ".exe" if WINDOWS else ""
binaries = [(str(ROOT / "packaging" / "bin" / (name + EXE_SUFFIX)), ".") for name in ("ffmpeg", "ffprobe")]
hiddenimports = ["selfcheck", "downloads"]

# Packages that load data files, native libraries or submodules PyInstaller can't see by reading imports.
for package in ("kokoro", "misaki", "espeakng_loader", "en_core_web_sm", "phonemizer", "language_tags", "segments",
                "csvw", "customtkinter", "num2words", "spacy", "thinc", "spacy_legacy", "spacy_loggers"):
    d, b, h = collect_all(package)
    datas, binaries, hiddenimports = datas + d, binaries + b, hiddenimports + h

# Newer transformers releases import `kernels`, which reads a JSON file next to its code at import time.
if importlib.util.find_spec("kernels"):
    d, b, h = collect_all("kernels")
    datas, binaries, hiddenimports = datas + d, binaries + b, hiddenimports + h

# Packages that read their own version (or another's) with importlib.metadata at import time.
for dist in ("en_core_web_sm", "spacy", "thinc", "kokoro", "misaki", "torch", "torchaudio", "transformers",
             "tokenizers", "huggingface_hub", "hf_xet", "safetensors", "tqdm", "regex", "filelock", "numpy", "packaging",
             "requests", "pyyaml", "customtkinter", "soundfile", "sounddevice", "num2words"):
    datas += copy_metadata(dist)

a = Analysis(  # noqa: F821
    [str(ROOT / "gui.py")],
    pathex=[str(ROOT)],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    # Big packages the app never uses, in case something in the build environment pulls them in.
    excludes=["gradio", "gradio_client", "fastapi", "uvicorn", "starlette", "pytest", "pre_commit", "virtualenv",
              "IPython", "matplotlib", "notebook"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Audiobook Maker",
    console=False,
    target_arch=None if WINDOWS else "arm64",
    codesign_identity=None,  # unsigned: ad-hoc signed only (see README: the first launch needs Open Anyway)
    icon=str(ROOT / "packaging" / "icon.ico") if WINDOWS else None,
    version=str(ROOT / "packaging" / "version_info.txt") if WINDOWS else None,  # shown in the file's Properties
)
coll = COLLECT(exe, a.binaries, a.datas, name="Audiobook Maker")  # noqa: F821
if not WINDOWS:
    app = BUNDLE(  # noqa: F821
        coll,
        name="Audiobook Maker.app",
        icon=str(ROOT / "packaging" / "icon.png"),
        bundle_identifier=BUNDLE_ID,
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": "Audiobook Maker",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "LSMinimumSystemVersion": "12.0",
            "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": "Free software under the GNU GPL, version 3.",
        },
    )
