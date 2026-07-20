#!/usr/bin/env bash
# Idempotent setup: venv, deps, editable install, optional systemd user service.
set -euo pipefail
cd "$(dirname "$0")"

PY=python3.12
command -v $PY >/dev/null || PY=python3

# Venvs need symlinks; on exFAT/NTFS mounts fall back to ~/.local/venvs.
VENV="${VENV_DIR:-$PWD/.venv}"
if [ ! -d "$VENV" ]; then
    if ln -s . .symlink-test 2>/dev/null; then
        rm -f .symlink-test
    else
        VENV="$HOME/.local/venvs/fn-transcriber"
        echo "Filesystem here can't hold a venv; using $VENV"
    fi
    $PY -m venv "$VENV"
fi
"$VENV/bin/pip" install --upgrade pip -q
"$VENV/bin/pip" install -q faster-whisper evdev nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
"$VENV/bin/pip" install -q -e .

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
    sed "s|^ExecStart=.*|ExecStart=$VENV/bin/fn-transcriber run|" \
        systemd/fn-transcriber.service > ~/.config/systemd/user/fn-transcriber.service
    systemctl --user daemon-reload
    systemctl --user enable --now fn-transcriber.service
    echo "Service enabled. Logs: journalctl --user -u fn-transcriber -f"
else
    echo "Done. Run:  $VENV/bin/fn-transcriber"
    echo "Autostart:  ./install.sh --service"
fi
