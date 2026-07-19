#!/usr/bin/env bash
# Idempotent setup: venv, deps, editable install, optional systemd user service.
set -euo pipefail
cd "$(dirname "$0")"

PY=python3.12
command -v $PY >/dev/null || PY=python3

if [ ! -d .venv ]; then
    $PY -m venv .venv
fi
.venv/bin/pip install --upgrade pip -q
.venv/bin/pip install -q faster-whisper evdev nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
.venv/bin/pip install -q -e .

# Permissions sanity checks
if ! groups | grep -qw input; then
    echo "NOTE: add yourself to the input group for global hotkeys:"
    echo "  sudo usermod -aG input $USER   (then log out/in)"
fi
if [ ! -w /dev/uinput ]; then
    echo "NOTE: grant uinput access (needed to type into apps):"
    echo "  echo 'KERNEL==\"uinput\", GROUP=\"input\", MODE=\"0660\"' | sudo tee /etc/udev/rules.d/99-fn-transcriber.rules"
    echo "  sudo udevadm control --reload && sudo udevadm trigger"
fi

if [ "${1:-}" = "--service" ]; then
    mkdir -p ~/.config/systemd/user
    cp systemd/fn-transcriber.service ~/.config/systemd/user/
    systemctl --user daemon-reload
    systemctl --user enable --now fn-transcriber.service
    echo "Service enabled. Logs: journalctl --user -u fn-transcriber -f"
else
    echo "Done. Run:  .venv/bin/fn-transcriber"
    echo "Autostart:  ./install.sh --service"
fi
