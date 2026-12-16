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
