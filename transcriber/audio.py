"""Microphone capture via pw-record (PipeWire)."""

import os
import signal
import subprocess
import tempfile
import time
from pathlib import Path


class Recorder:
    def __init__(self, sample_rate: int = 16000):
        self.sample_rate = sample_rate
        self._proc: subprocess.Popen | None = None
        self._path: Path | None = None
        self._started_at: float = 0.0

    @property
    def recording(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(self):
        if self.recording:
            return
        fd, name = tempfile.mkstemp(prefix="fn-transcriber-", suffix=".wav")
        os.close(fd)
        self._path = Path(name)
        self._proc = subprocess.Popen(
            [
                "pw-record",
                f"--rate={self.sample_rate}",
                "--channels=1",
                "--format=s16",
                str(self._path),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self._started_at = time.monotonic()

    def stop(self) -> tuple[Path | None, float]:
        """Stop and return (wav_path, duration_seconds). Path is None if
        nothing was recorded. Caller deletes the file."""
        if self._proc is None:
            return None, 0.0
        duration = time.monotonic() - self._started_at
        self._proc.send_signal(signal.SIGTERM)
        try:
            self._proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()
        self._proc = None
        path, self._path = self._path, None
        if path and path.exists() and path.stat().st_size > 44:  # > wav header
            return path, duration
        if path:
            path.unlink(missing_ok=True)
        return None, duration

    def abort(self):
        path, _ = self.stop()
        if path:
            path.unlink(missing_ok=True)
