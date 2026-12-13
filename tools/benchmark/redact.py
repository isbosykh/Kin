"""Redact sensitive hook payloads: keep path/size/hash, drop content/edits."""
from __future__ import annotations

import hashlib
from typing import Any


def _path_hash(path: str) -> str:
    return hashlib.sha256(path.encode("utf-8", errors="replace")).hexdigest()[:16]


def redact_file_event(event: dict[str, Any]) -> dict[str, Any]:
    """Return path/size (or hash) only — never content or edits text."""
    out: dict[str, Any] = {}
    path = event.get("file_path") or event.get("path")
    if path is not None:
        out["file_path"] = str(path)
        out["path_hash"] = _path_hash(str(path))
    size = event.get("byte_size")
    if size is None and isinstance(event.get("content"), str):
        size = len(event["content"].encode("utf-8", errors="replace"))
    if size is not None:
        out["byte_size"] = int(size)
    edits = event.get("edits")
    if isinstance(edits, list):
        out["edit_hunk_count"] = len(edits)
    return out


def redact(event: dict[str, Any]) -> dict[str, Any]:
    return redact_file_event(event)


def command_meta(command: str | None) -> dict[str, Any]:
    if command is None:
        return {"command_hash": None, "command_len": None}
    raw = str(command)
    return {
        "command_hash": hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()[:16],
        "command_len": len(raw),
    }
