"""fn-transcriber: hold a key, speak, release — text appears in the focused app.

Subcommands:
  run          start the daemon (default)
  detect-key   discover what your Fn (or other) key emits
  test FILE    transcribe an audio file and print the result
  type-test T  type text into the focused window after a 3s delay
"""

import argparse
import sys
import threading
import time

from . import config as config_mod
from .notify import notify

IS_WINDOWS = sys.platform == "win32"


def _backend():
    """Platform module exposing Recorder, HotkeyListener, Injector,
    detect_keys."""
    if IS_WINDOWS:
        from . import win as mod
    else:
        import types

        from . import audio, hotkey, inject
        mod = types.SimpleNamespace(
            Recorder=audio.Recorder,
            HotkeyListener=hotkey.HotkeyListener,
            Injector=inject.Injector,
            detect_keys=hotkey.detect_keys,
        )
    return mod


def _key_names(cfg) -> list[str]:
    """[hotkey] key may be one name or a list of names; any of them triggers."""
    key = cfg.get("hotkey", "key")
    return [key] if isinstance(key, str) else list(key)


def _key_label(cfg) -> str:
    return " or ".join(_key_names(cfg))


class App:
    # states
    IDLE, HELD, LATCHED, DRAIN, COMBO = range(5)

    def __init__(self, cfg):
        self.cfg = cfg
        self.tap_s = cfg.get("hotkey", "tap_ms") / 1000.0
        self.use_notify = cfg.get("ui", "notify")
        self.state = self.IDLE
        self.pressed_at = 0.0
        self.lock = threading.Lock()

        from .engine import Engine
        backend = _backend()
        Recorder, Injector = backend.Recorder, backend.Injector

        print("Loading model (first run downloads it) ...", flush=True)
        self.engine = Engine(
            model=cfg.get("engine", "model"),
            device=cfg.get("engine", "device"),
            language=cfg.get("engine", "language"),
        )
        print(f"Model ready on {self.engine.device}.", flush=True)
        self.recorder = Recorder()
        self.injector = Injector(
            type_delay_ms=cfg.get("inject", "type_delay_ms"),
            paste_combo=cfg.get("inject", "paste_combo"),
        )
        self._notify("Ready", f"model on {self.engine.device} — "
                     f"hold {_key_label(cfg)} and speak")

    def _notify(self, summary, body="", ms=2000):
        if self.use_notify:
            notify(summary, body, ms)

    # -- hotkey callbacks (listener thread) --

    def on_press(self):
        with self.lock:
            if self.state == self.IDLE:
                self.state = self.HELD
                self.pressed_at = time.monotonic()
                self.recorder.start()
                self._notify("Listening…", "release (or tap again) to insert",
                             ms=60000)
            elif self.state == self.LATCHED:
                self.state = self.DRAIN
                self._finish()

    def on_release(self):
        with self.lock:
            if self.state == self.HELD:
                if time.monotonic() - self.pressed_at < self.tap_s:
                    self.state = self.LATCHED  # tap: keep recording
                else:
                    self.state = self.IDLE
                    self._finish()
            elif self.state in (self.DRAIN, self.COMBO):
                self.state = self.IDLE

    def on_other_key(self, code):
        # Another key while the hotkey is held = a keyboard shortcut
        # (Ctrl+C etc.), not dictation. Bail out quietly.
        with self.lock:
            if self.state == self.HELD:
                self.state = self.COMBO
                self.recorder.abort()
                # replace the long-lived "Listening…" bubble with one that
                # expires almost immediately
                self._notify("✕", ms=400)

    # -- pipeline --

    def _finish(self):
        wav, duration = self.recorder.stop()
        if wav is None or duration < 0.4:
            if wav:
                wav.unlink(missing_ok=True)
            self._notify("Too short", "nothing transcribed", ms=1200)
            return
        threading.Thread(target=self._transcribe_and_type, args=(wav,),
                         daemon=True).start()

    def _transcribe_and_type(self, wav):
        try:
            self._notify("Transcribing…", ms=30000)
            t0 = time.monotonic()
            text = self.engine.transcribe(wav)
            dt = time.monotonic() - t0
            if not text:
                self._notify("Heard nothing", ms=1500)
                return
            if self.cfg.get("inject", "append_space"):
                text += " "
            if self.cfg.get("inject", "mode") == "paste":
                self.injector.paste_text(text)
            else:
                self.injector.type_text(text)
            shown = text.strip()
            if len(shown) > 80:
                shown = shown[:77] + "…"
            self._notify(f"✓ {shown}", f"{dt:.1f}s", ms=2500)
            print(f"[{dt:5.1f}s] {text.strip()}", flush=True)
        except Exception as exc:  # noqa: BLE001 — daemon must not die
            self._notify("Transcription failed", str(exc), ms=4000)
            print(f"error: {exc}", file=sys.stderr, flush=True)
        finally:
            wav.unlink(missing_ok=True)

    def run(self):
        HotkeyListener = _backend().HotkeyListener
        key = _key_label(self.cfg)
        listener = HotkeyListener(_key_names(self.cfg), self.on_press, self.on_release,
                                  self.on_other_key)
        print(f"Listening for {key}. Hold to talk, tap to toggle. "
              "Ctrl+C to quit.", flush=True)
        try:
            listener.run()
        except KeyboardInterrupt:
            pass
        finally:
            self.recorder.abort()
            self.injector.close()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="fn-transcriber",
                                     description=__doc__ or "")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("run", help="start the daemon (default)")
    d = sub.add_parser("detect-key", help="show key events to find your key")
    d.add_argument("--seconds", type=float, default=15)
    t = sub.add_parser("test", help="transcribe an audio file")
    t.add_argument("file")
    tt = sub.add_parser("type-test", help="type text after 3s delay")
    tt.add_argument("text")
    args = parser.parse_args(argv)

    cfg = config_mod.load()
    config_mod.write_default()

    if args.cmd == "detect-key":
        _backend().detect_keys(args.seconds)
    elif args.cmd == "test":
        from .engine import Engine
        eng = Engine(cfg.get("engine", "model"), cfg.get("engine", "device"),
                     cfg.get("engine", "language"))
        t0 = time.monotonic()
        text = eng.transcribe(args.file)
        print(f"device={eng.device}  time={time.monotonic() - t0:.2f}s")
        print(text)
    elif args.cmd == "type-test":
        Injector = _backend().Injector
        inj = Injector(type_delay_ms=cfg.get("inject", "type_delay_ms"),
                       paste_combo=cfg.get("inject", "paste_combo"))
        print("Focus the target window — typing in 3s ...")
        time.sleep(3)
        inj.type_text(args.text)
        inj.close()
    else:
        App(cfg).run()


if __name__ == "__main__":
    main()
