# Audiobook Maker

[![Buy me a coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-support-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/sushi_samurai)

Turn a book into an audiobook on your own computer, for free. Choose your chapters (or import an EPUB, Word or PDF
file), pick a voice, and the app narrates the book into an .m4b audiobook with chapter markers and cover art. It can
also export one MP3 per chapter. Everything runs offline once the voices have downloaded.

- **27 natural voices.** Narrated with [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M): fast, with American and
  British voices you can preview on your first chapter and blend into a narrator of your own.
- **Character voices.** Dialogue can be read in a different voice for each character.
- **Pronunciations, pauses and scene breaks** you can adjust per book.
- **Even volume** that meets audiobook store loudness levels (ACX).
- **Library and player** with resume, speed control and chapter jumping.
- **Gentle mode** for laptops without a fan.

![The Voice step: choosing a Kokoro voice](docs/screenshot-voice.png)

## Download

### Mac

Get `Audiobook-Maker-<version>-mac-arm64.dmg` from the [Releases page](https://github.com/sushi-samurai-glitch/audiobook-maker/releases/latest). It needs a Mac with Apple silicon (M1 or newer)
and macOS 12 or later, plus about 1 GB of disk for the voices, which download the first time each one is used.
Books in English only, for now.

1. Open the .dmg and drag **Audiobook Maker** into **Applications**.
2. The app is free and isn't signed with a paid Apple developer account, so macOS blocks it the first time:

   ![Opening the app the first time: click Done, open System Settings → Privacy & Security, click Open Anyway, then confirm](docs/first-launch.gif)

   1. When macOS says it can't check the app, click **Done**.
   2. Open **System Settings → Privacy & Security** and scroll down to **Security**.
   3. Click **Open Anyway** next to Audiobook Maker.
   4. Confirm with your password or Touch ID. After that it opens normally.

### Windows (experimental)

Get `Audiobook-Maker-<version>-windows-x64-setup.exe` from the same Releases page. It needs 64-bit Windows 10 or 11 on
an Intel or AMD processor, plus about 1 GB of disk for the voices. The Windows version is new and has had less testing
than the Mac one; please [report anything odd](https://github.com/sushi-samurai-glitch/audiobook-maker/issues).

1. Run the installer. It installs for you only, so it doesn't ask for an administrator password.
2. The installer isn't signed with a paid code-signing certificate, so the first time Windows says **Windows
   protected your PC**. Click **More info**, then **Run anyway**.
3. Open **Audiobook Maker** from the Start menu. To remove it, use **Settings → Apps → Installed apps**.

Narrating runs on the processor, as on a Mac, so how fast it goes depends on the computer; an older laptop takes
longer.

Both downloads include FFmpeg and everything else the app needs; nothing else to install.

## Run from source (Mac)

Needs Python 3.11, [uv](https://docs.astral.sh/uv/), and FFmpeg and espeak-ng from Homebrew.

```bash
brew install ffmpeg espeak-ng
git clone https://github.com/sushi-samurai-glitch/audiobook-maker.git
cd audiobook-maker
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python gui.py
```

Or double-click **Audiobook Maker.app** in the project folder. To open it from the Dock or Applications, drag an alias
of it there rather than moving it. To build the .dmg or the Windows installer yourself, see [packaging/README.md](packaging/README.md).

## Where files go

The app keeps its own files (saved narration, previews and settings) in
**~/Library/Application Support/Audiobook Maker** on a Mac (**AppData\Local\Audiobook Maker** on Windows) and saves
audiobooks to **Music/Audiobook Maker** (change it in Settings under Saving). Each book's settings are saved next to its chapters, in `audiobook-settings.json`.

## Privacy

No account and no tracking. Your books and audiobooks stay on your computer. The app goes online for
two things: downloading the voice models from Hugging Face the first time each one is used (with Hugging Face's usage
reporting turned off), and asking GitHub once a day whether a new version is out (Settings → Check for updates turns
that off). **Settings → Download all voices** fetches every voice at once so they all work offline.

## Voice models and licences

| Model | Licence | Notes |
|---|---|---|
| [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) | Apache-2.0 | About 330 MB with all voices |

## Using it

Open **Help** at the bottom of the library pane for step-by-step guides to every feature. `help.md` has the same text.

There is also a command line: `.venv/bin/python audiobook.py --help`.

## Development

```bash
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/python -m pytest
ruff check .
```

The tests fake narration, so they don't need the voice models. GitHub Actions runs them, the linter and an app-opens
check on every pull request.

The code: `gui.py` is the window, with one module per part (`book_step.py`, `voice_step.py`, `sound_step.py`,
`create_step.py`, `library_actions.py`, `runner.py`). `audiobook.py` does the narrating and building, `cast.py` finds
who is speaking, `importer.py` reads EPUB, Word and PDF, and `library.py` and
`player.py` back the library and the player.

## Support

Audiobook Maker is free and always will be. If it's useful to you, you can
[buy me a coffee](https://buymeacoffee.com/sushi_samurai) to support my free apps. The app itself never asks: the only
link is a Buy me a coffee button in Settings, under About.

## Licence

GPL-3.0 (see LICENSE). Kokoro depends on GPL-licensed parts (espeak-ng, phonemizer), so the app is GPL too: you can
use, change and share it, and copies you share must stay open source under the same licence.

Copyright © 2026 sushi_samurai. The software it's built on, and their licences, are listed in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
