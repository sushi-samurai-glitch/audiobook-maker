# Building the Mac app

`packaging/build_mac.sh` makes `dist-build/Audiobook-Maker-<version>-mac-arm64.dmg` on an Apple silicon Mac with
[uv](https://docs.astral.sh/uv/):

1. It makes its own Python 3.11 environment in `dist-build/venv` from `requirements.txt` and
   `requirements-build.txt` (PyInstaller).
2. It downloads static FFmpeg and ffprobe 6.0 builds for Apple silicon into `packaging/bin/` (from
   [eugeneware/ffmpeg-static](https://github.com/eugeneware/ffmpeg-static), GPL) and puts them inside the app.
3. PyInstaller builds `Audiobook Maker.app` from `audiobook_maker.spec`.
4. The built app checks itself (`--self-check --narrate`): every library loads, FFmpeg is found inside the app,
   and Kokoro narrates a two-line book offline. `SKIP_NARRATE=1` skips the narration part.
5. `hdiutil` makes the .dmg: just the app and a link to Applications. Finder lays out its small window
   (`dmg_layout.applescript`) over a background from `make_dmg_background.py`: an arrow from the app to
   Applications, and a line on opening an unsigned app the first time. The licence and third-party notices are
   inside the app (Settings → Licences).

The app is not signed with an Apple Developer ID, so the first launch needs System Settings → Privacy & Security →
Open Anyway (the .dmg background says so, and so does Help).

GitHub Actions (`.github/workflows/release.yml`) runs the same script on a version tag and drafts a release.

# Building the Windows app

`packaging/build_windows.ps1` makes `dist-build/Audiobook-Maker-<version>-windows-x64-setup.exe` on 64-bit Windows 10
or 11 with [uv](https://docs.astral.sh/uv/) and [Inno Setup 6](https://jrsoftware.org/isinfo.php):

1. The same Python 3.11 environment as on a Mac, from the same `requirements.txt`. PyTorch's Windows build from PyPI
   runs on the processor only (no graphics card), which is what the Mac app does in practice too.
2. FFmpeg and ffprobe 7.1.1 from the [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) "essentials" build (GPL), from
   its GitHub mirror [GyanD/codexffmpeg](https://github.com/GyanD/codexffmpeg), checked against a pinned SHA-256.
3. `make_windows_files.py` makes `icon.ico` and the version details for the .exe, and PyInstaller builds the
   `Audiobook Maker` folder from the same `audiobook_maker.spec`.
4. The built app checks itself, as on a Mac. A windowed Windows program can't print, so it writes the results to
   `dist-build/self-check.txt` (`--log`), which the script shows.
5. Inno Setup (`windows_installer.iss`) makes the installer. It installs for the current user only, in
   `AppData\Local\Programs\Audiobook Maker`, so it never asks for an administrator password, and adds a Start menu
   entry and an uninstaller.

The installer is not signed, so Windows SmartScreen warns the first time ("Windows protected your PC"): click
**More info**, then **Run anyway**.

GitHub Actions (`.github/workflows/windows.yml`) runs the script from the Actions tab, on pull requests that change
the build, and on a version tag, where it adds the installer to the draft release.
