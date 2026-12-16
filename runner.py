"""Running a preview or an audiobook on a worker thread, and showing what it reports.

A part of the main window (gui.App); self is the App."""
import threading
import time
import traceback
from contextlib import suppress
from pathlib import Path

import audiobook
import book_settings
import desktop
import downloads
import estimate
import library
import paths
import problems
import recovery
import run_settings
import tools
from gui_common import OFFLINE, TK_FINALIZERS, voice_info


class Runner:
    def log(self, message):
        self.messages.put(("log", message))

    def poll(self):
        """Show what the worker reported. The next check is always scheduled, even if showing one message fails, so
        the Creating screen never freezes while narration carries on."""
        try:
            self.poll_once()
        except Exception as e:
            traceback.print_exc()
            with suppress(Exception):
                self.notify(f"Unexpected error: {e}")
        finally:
            self.after(100, self.poll)

    def poll_once(self):
        while not TK_FINALIZERS.empty():
            finalize, obj = TK_FINALIZERS.get()
            with suppress(Exception):  # as in __del__, a failed cleanup is not worth reporting
                finalize(obj)
        while not self.messages.empty():
            kind, *rest = self.messages.get()
            if kind == "progress":
                if self.view == "creating":
                    stage, done, total, *details = rest
                    if stage == "chapter":
                        self.chapter_done(done, details[0] if details else None)
                    elif stage == "rest":
                        self.note_rest(bool(done))
                    elif stage == "text":
                        self.text_progress(done, total, details[0] if details else {})
                    else:
                        self.step_progress(stage, done, total)
            elif kind == "imported":
                self.finish_import(*rest)
            elif kind == "update":
                self.update_found(rest[0])
            elif kind == "log":
                self._append(rest[0])
            elif kind == "notice":  # an error no one caught (see recovery.catch_errors)
                self.notify(rest[0])
            else:
                self.finish_run(kind, *rest)

    def finish_run(self, kind, *rest):
        self.running = False
        self.end_run()
        self.keep_awake.stop()
        self.previewing = None
        self.refresh_play_buttons()
        self.plan_key = None  # chapters may have been made, so the Create step looks at the book again
        self.set_preview_buttons("normal")
        self.build_btn.configure(state="normal")
        if kind == "done" and not rest[0].sample:
            with suppress(OSError):  # a chapters folder that can't be written to: the book is found in out/ instead
                library.record_output(rest[0].chapters, rest[1])
        self.library.refresh()  # a book may have just been finished
        if kind == "done":
            args, out = rest
            if args.sample:
                # Each voice has one preview file, so earlier settings that made the same file no longer match it.
                self.fresh_previews = {key: path for key, path in self.fresh_previews.items() if path != out}
                self.fresh_previews[self.pending_preview] = out
                self.set_preview("ready", out)
                self.play_preview()
            else:
                if self.finish_started is not None and not args.mp3:  # learn how long putting a book together takes
                    with suppress(OSError):
                        estimate.remember_finish(getattr(self, "run_audio", 0),
                                                 (time.monotonic() - self.finish_started) / 60)
                self.show_ring(1)
                self.show_done(args, out, len(self.chapters))
                self.tell_user("Your audiobook is ready", f"{args.title} has finished.")
            return
        self.set_preview("idle")
        stopped_in = None
        was_creating = self.view == "creating"
        if was_creating:
            # The row's text says "Narrating… 42%" once a paragraph is done, so the chapter is tracked, not read back.
            stopped_in = self.narrating_in
            self.show_view("setup")
        if kind == "cancelled":
            self._append("Cancelled. Finished chapters are kept; click Create audiobook to continue.")
        else:
            self._append(rest[0])
            building = stopped_in is None and was_creating
            self.show_problem(rest[0], stopped_in, offline=len(rest) > 1 and rest[1], building=building)
            if was_creating:
                self.tell_user("The audiobook stopped", problems.plain_reason(rest[0]))

    def show_problem(self, message, chapter=None, offline=False, title=None, actions=(), building=False):
        """Explain a failed preview or audiobook in a banner above the step, with the details in the log.

        actions: (button text, command) pairs shown before Show details, for a problem the user can fix right there."""
        if title:
            text = message
        elif offline or OFFLINE.search(message):
            title = "This voice hasn't been downloaded yet"
            text = "Connect to the internet once to download it, then try again. Voices you've used before work offline."
        elif chapter:
            title = f"Narrating stopped in chapter {chapter}"
            text = (f"{problems.plain_reason(message)} Finished chapters are safe. Click Create audiobook to carry on "
                    "from where it stopped.")
        elif building:  # every chapter was narrated; levelling, building or exporting failed
            title = "The audiobook file couldn't be made"
            text = f"{problems.plain_reason(message)} The narrated chapters are safe. Click Create audiobook to try again."
        else:
            title = "Something went wrong"
            text = problems.plain_reason(message)
        self.banner_on_close = None
        self.banner_title.configure(text=title)
        self.banner_text.configure(text=text)
        self.banner_actions(actions)
        self.banner.grid(row=0, column=0, sticky="ew", pady=(0, 16))

    def book_plan(self, args):
        """audiobook.book_plan, kept until a chapter file, the pronunciations or a setting that decides the audio
        changes, so opening the Create step doesn't read and analyse a long book again each time."""
        folder = Path(args.chapters)
        files = sorted((p.name, p.stat().st_mtime_ns) for p in folder.iterdir()
                       if book_settings.is_chapter(p) or p.name in (audiobook.PRONUNCIATIONS_FILE, book_settings.BOOK_FILE))
        key = (run_settings.chapters_key(args), files)
        if key != self.plan_key:
            self.plan = audiobook.book_plan(args)
            self.plan_key = key
        return self.plan

    def tell_user(self, title, message):
        """A book finished or stopped: a notification, a sound and a bounce of the Dock icon (if on in Settings)."""
        if not book_settings.notify_when_done():
            return
        with suppress(Exception):  # nice to have; never worth an error
            desktop.notify(title, message)
        with suppress(Exception):
            desktop.bounce(self)

    def report_callback_exception(self, exc, val, tb):
        # Tk calls this when a button handler raises; show it in the log box, not only in app.log.
        traceback.print_exception(exc, val, tb)
        self.notify(f"Unexpected error: {val}")

    def end_run(self):
        """The audiobook run ended in a way the app saw, so the next launch has nothing to say about it."""
        if getattr(self, "run_marked", False):
            self.run_marked = False
            with suppress(OSError):
                recovery.run_ended()

    def cancel_run(self):
        self.cancel.set()
        self.cancel_btn.configure(state="disabled", text="Cancelling…")

    def render_args(self, sample=False, mp3=False, voice=None):
        """The settings audiobook.run narrates with, as chosen in the window (see run_settings.render_args)."""
        choices = dict(folder=self.folder, voice_a=self.voice_a, voice_b=self.voice_b,
                       title=self.book_title.get(), author=self.author.get(), cover=self.cover_path,
                       gentle=book_settings.gentle(), cast=self.cast)
        choices.update({name: getattr(self, name).get() for name in run_settings.SLIDERS})
        return run_settings.render_args(choices, sample, mp3=mp3, voice=voice)

    @staticmethod
    def preview_key(args):
        return run_settings.preview_key(args)

    def start(self, sample, mp3=False, voice=None):
        if self.running:
            return
        if self.importing:  # the import opens its book when it's done, which would change the book being narrated
            self.notify("Wait for the book being imported to finish first.")
            return
        folder = self.folder
        if not folder:
            self.notify("Choose a chapters folder first.")
            return
        if not Path(folder).is_dir():
            self.notify(f"Chapters folder not found: {folder}")
            return
        files = book_settings.chapter_files(folder)
        if not files:
            self.notify(f"No chapter files (.md or .txt) found in {folder}/")
            return
        if self.cover_path and not Path(self.cover_path).is_file():
            self.notify(f"Cover image not found: {self.cover_path}")
            return
        if tools.missing():  # without FFmpeg the book can't be levelled, joined or played, so say so before narrating
            self.notify(tools.MISSING_FFMPEG)
            self.show_problem(tools.MISSING_FFMPEG, title="FFmpeg is needed")
            return
        args = self.render_args(sample, mp3, voice)
        if not sample:
            # New audiobooks go to the audiobooks folder; MP3s go next to the book's own audiobook, wherever it is.
            made = library.output(library.find(library.load(), self.current_book) or
                                  {"folder": folder, "m4b": None, "name": None}) if mp3 else None
            args.out_dir = str(made.parent if made and made.is_file() else paths.OUT)
            problem = paths.out_problem(args.out_dir)
            if problem:  # checked now, not hours later when the file is written
                self._append(problem)
                self.show_problem(problem,
                                  title="The audiobooks folder isn't available",
                                  actions=[("Choose another folder", self.choose_out_folder),
                                           (self.default_out_text(), self.use_default_out)])
                return
            try:
                chapters, made = self.book_plan(args)
            except Exception:  # a chapter that can't be read now fails with its own message once the run starts
                chapters, made = [], set()
            needs = estimate.plan(chapters, made, args.speed, args.gentle, mp3)
            problem = estimate.space_problem(needs, work=".", out=args.out_dir)
            if problem:  # better now than hours in, with a technical error
                self._append(problem)
                self.show_problem(problem, title="Not enough free disk space")
                return
            self.run_estimate, self.run_finish, self.run_audio = needs["total"], needs["finish"], needs["audio"]
            try:
                args.output_name = library.claim_output(folder, args.title, out=args.out_dir)
            except OSError as e:
                self.notify(f"Couldn't save this book's settings: {e}")
                return
        voice_label = " + ".join(voice_info(v.strip())[0] for v in args.voice.split(","))
        # A quick look at the files on disk: say a download is coming only when one really is.
        self.will_download = downloads.needs_download(audiobook.LazyVoice(args).needed_files())
        self.previewing = voice
        self.pending_preview = self.preview_key(args) if sample else None
        self.save_book()
        self.running = True
        if not sample:  # an audiobook can take hours; a preview is over in a minute
            self.keep_awake.start()
        if not sample and not mp3:  # noticed at the next launch if the app closes before the run ends
            with suppress(OSError):
                recovery.run_started(folder, args.title)
                self.run_marked = True
        self.cancel.clear()
        self.cancel_btn.configure(state="normal", text="Cancel")
        self.set_preview_buttons("disabled")
        self.banner.grid_remove()
        self.build_btn.configure(state="disabled")
        if mp3:
            self._append("Exporting one MP3 per chapter…")
        else:
            note = " (first use downloads the model)" if self.will_download else ""
            self._append(f"{'Previewing' if sample else 'Creating audiobook with'} {voice_label}…{note}")
        if sample:
            self.set_preview("busy")
            self.refresh_play_buttons()
        else:
            args.files = [str(f) for f in files]  # narrate the chapters listed now, whatever changes in the folder
            titles = [audiobook.chapter_title(book_settings.read_text(f), f) for f in files]
            self.begin_creating(args, titles, voice_label)
            self.show_view("creating")
        threading.Thread(target=self.work, args=(args,), daemon=True).start()

    def work(self, args):
        try:
            self.tidy.join()  # the launch's clean up of half-written files must not delete this run's
            out = audiobook.run(args, log=self.log, cancel=self.cancel,
                                progress=lambda *step: self.messages.put(("progress", *step)))
            self.messages.put(("done", args, out))
        except audiobook.Cancelled:
            self.messages.put(("cancelled",))
        except audiobook.ModelNotDownloaded as e:
            self.messages.put(("error", f"Error: {e}", True))
        except BaseException as e:  # anything else, including SystemExit for a book with no chapters
            traceback.print_exc()  # full details go to app.log
            self.messages.put(("error", f"Error: {e}"))
