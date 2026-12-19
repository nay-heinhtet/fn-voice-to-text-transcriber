# fn-transcriber

Wispr-style system-wide voice typing for Linux and Windows. Hold a key, speak,
release — your words are typed into whatever app has focus, in every
application, fully offline.

- **Speech-to-text**: [faster-whisper](https://github.com/SYSTRAN/faster-whisper),
  GPU (CUDA) with automatic CPU fallback — audio never leaves your machine
- **Linux**: evdev hotkey capture (Wayland and X11), PipeWire recording,
  uinput virtual-keyboard typing with clipboard-paste fallback
- **Windows**: pynput global hotkey + Unicode typing, sounddevice recording

## Install (Linux)

```bash
./install.sh            # venv + deps
.venv/bin/fn-transcriber
```

First run downloads the Whisper model (~500 MB for `small`).

## Pick your key

Most laptops handle the Fn key in firmware — the OS never sees it. Find a key
that works:

```bash
.venv/bin/fn-transcriber detect-key   # press candidate keys, see their names
```

Then set it in `~/.config/fn-transcriber/config.toml`:

```toml
[hotkey]
key = "KEY_RIGHTCTRL"   # or KEY_FN if your laptop exposes it, KEY_CAPSLOCK, ...
# several keys: key = ["KEY_FN", "KEY_RIGHTCTRL"]  (any of them triggers)
```

## Use

- **Hold** the key, speak, release → text is typed at the cursor
- **Tap** the key → recording latches on; tap again to stop and insert

Modifier keys (Ctrl, Alt, …) are safe to use as the hotkey: if any other key
or mouse button is pressed while it's held, it's treated as a normal keyboard
shortcut and the recording is cancelled. Set `tap_ms = 0` to disable tap-latch
and get pure push-to-talk.

## Autostart

```bash
./install.sh --service
journalctl --user -u fn-transcriber -f   # logs
```

## Config

`~/.config/fn-transcriber/config.toml` (created on first run) — model size,
language, typing vs paste mode, keystroke delay, notifications. Restart the
daemon after changes.

## Install (Windows)

Needs [Python 3.12 (64-bit)](https://www.python.org/downloads/) — tick
"Add python.exe to PATH" in the installer. Then, in the project folder:

```bat
py -3.12 -m venv .venv
.venv\Scripts\pip install -e .
:: NVIDIA GPU only — skip these two on other machines (CPU mode works fine):
.venv\Scripts\pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
```

Pick a key and run:

```bat
.venv\Scripts\fn-transcriber detect-key
.venv\Scripts\fn-transcriber
```

Set the key in `C:\Users\<you>\.config\fn-transcriber\config.toml` (created on
first run) — both styles work: `key = "ctrl_l"` or `key = "KEY_LEFTCTRL"`.

Windows specifics:

- No desktop notifications; a system beep means the mic is on. Keep the
  console window around to see transcriptions and errors.
- No NVIDIA GPU / no CUDA? It runs on CPU automatically — a sentence takes
  roughly a second or two with the `small` model.
- Text can't be typed into apps running as Administrator unless the
  transcriber is also run elevated.
- Autostart: press Win+R, type `shell:startup`, and drop in a shortcut to
  `.venv\Scripts\fn-transcriber.exe`.

## Requirements (Linux)

- User in the `input` group (read keys globally): `sudo usermod -aG input $USER`
- Write access to `/dev/uinput` (type into apps) — see `install.sh` output
- PipeWire, `notify-send` (optional, for feedback)

## Troubleshooting

- **Characters dropped in some app**: raise `type_delay_ms` in the config.
- **Terminal pastes**: set `paste_combo = "ctrl+shift+v"` and `mode = "paste"`.
- **Wrong language detected**: pin it, e.g. `language = "en"`.
- **GPU not used**: check `fn-transcriber test <wav>` output; it prints the
  device. CUDA needs the pip-installed cuBLAS/cuDNN (install.sh handles this).
