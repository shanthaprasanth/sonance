"""Small, non-blocking desktop notification helper.

Sonance only notifies when the user has enabled it in Settings and the
session provides ``notify-send``.  Sending is best-effort: a missing tool or
a failing notification daemon must never interrupt audio control.
"""

from __future__ import annotations

import shutil
import subprocess


def available() -> bool:
    return shutil.which("notify-send") is not None


def notify(title: str, body: str) -> bool:
    """Send a desktop notification.  Returns False when it could not start."""
    if not available():
        return False
    try:
        subprocess.Popen(
            [
                "notify-send",
                "--app-name=Sonance",
                "--icon=sonance",
                "--urgency=low",
                str(title)[:120],
                str(body)[:512],
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        return False
    return True
