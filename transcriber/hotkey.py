"""Global hotkey listening via evdev — works in every app, X11 or Wayland.

Requires read access to /dev/input/event* (be in the `input` group).
"""

import select
import time

import evdev
from evdev import ecodes


# Our own uinput device must never be monitored (it presses Ctrl/Shift when
# injecting, which would re-trigger the hotkey).
VIRTUAL_KBD_NAME = "fn-transcriber-keyboard"

# Keys that count as "the user is doing a keyboard shortcut" while the hotkey
# is held: real keyboard keys plus mouse buttons. Touchpad contact events
# (BTN_TOUCH etc.) are excluded so resting a palm doesn't cancel dictation.
_COMBO_BUTTONS = {ecodes.BTN_LEFT, ecodes.BTN_RIGHT, ecodes.BTN_MIDDLE,
                  ecodes.BTN_SIDE, ecodes.BTN_EXTRA}


def _is_combo_key(code: int) -> bool:
    return code < 0x100 or code in _COMBO_BUTTONS


def _is_key_device(dev: evdev.InputDevice) -> bool:
    caps = dev.capabilities()
    return ecodes.EV_KEY in caps


class HotkeyListener:
    """Watches every key-capable device; calls on_press/on_release for the
    hotkey, and on_other_key when a different key/button fires (so a modifier
    hotkey like Ctrl can tell dictation apart from Ctrl+C).

    Runs in the calling thread (blocking). Survives device unplug/replug by
    rescanning periodically.
    """

    RESCAN_SECONDS = 5.0

    def __init__(self, key_names, on_press, on_release, on_other_key=None):
        if isinstance(key_names, str):
            key_names = [key_names]
        for name in key_names:
            if name not in ecodes.ecodes:
                raise ValueError(f"Unknown key name: {name}")
        self.keycodes = {ecodes.ecodes[n] for n in key_names}
        self.key_name = " / ".join(key_names)
        self._held: set[int] = set()  # trigger keys currently down
        self.on_press = on_press
        self.on_release = on_release
        self.on_other_key = on_other_key
        self._devices: dict[str, evdev.InputDevice] = {}
        self._running = False

    def _rescan(self):
        current = set(evdev.list_devices())
        for path in list(self._devices):
            if path not in current:
                try:
                    self._devices.pop(path).close()
                except OSError:
                    pass
        self._has_hotkey_device = False
        for path in current:
            try:
                dev = self._devices.get(path) or evdev.InputDevice(path)
            except OSError:
                continue
            caps = dev.capabilities()
            keys = caps.get(ecodes.EV_KEY, [])
            if self.keycodes & set(keys):
                self._has_hotkey_device = True
            if keys and dev.name != VIRTUAL_KBD_NAME:
                self._devices[path] = dev
            elif path not in self._devices:
                dev.close()

    def run(self):
        self._running = True
        self._rescan()
        if not self._has_hotkey_device:
            print(f"WARNING: no input device can emit {self.key_name} — if "
                  "that's your laptop's Fn key, firmware is swallowing it.\n"
                  "Run `fn-transcriber detect-key`, press candidate keys, and "
                  "set [hotkey] key in ~/.config/fn-transcriber/config.toml "
                  "(KEY_RIGHTCTRL works well).", flush=True)
        last_scan = time.monotonic()
        while self._running:
            now = time.monotonic()
            if now - last_scan > self.RESCAN_SECONDS:
                self._rescan()
                last_scan = now
                if not self._devices:
                    time.sleep(1)
                    continue
            r, _, _ = select.select(list(self._devices.values()), [], [], 1.0)
            for dev in r:
                try:
                    for event in dev.read():
                        self._handle(event)
                except OSError:
                    # device unplugged; next rescan cleans it up
                    self._devices.pop(dev.path, None)

    def _handle(self, event):
        if event.type != ecodes.EV_KEY:
            return
        if event.code in self.keycodes:
            # Several trigger keys: start on the first down, stop on the last up.
            if event.value == 1:
                if not self._held:
                    self.on_press()
                self._held.add(event.code)
            elif event.value == 0 and event.code in self._held:
                self._held.discard(event.code)
                if not self._held:
                    self.on_release()
            # value == 2 (autorepeat) ignored
        elif (self.on_other_key and event.value in (1, 2)
              and _is_combo_key(event.code)):
            self.on_other_key(event.code)

    def stop(self):
        self._running = False


def detect_keys(seconds: float = 15.0):
    """Print every key press seen on any input device. Used to discover what
    (if anything) the Fn key emits."""
    devs = []
    for path in evdev.list_devices():
        try:
            dev = evdev.InputDevice(path)
        except OSError:
            continue
        if _is_key_device(dev):
            devs.append(dev)
        else:
            dev.close()
    if not devs:
        print("No readable input devices. Are you in the `input` group?")
        return
    print(f"Listening on {len(devs)} devices for {seconds:.0f}s — "
          "press the key you want to use (e.g. Fn) ...")
    deadline = time.monotonic() + seconds
    seen = set()
    while time.monotonic() < deadline:
        r, _, _ = select.select(devs, [], [], 0.5)
        for dev in r:
            try:
                events = list(dev.read())
            except OSError:
                continue
            for event in events:
                if event.type == ecodes.EV_KEY and event.value == 1:
                    name = ecodes.bytype[ecodes.EV_KEY].get(
                        event.code, str(event.code))
                    if isinstance(name, list):
                        name = name[0]
                    print(f"  {name}  (code {event.code})  from: {dev.name}")
                    seen.add(name)
    if seen:
        print("\nPut your chosen key in ~/.config/fn-transcriber/config.toml "
              "under [hotkey] key = \"...\"")
    else:
        print("\nNo key events seen. If you pressed Fn, your laptop handles it "
              "in firmware — pick another key (e.g. KEY_RIGHTCTRL).")
