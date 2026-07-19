"""Desktop notifications; a single replacing bubble so it doesn't stack."""

import shutil
import subprocess

_enabled = shutil.which("notify-send") is not None


def notify(summary: str, body: str = "", ms: int = 2000, icon: str = ""):
    if not _enabled:
        return
    cmd = [
        "notify-send", "-a", "Fn Transcriber", "-t", str(ms),
        "-h", "string:x-canonical-private-synchronous:fn-transcriber",
    ]
    if icon:
        cmd += ["-i", icon]
    cmd.append(summary)
    if body:
        cmd.append(body)
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
