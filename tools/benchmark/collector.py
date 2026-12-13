"""Normalize Cursor hook JSON → SQLite rows. Fail-open callers wrap this."""
from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.benchmark import config as cfg
from tools.benchmark import db as dbmod
from tools.benchmark import gitmeta
from tools.benchmark import redact

_collecting_lock = threading.Lock()
_collecting_active = 0
_collecting_prev: str | None = None

_IGNORE_PATH_PREFIXES = (
    Path("tools") / "benchmark" / "data",
    Path("tools") / "benchmark" / "reports",
    Path(".cursor") / "hooks",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _null(v: Any) -> Any:
    if v is None or v == "":
        return None
    return v


def _begin_collecting() -> bool:
    """Return False if externally blocked (OFF or inherited COLLECTING)."""
    global _collecting_active, _collecting_prev
    if not cfg.is_enabled():
        return False
    with _collecting_lock:
        # Skip only when parent set the flag and we are not already collecting.
        if os.environ.get("KIN_BENCHMARK_COLLECTING", "").strip() == "1" and _collecting_active == 0:
            return False
        if _collecting_active == 0:
            _collecting_prev = os.environ.get("KIN_BENCHMARK_COLLECTING")
            os.environ["KIN_BENCHMARK_COLLECTING"] = "1"
        _collecting_active += 1
        return True


def _end_collecting() -> None:
    global _collecting_active, _collecting_prev
    with _collecting_lock:
        _collecting_active = max(0, _collecting_active - 1)
        if _collecting_active == 0:
            if _collecting_prev is None:
                os.environ.pop("KIN_BENCHMARK_COLLECTING", None)
            else:
                os.environ["KIN_BENCHMARK_COLLECTING"] = _collecting_prev
            _collecting_prev = None


def _task_meta(task: Any) -> tuple[int | None, str | None]:
    if task is None:
        return None, None
    raw = str(task).encode("utf-8", errors="replace")
    return len(raw), hashlib.sha256(raw).hexdigest()[:16]


def _is_ignored_path(raw: str | None) -> bool:
    """Skip telemetry for benchmark runtime / hook self-touch paths."""
    if not raw:
        return False
    try:
        path = Path(raw)
        if not path.is_absolute():
            path = (cfg.ROOT / path).resolve()
        else:
            path = path.resolve()
        root = cfg.ROOT.resolve()
        for rel in _IGNORE_PATH_PREFIXES:
            base = (root / rel).resolve()
            try:
                path.relative_to(base)
                return True
            except ValueError:
                continue
        return False
    except Exception:
        return False


def _write_event(con, event: dict[str, Any]) -> None:
    name = event.get("hook_event_name") or event.get("event") or ""
    ts = _now()
    conv = _null(event.get("conversation_id"))

    if name == "sessionStart":
        branch, commit = None, None
        try:
            branch, commit = gitmeta.capture()
        except Exception:
            pass
        roots = event.get("workspace_roots")
        root = None
        if isinstance(roots, list) and roots:
            root = str(roots[0])
        elif event.get("workspace_root"):
            root = str(event["workspace_root"])
        sid = event.get("session_id")
        if not sid:
            return
        con.execute(
            """
            INSERT INTO sessions(
              session_id, conversation_id, model, model_id, cursor_version,
              composer_mode, is_background_agent, workspace_root,
              git_branch, git_commit, started_at,
              total_tokens, input_tokens, output_tokens, cost
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,NULL,NULL)
            ON CONFLICT(session_id) DO UPDATE SET
              conversation_id=COALESCE(excluded.conversation_id, sessions.conversation_id),
              model=COALESCE(excluded.model, sessions.model),
              model_id=COALESCE(excluded.model_id, sessions.model_id),
              cursor_version=COALESCE(excluded.cursor_version, sessions.cursor_version),
              composer_mode=COALESCE(excluded.composer_mode, sessions.composer_mode),
              is_background_agent=COALESCE(excluded.is_background_agent, sessions.is_background_agent),
              workspace_root=COALESCE(excluded.workspace_root, sessions.workspace_root),
              git_branch=COALESCE(excluded.git_branch, sessions.git_branch),
              git_commit=COALESCE(excluded.git_commit, sessions.git_commit)
            """,
            (
                str(sid),
                _null(event.get("conversation_id")),
                _null(event.get("model")),
                _null(event.get("model_id")),
                _null(event.get("cursor_version")),
                _null(event.get("composer_mode")),
                1 if event.get("is_background_agent") else (0 if "is_background_agent" in event else None),
                root,
                branch,
                commit,
                ts,
            ),
        )
        return

    if name == "sessionEnd":
        sid = event.get("session_id")
        if sid:
            con.execute(
                "UPDATE sessions SET ended_at=? WHERE session_id=?",
                (ts, str(sid)),
            )
        return

    if name == "subagentStart":
        sub_id = event.get("subagent_id")
        if not sub_id:
            return
        sub_conv = _null(event.get("conversation_id") or event.get("parent_conversation_id"))
        task_len, task_hash = _task_meta(event.get("task"))
        con.execute(
            """
            INSERT INTO subagents(
              subagent_id, conversation_id, subagent_type, task_len, task_hash,
              subagent_model, is_parallel_worker, status, started_at
            ) VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(subagent_id) DO UPDATE SET
              conversation_id=COALESCE(excluded.conversation_id, subagents.conversation_id),
              subagent_type=COALESCE(excluded.subagent_type, subagents.subagent_type),
              task_len=COALESCE(excluded.task_len, subagents.task_len),
              task_hash=COALESCE(excluded.task_hash, subagents.task_hash),
              is_parallel_worker=COALESCE(excluded.is_parallel_worker, subagents.is_parallel_worker)
            """,
            (
                str(sub_id),
                sub_conv,
                _null(event.get("subagent_type")),
                task_len,
                task_hash,
                _null(event.get("subagent_model") or event.get("model")),
                1 if event.get("is_parallel_worker") else (0 if "is_parallel_worker" in event else None),
                "running",
                ts,
            ),
        )
        return

    if name == "subagentStop":
        sub_id = event.get("subagent_id")
        if not sub_id:
            return
        mod_count = event.get("modified_file_count")
        if mod_count is None:
            modified_files = event.get("modified_files")
            if isinstance(modified_files, list):
                mod_count = len(modified_files)
        con.execute(
            """
            UPDATE subagents SET
              status=?,
              duration_ms=?,
              message_count=?,
              tool_call_count=?,
              loop_count=?,
              modified_file_count=?,
              stopped_at=?
            WHERE subagent_id=?
            """,
            (
                _null(event.get("status")),
                event.get("duration_ms"),
                event.get("message_count"),
                event.get("tool_call_count"),
                event.get("loop_count"),
                mod_count,
                ts,
                str(sub_id),
            ),
        )
        return

    if name in ("beforeReadFile", "afterFileEdit"):
        meta = redact.redact_file_event(event)
        if _is_ignored_path(meta.get("file_path") or event.get("file_path") or event.get("path")):
            return
        phase = "read" if name == "beforeReadFile" else "edit"
        con.execute(
            """
            INSERT INTO file_events(
              conversation_id, phase, file_path, path_hash, byte_size, edit_hunk_count, ts
            ) VALUES (?,?,?,?,?,?,?)
            """,
            (
                conv,
                phase,
                meta.get("file_path"),
                meta.get("path_hash"),
                meta.get("byte_size"),
                meta.get("edit_hunk_count"),
                ts,
            ),
        )
        return

    if name in ("beforeShellExecution", "afterShellExecution"):
        if _is_ignored_path(event.get("cwd")):
            return
        meta = redact.command_meta(event.get("command"))
        phase = "before" if name.startswith("before") else "after"
        con.execute(
            """
            INSERT INTO shell_events(
              conversation_id, phase, cwd, command_hash, command_len,
              duration_ms, sandbox, exit_ok, ts
            ) VALUES (?,?,?,?,?,?,?,?,?)
            """,
            (
                conv,
                phase,
                _null(event.get("cwd")),
                meta.get("command_hash"),
                meta.get("command_len"),
                event.get("duration_ms"),
                _null(event.get("sandbox")),
                event.get("exit_ok"),
                ts,
            ),
        )
        return

    if name in ("preToolUse", "postToolUse", "postToolUseFailure"):
        phase = {"preToolUse": "pre", "postToolUse": "post", "postToolUseFailure": "fail"}[name]
        con.execute(
            """
            INSERT INTO tool_events(
              conversation_id, generation_id, tool_use_id, phase, tool_name,
              duration_ms, ok, failure_type, ts
            ) VALUES (?,?,?,?,?,?,?,?,?)
            """,
            (
                conv,
                _null(event.get("generation_id")),
                _null(event.get("tool_use_id")),
                phase,
                _null(event.get("tool_name") or event.get("toolName")),
                event.get("duration_ms"),
                0 if name == "postToolUseFailure" else (1 if name == "postToolUse" else None),
                _null(event.get("failure_type")),
                ts,
            ),
        )
        return

    if name == "preCompact":
        con.execute(
            """
            INSERT INTO compact_events(
              conversation_id, trigger, context_usage_percent, context_tokens,
              context_window_size, message_count, messages_to_compact,
              is_first_compaction, ts
            ) VALUES (?,?,?,?,?,?,?,?,?)
            """,
            (
                conv,
                _null(event.get("trigger")),
                event.get("context_usage_percent"),
                event.get("context_tokens"),
                event.get("context_window_size"),
                event.get("message_count"),
                event.get("messages_to_compact"),
                1 if event.get("is_first_compaction") else (0 if "is_first_compaction" in event else None),
                ts,
            ),
        )
        return

    if name == "stop":
        con.execute(
            """
            INSERT INTO stop_events(conversation_id, status, loop_count, ts)
            VALUES (?,?,?,?)
            """,
            (conv, _null(event.get("status")), event.get("loop_count"), ts),
        )
        return


def ingest(text_or_json: str | bytes | dict, db_path: str | None = None) -> None:
    """Ingest hook payload. Respects OFF / COLLECTING. May raise; hook wraps fail-open."""
    if not _begin_collecting():
        return
    try:
        if isinstance(text_or_json, (bytes, bytearray)):
            text = text_or_json.decode("utf-8")
            data = json.loads(text)
        elif isinstance(text_or_json, dict):
            data = text_or_json
        else:
            data = json.loads(str(text_or_json))
        if not isinstance(data, dict):
            raise ValueError("hook payload must be object")

        path = cfg.resolve_db_path(db_path)
        con = dbmod.open_db(path)
        try:
            _write_event(con, data)
            con.commit()
        finally:
            con.close()
    finally:
        _end_collecting()


def collect(data: dict | str, db_path: str | None = None) -> None:
    ingest(data, db_path=db_path)
