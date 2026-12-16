# Changelog

## 0.9.0 (beta), not yet released

The first public build, for Apple silicon Macs.

- A real installer: a .dmg with everything inside, FFmpeg included. Drag the app to Applications.
- Settings: Download all voices with a progress bar, what each voice takes on disk with Delete, the version, Copy
  details for bug reports, and Show log.
- The Creating screen shows how far a first-time voice download has got.
- The Creating screen moves with every paragraph, not only when a chapter finishes, shows the chapter's percentage,
  says when it is getting the voice ready, and times what's left from how fast it is really going.
- Plain `.txt` chapters work as well as `.md`, and chapter files saved with a BOM or as Windows-1252 are read
  correctly.
- The app checks for FFmpeg before narrating, keeps the Mac awake while a book is made, and fits a 1280 × 800 screen.
- The log is kept in ~/Library/Logs/Audiobook Maker and starts afresh past 5 MB.
- No tracking: Hugging Face's usage reporting is turned off.
- Says when a new version is out (checked once a day on GitHub; can be turned off in Settings).
- Keyboard shortcuts for every step (Help, Keyboard), and Larger text in Settings.
- Settings → Licences lists everything the app includes and its licence.
- The Cast window's "who said what.txt" is no longer read as a chapter.
- In the Cast window, a voice given to one character no longer shows up in the other characters' lists.
- Choose where audiobooks are saved (Settings → Saving, or Save to on the Create step). Books made before stay where
  they are and keep working. The Finished screen adds Save a copy… and Open in Books.
- A notification, a sound and a Dock bounce when a book is ready or stops (Settings → Narrating).
- The Create step estimates the audio length, the time to narrate and build the file (learned from your Mac) and
  the disk space needed,
  and Create checks the free space before it starts.
- Ticking or unticking a chapter on the Book step is instant (it no longer reloads the whole book).
- Cancel works while levelling, building and exporting; quitting stops FFmpeg, and half-built files are cleaned up.
- The red banner gives the reason in plain words ("The disk is full."), and the status line resets when you open
  another book. The Creating screen can no longer freeze after an unexpected error.
- Crash recovery: if the app closes while making an audiobook, the next launch opens that book and offers Continue.
  Half-written files from the stopped run are cleaned up at launch, an error on a background thread is shown in
  the log instead of going unnoticed, and a hard crash leaves its details in app.log.
- The Book step's chapter list has a tick box on each chapter to skip it, and a Show in Finder button. The Redo
  buttons are gone: Kokoro reads a chapter the same way every time.
- A chosen cover is copied into the chapters folder as cover.jpg (at most 2400 pixels), so it can't go missing.
- The Title and Author hints are always shown; a voice card no longer replays an out-of-date preview; the Create
  step no longer re-reads a long book each time it opens.
- The window reopens at the size and place it was left, with the library pane open or closed as before.
- A proper Mac menu bar: About, File (New Book ⌘N, Open… ⌘O), Window and Help.
- Smaller fixes: the log takes less room in a short window, the update line in Settings wraps, switched-off amber
  buttons turn grey, and the Voice step scrolls to the chosen narrator.
- "The first time, it downloads…" notes appear only when the voice model really is missing: the app checks
  what's already on disk when it opens and before each run (a quick, offline look at the files).
- Chapters are read in number order: "Chapter 2" now comes before "Chapter 10".
- Changing a book's title renames its finished audiobook instead of leaving the old one behind as a second book.
- A line that starts with a number ("1984. Nobody noticed.") keeps the number, and text between < and > is no
  longer dropped unless it is an HTML tag.
- Character voices find speech in single quotes (‘like this’), and a speech that carries on over several
  paragraphs.
- PDF import no longer drops a line in the middle of a page that is only a number or a word like "I".
