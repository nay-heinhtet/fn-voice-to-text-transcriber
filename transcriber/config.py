"""Config loading: ~/.config/fn-transcriber/config.toml overlaid on defaults."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "fn-transcriber" / "config.toml"

DEFAULT_TOML = """\
[hotkey]
# evdev key name. Run `fn-transcriber detect-key` and press your key to find it.
# Common values: KEY_FN, KEY_RIGHTCTRL, KEY_CAPSLOCK, KEY_F13
# Use a list to accept several keys: key = ["KEY_FN", "KEY_RIGHTCTRL"]
key = "KEY_FN"
# A release within this many ms counts as a tap: recording latches on until the
# next tap. Held longer = push-to-talk (release stops recording).
tap_ms = 400

[engine]
# tiny/base/small/medium/large-v3/distil-large-v3 (or any faster-whisper model id)
model = "small"
# auto = try CUDA, fall back to CPU
device = "auto"
# Force a language code like "en" to skip auto-detection (faster, more stable)
language = ""

[inject]
# type = keystroke the text via a virtual keyboard (works everywhere, ASCII)
# paste = put text in clipboard and send the paste combo
mode = "type"
# Delay between keystrokes in ms (raise if an app drops characters)
type_delay_ms = 2
# Combo used in paste mode / for non-ASCII fallback. Terminals want ctrl+shift+v.
paste_combo = "ctrl+v"
# Append a trailing space so consecutive dictations don't run together
append_space = true

[ui]
notify = true
"""

DEFAULTS: dict = tomllib.loads(DEFAULT_TOML)


@dataclass
class Config:
    raw: dict = field(default_factory=dict)

    def get(self, section: str, key: str):
        try:
            return self.raw[section][key]
        except KeyError:
            return DEFAULTS[section][key]


def load() -> Config:
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "rb") as f:
            return Config(tomllib.load(f))
    return Config()


def write_default() -> Path:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(DEFAULT_TOML)
    return CONFIG_PATH
