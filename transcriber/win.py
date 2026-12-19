"""Windows backend: pynput for global hotkey + typing, sounddevice for audio.

Mirrors the interfaces of audio.Recorder, hotkey.HotkeyListener and
inject.Injector so main.py can swap platforms transparently.

Notes vs the Linux backend:
- No desktop notifications; a system beep signals "mic on" instead.
- Injection uses pynput's Unicode typing (SendInput), so there is no
  ASCII-only limitation and no clipboard fallback needed.
- Won't type into windows running as Administrator unless the transcriber
  itself is run elevated.
"""

import os
import tempfile
import threading
import time
import wave
from pathlib import Path

from pynput import keyboard, mouse

SAMPLE_RATE = 16000

# evdev-style names from the shared config → pynput Key attribute names,
# so one config format documents both platforms.
_ALIASES = {
    "KEY_LEFTCTRL": "ctrl_l", "KEY_RIGHTCTRL": "ctrl_r",
    "KEY_LEFTALT": "alt_l", "KEY_RIGHTALT": "alt_r",
    "KEY_LEFTSHIFT": "shift_l", "KEY_RIGHTSHIFT": "shift_r",
    "KEY_LEFTMETA": "cmd", "KEY_RIGHTMETA": "cmd_r",
    "KEY_CAPSLOCK": "caps_lock", "KEY_SCROLLLOCK": "scroll_lock",
    "KEY_PAUSE": "pause", "KEY_INSERT": "insert", "KEY_MENU": "menu",
}


def resolve_key(name: str):
    alias = _ALIASES.get(name)
    if alias is None and name.startswith("KEY_"):
        alias = name[4:].lower()  # KEY_F13 -> f13, KEY_A -> a
    if alias is None:
        alias = name
    key = getattr(keyboard.Key, alias, None)
    if key is not None:
        return key
    if len(alias) == 1:
        return keyboard.KeyCode.from_char(alias)
    raise ValueError(f"Unknown key name for Windows backend: {name}")


class Recorder:
    def __init__(self, sample_rate: int = SAMPLE_RATE):
        self.sample_rate = sample_rate
        self._stream = None
        self._wf = None
        self._path: Path | None = None
        self._started_at = 0.0

    @property
    def recording(self) -> bool:
        return self._stream is not None

    def start(self):
        if self._stream is not None:
            return
        import sounddevice as sd
        fd, name = tempfile.mkstemp(prefix="fn-transcriber-", suffix=".wav")
        os.close(fd)
        self._path = Path(name)
        self._wf = wave.open(name, "wb")
        self._wf.setnchannels(1)
        self._wf.setsampwidth(2)
        self._wf.setframerate(self.sample_rate)

        def callback(indata, frames, t, status):
            if self._wf is not None:
                self._wf.writeframes(bytes(indata))

        self._stream = sd.RawInputStream(
            samplerate=self.sample_rate, channels=1, dtype="int16",
            callback=callback,
        )
        self._stream.start()
        self._started_at = time.monotonic()
        try:
            import winsound
            winsound.MessageBeep()  # audible "mic is on" cue
        except Exception:
            pass

    def stop(self) -> tuple[Path | None, float]:
        if self._stream is None:
            return None, 0.0
        duration = time.monotonic() - self._started_at
        self._stream.stop()
        self._stream.close()
        self._stream = None
        wf, self._wf = self._wf, None
        wf.close()
        path, self._path = self._path, None
        if path and path.exists() and path.stat().st_size > 44:
            return path, duration
        if path:
            path.unlink(missing_ok=True)
        return None, duration

    def abort(self):
        path, _ = self.stop()
        if path:
            path.unlink(missing_ok=True)


class HotkeyListener:
    def __init__(self, key_names, on_press, on_release, on_other_key=None):
        if isinstance(key_names, str):
            key_names = [key_names]
        self.keys = {resolve_key(n) for n in key_names}
        self.key_name = " / ".join(key_names)
        self.on_press = on_press
        self.on_release = on_release
        self.on_other_key = on_other_key
        self._held: set = set()  # trigger keys down (Windows autorepeats key-down)
        self._stop_evt = threading.Event()

    def _press(self, key):
        if key in self.keys:
            if key not in self._held:
                first = not self._held
                self._held.add(key)
                if first:
                    self.on_press()
        elif self.on_other_key:
            self.on_other_key(key)

    def _release(self, key):
        if key in self.keys and key in self._held:
            self._held.discard(key)
            if not self._held:
                self.on_release()

    def _click(self, x, y, button, pressed):
        if pressed and self.on_other_key:
            self.on_other_key(button)

    def run(self):
        with keyboard.Listener(on_press=self._press,
                               on_release=self._release), \
             mouse.Listener(on_click=self._click):
            try:
                while not self._stop_evt.wait(0.5):
                    pass
            except KeyboardInterrupt:
                pass

    def stop(self):
        self._stop_evt.set()


class Injector:
    def __init__(self, type_delay_ms: int = 2, paste_combo: str = "ctrl+v"):
        self.delay = type_delay_ms / 1000.0
        self._kb = keyboard.Controller()

    def type_text(self, text: str):
        if self.delay <= 0:
            self._kb.type(text)
            return
        for ch in text:
            self._kb.type(ch)
            time.sleep(self.delay)

    paste_text = type_text  # SendInput handles Unicode; no clipboard needed

    def close(self):
        pass


def detect_keys(seconds: float = 15.0):
    print(f"Listening for {seconds:.0f}s — press the key you want to use ...")
    seen = set()

    def on_press(key):
        name = getattr(key, "name", None) or getattr(key, "char", None) or str(key)
        if name not in seen:
            seen.add(name)
            print(f"  {name}")

    with keyboard.Listener(on_press=on_press):
        time.sleep(seconds)
    if seen:
        print('\nUse one of these in config.toml, e.g. key = "ctrl_l" '
              '(evdev-style names like KEY_LEFTCTRL also work).')
    else:
        print("\nNo keys seen. If you pressed Fn, the firmware swallows it — "
              "pick another key.")
