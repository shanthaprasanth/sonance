"""Safe subprocess helpers shared by the audio backends.

Every external command is executed with an argument list (never a shell
string), a timeout, and captured output.  Failures raise
:class:`BackendError` with a message suitable for display in the UI.
"""

from __future__ import annotations

import shutil
import subprocess


class BackendError(RuntimeError):
    """A user-facing backend failure (missing tool, timeout, bad exit)."""


def run_command(args: list[str], timeout: float = 10.0) -> subprocess.CompletedProcess:
    if not args or not shutil.which(args[0]):
        raise BackendError(f"Required tool not found: {args[0] if args else '?'}")
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise BackendError(f"Command timed out: {' '.join(args)}") from None
    except OSError as exc:
        raise BackendError(f"Could not run {' '.join(args)}: {exc}") from None


def run_ok(args: list[str], timeout: float = 10.0, context: str = "") -> str:
    proc = run_command(args, timeout=timeout)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        label = context or " ".join(args)
        raise BackendError(f"{label} failed ({detail or 'exit ' + str(proc.returncode)}).")
    return proc.stdout


def tool_available(name: str) -> bool:
    return shutil.which(name) is not None
