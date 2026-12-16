"""Play audio inside the app: ffmpeg decodes the file and sounddevice plays it.

Works for .m4b, MP3 and WAV on macOS and Windows, and changes speed without changing the pitch (ffmpeg's atempo).
Seeking, pausing and changing speed stop ffmpeg and start it again at the new position, which takes a moment."""
import json
import subprocess
import threading

try:
    import sounddevice as sd
except Exception:  # PortAudio missing (OSError) or no sound system to start (PortAudioError): the app still opens,
    sd = None         # and playing says why it can't

import tools

RATE = 44100
CHUNK = 2048  # frames handed to the sound card at a time (about 46 ms)
SPEEDS = (0.75, 1.0, 1.25, 1.5, 2.0)  # atempo accepts 0.5 to 2.0


def probe(path):
    """(duration in seconds, chapters as a list of (start, title)) read with ffprobe."""
    try:
        result = tools.run(["ffprobe", "-v", "error", "-show_format", "-show_chapters", "-of", "json", str(path)],
                           capture_output=True, text=True)
    except OSError:  # ffprobe missing: playing then says FFmpeg is needed
        return 0.0, []
    try:
        info = json.loads(result.stdout or "{}")
    except ValueError:
        info = {}
    duration = float(info.get("format", {}).get("duration") or 0)
    chapters = [(float(c["start_time"]), (c.get("tags") or {}).get("title") or f"Chapter {i}")
                for i, c in enumerate(info.get("chapters", []), 1)]
    return duration, chapters


def chapter_at(chapters, seconds):
    """Index of the chapter playing at this time, or -1 before the first (or when there are none)."""
    index = -1
    for i, (start, _) in enumerate(chapters):
        if start <= seconds + 0.05:
            index = i
    return index


class Player:
    """Plays one file at a time. The window calls load/play/pause/seek/set_speed; a thread per play feeds the sound
    card. Every value both use is read and changed under one lock, and each play has its own stop event: once a
    play is stopped, its thread can no longer change anything, even if it is slow to end."""

    def __init__(self):
        self.path = None
        self.duration, self.chapters = 0.0, []
        self.speed = 1.0
        self.playing = False
        self.error = None  # set by the playing thread if the sound card or ffmpeg fails
        self._start = 0.0  # file position where the current play began
        self._frames = 0  # frames played since then
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self._proc = None

    def load(self, path, position=0.0):
        self.pause()
        duration, chapters = probe(path)
        with self._lock:
            self.path = str(path)
            self.duration, self.chapters = duration, chapters
            self.error = None
            self._start = self._clamp(position)

    @property
    def position(self):
        with self._lock:
            if self.playing:
                return min(self._start + self._frames / RATE * self.speed, self.duration)
            return self._start

    def play(self):
        with self._lock:
            if self.playing or not self.path:
                return
            if self._start >= self.duration - 0.5:
                self._start = 0.0  # at the end: start over
            self._frames = 0
            self._proc = None
            self._stop = threading.Event()
            self.playing = True
            self._thread = threading.Thread(target=self._run, args=(self._stop, self.path, self._start, self.speed),
                                            daemon=True)
            self._thread.start()

    def pause(self):
        with self._lock:
            if not self.playing:
                return
            position = self.position
            self._stop.set()  # from here on that play's thread changes nothing
            proc, thread = self._proc, self._thread
            self._proc = None
            self.playing = False
            self._start = position
        # A play still starting ffmpeg sees the stop as soon as ffmpeg is running, and ends it itself.
        if proc:
            proc.kill()  # its pipe then runs dry, so a read waiting on it returns
        if thread:
            thread.join(timeout=2)

    def seek(self, seconds):
        with self._lock:
            was_playing = self.playing
        self.pause()
        with self._lock:
            self._start = self._clamp(seconds)
        if was_playing:
            self.play()

    def set_speed(self, speed):
        with self._lock:
            was_playing = self.playing
        self.pause()
        with self._lock:
            self.speed = speed
        if was_playing:
            self.play()

    def _clamp(self, seconds):
        return max(0.0, min(float(seconds), self.duration))

    def _fail(self, stop, error):
        """This play couldn't start or carry on: stay paused where it got to (unless it was already stopped)."""
        with self._lock:
            if stop.is_set():
                return
            self.error = error
            self._start = self.position
            self.playing = False

    def _run(self, stop, path, start, speed):
        if sd is None:
            return self._fail(stop, "No audio output: no sound device, or the PortAudio library is missing")
        if not tools.find("ffmpeg"):
            return self._fail(stop, tools.MISSING_FFMPEG)
        try:
            proc = tools.popen(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-i", path, "-vn",
                                "-af", f"atempo={speed}", "-f", "s16le", "-ac", "2", "-ar", str(RATE), "-"],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as e:  # ffmpeg went missing or can't be started
            return self._fail(stop, str(e))
        with self._lock:
            stopped = stop.is_set()  # paused while ffmpeg was starting: pause() had no ffmpeg to end
            if not stopped:
                self._proc = proc
        error, finished = None, False
        try:
            if not stopped:
                with sd.RawOutputStream(samplerate=RATE, channels=2, dtype="int16") as stream:
                    while not stop.is_set():
                        data = proc.stdout.read(CHUNK * 4)  # 2 channels x 2 bytes
                        if not data:
                            finished = True
                            break
                        stream.write(data)
                        with self._lock:
                            if stop.is_set():
                                break
                            self._frames += len(data) // 4
                    if stop.is_set():
                        stream.abort()  # drop what's queued so pausing is instant
        except Exception as e:  # no sound device, unreadable file
            error = str(e)
        finally:
            proc.kill()
            proc.wait()
            if proc.stdout:
                proc.stdout.close()
            with self._lock:
                if self._proc is proc:
                    self._proc = None
        if error:
            self._fail(stop, error)
        elif finished:
            with self._lock:
                if not stop.is_set():  # reached the end: stay paused there
                    self._start = self.duration
                    self.playing = False
