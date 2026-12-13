"""Doctor checks: python path, hooks, db writable, enabled."""
from __future__ import annotations

import os
from pathlib import Path

from tools.benchmark import config as cfg

ROOT = Path(__file__).resolve().parents[2]


def run_doctor(db_path: str | None = None) -> tuple[int, list[str]]:
    """Return (exit_code, lines). Exit always 0 for hooks friendliness; lines carry fail/ok."""
    lines: list[str] = []
    conf = cfg.load_config()
    py = Path(conf.get("python_path") or "")
    if py.is_file():
        lines.append(f"OK python_path={py}")
    else:
        lines.append(f"FAIL python_path missing or not a file: {py}")

    hooks_json = ROOT / ".cursor" / "hooks.json"
    collect = ROOT / ".cursor" / "hooks" / "collect.py"
    collect_cmd = ROOT / ".cursor" / "hooks" / "collect.cmd"
    if hooks_json.is_file():
        lines.append(f"OK hooks.json={hooks_json}")
    else:
        lines.append(f"FAIL hooks.json missing: {hooks_json}")
    if collect.is_file():
        lines.append(f"OK collect.py={collect}")
    else:
        lines.append(f"FAIL collect.py missing: {collect}")
    if collect_cmd.is_file():
        lines.append(f"OK collect.cmd={collect_cmd}")
    else:
        lines.append(f"FAIL collect.cmd missing: {collect_cmd}")

    if not conf.get("enabled", True):
        lines.append("WARN enabled=false in config")
    if os.environ.get("KIN_BENCHMARK_OFF", "").strip() == "1":
        lines.append("WARN KIN_BENCHMARK_OFF=1")

    path = cfg.resolve_db_path(db_path)
    parent = path.parent
    if not parent.exists():
        lines.append(f"FAIL db parent missing (unwritable): {parent}")
        lines.append(f"ERROR sqlite path not usable: {path}")
    elif not os.access(parent, os.W_OK):
        lines.append(f"FAIL db parent unwritable: {parent}")
        lines.append(f"ERROR sqlite cannot create: {path}")
    else:
        try:
            if path.exists() and path.is_dir():
                lines.append(f"FAIL db path is a directory, not a sqlite file: {path}")
            else:
                # touch check without leaving junk if missing
                from tools.benchmark import db as dbmod

                dbmod.init_db(path)
                lines.append(f"OK db writable={path}")
        except OSError as exc:
            lines.append(f"FAIL db error: {exc}")
            lines.append(f"ERROR sqlite open failed for {path}")

    return 0, lines
