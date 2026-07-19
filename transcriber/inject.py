"""Type text into whatever app has focus, via a uinput virtual keyboard.

Keystroking assumes a US layout for the char→keycode map; anything not in the
map falls back to clipboard+paste (which handles all of Unicode).

Requires write access to /dev/uinput.
"""

import shutil
import subprocess
import time

from evdev import UInput, ecodes as e

# char -> (keycode, needs_shift), US layout
_BASE = {
    " ": e.KEY_SPACE, "\n": e.KEY_ENTER, "\t": e.KEY_TAB,
    "-": e.KEY_MINUS, "=": e.KEY_EQUAL, "[": e.KEY_LEFTBRACE,
    "]": e.KEY_RIGHTBRACE, ";": e.KEY_SEMICOLON, "'": e.KEY_APOSTROPHE,
    "`": e.KEY_GRAVE, "\\": e.KEY_BACKSLASH, ",": e.KEY_COMMA,
    ".": e.KEY_DOT, "/": e.KEY_SLASH,
}
_SHIFTED = {
    "!": e.KEY_1, "@": e.KEY_2, "#": e.KEY_3, "$": e.KEY_4, "%": e.KEY_5,
    "^": e.KEY_6, "&": e.KEY_7, "*": e.KEY_8, "(": e.KEY_9, ")": e.KEY_0,
    "_": e.KEY_MINUS, "+": e.KEY_EQUAL, "{": e.KEY_LEFTBRACE,
    "}": e.KEY_RIGHTBRACE, ":": e.KEY_SEMICOLON, '"': e.KEY_APOSTROPHE,
    "~": e.KEY_GRAVE, "|": e.KEY_BACKSLASH, "<": e.KEY_COMMA,
    ">": e.KEY_DOT, "?": e.KEY_SLASH,
}

CHARMAP: dict[str, tuple[int, bool]] = {}
for ch in "abcdefghijklmnopqrstuvwxyz":
    CHARMAP[ch] = (getattr(e, f"KEY_{ch.upper()}"), False)
    CHARMAP[ch.upper()] = (getattr(e, f"KEY_{ch.upper()}"), True)
for ch in "1234567890":
    CHARMAP[ch] = (getattr(e, f"KEY_{ch}"), False)
for ch, code in _BASE.items():
    CHARMAP[ch] = (code, False)
for ch, code in _SHIFTED.items():
    CHARMAP[ch] = (code, True)

# Whisper likes typographic punctuation; normalize to typeable ASCII.
_NORMALIZE = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "–": "-", "—": " - ", "…": "...", " ": " ",
})


class Injector:
    def __init__(self, type_delay_ms: int = 2, paste_combo: str = "ctrl+v"):
        self.delay = type_delay_ms / 1000.0
        self.paste_combo = paste_combo
        caps = {e.EV_KEY: sorted({code for code, _ in CHARMAP.values()}
                                 | {e.KEY_LEFTSHIFT, e.KEY_LEFTCTRL, e.KEY_V})}
        self.ui = UInput(caps, name="fn-transcriber-keyboard")
        # give the compositor a moment to bind the new keyboard
        time.sleep(0.5)

    def _tap(self, code: int, shift: bool = False, ctrl: bool = False):
        if ctrl:
            self.ui.write(e.EV_KEY, e.KEY_LEFTCTRL, 1)
        if shift:
            self.ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 1)
        self.ui.write(e.EV_KEY, code, 1)
        self.ui.write(e.EV_KEY, code, 0)
        if shift:
            self.ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 0)
        if ctrl:
            self.ui.write(e.EV_KEY, e.KEY_LEFTCTRL, 0)
        self.ui.syn()
        time.sleep(self.delay)

    def type_text(self, text: str):
        text = text.translate(_NORMALIZE)
        if all(ch in CHARMAP for ch in text):
            for ch in text:
                code, shift = CHARMAP[ch]
                self._tap(code, shift=shift)
        else:
            self.paste_text(text)

    def paste_text(self, text: str):
        if not _set_clipboard(text):
            # last resort: type what we can, drop the rest
            for ch in text:
                if ch in CHARMAP:
                    code, shift = CHARMAP[ch]
                    self._tap(code, shift=shift)
            return
        time.sleep(0.15)  # let the clipboard propagate
        shift = "shift" in self.paste_combo
        self._tap(e.KEY_V, shift=shift, ctrl=True)

    def close(self):
        self.ui.close()


def _set_clipboard(text: str) -> bool:
    if shutil.which("wl-copy"):
        p = subprocess.run(["wl-copy"], input=text.encode(), timeout=5)
        return p.returncode == 0
    if shutil.which("qdbus6") or shutil.which("qdbus"):
        qdbus = shutil.which("qdbus6") or shutil.which("qdbus")
        p = subprocess.run(
            [qdbus, "org.kde.klipper", "/klipper",
             "org.kde.klipper.klipper.setClipboardContents", text],
            capture_output=True, timeout=5,
        )
        return p.returncode == 0
    return False
