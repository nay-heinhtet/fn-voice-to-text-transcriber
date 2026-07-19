# fn-transcriber

Wispr-style system-wide voice typing for Linux. Hold a key, speak, release —
your words are typed into whatever app has focus. Works on Wayland and X11,
in every application, fully offline.

- **Hotkey**: raw evdev capture, so it works globally even on Wayland
- **Audio**: PipeWire (`pw-record`)
- **Speech-to-text**: [faster-whisper](https://github.com/SYSTRAN/faster-whisper),
  GPU (CUDA) with automatic CPU fallback
- **Output**: a uinput virtual keyboard types into the focused window;
  clipboard-paste fallback for non-ASCII

## Install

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

## Requirements

- User in the `input` group (read keys globally): `sudo usermod -aG input $USER`
- Write access to `/dev/uinput` (type into apps) — see `install.sh` output
- PipeWire, `notify-send` (optional, for feedback)

## Troubleshooting

- **Characters dropped in some app**: raise `type_delay_ms` in the config.
- **Terminal pastes**: set `paste_combo = "ctrl+shift+v"` and `mode = "paste"`.
- **Wrong language detected**: pin it, e.g. `language = "en"`.
- **GPU not used**: check `fn-transcriber test <wav>` output; it prints the
  device. CUDA needs the pip-installed cuBLAS/cuDNN (install.sh handles this).
