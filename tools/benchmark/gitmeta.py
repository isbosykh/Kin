"""Best-effort git branch/commit for sessionStart."""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _run(args: list[str]) -> str | None:
    try:
        proc = subprocess.run(
            args,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if proc.returncode != 0:
            return None
        return (proc.stdout or "").strip() or None
    except Exception:
        return None


def git_branch() -> str | None:
    return _run(["git", "rev-parse", "--abbrev-ref", "HEAD"])


def git_commit() -> str | None:
    return _run(["git", "rev-parse", "HEAD"])


def capture() -> tuple[str | None, str | None]:
    return git_branch(), git_commit()
