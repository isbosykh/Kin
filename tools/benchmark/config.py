"""Benchmark config: enabled, python_path, db_path."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = Path(__file__).resolve().parent
CONFIG_PATH = PKG / "config.json"
DEFAULT_DB = PKG / "data" / "benchmark.sqlite3"


def load_config() -> dict:
    data = {
        "enabled": True,
        "python_path": r"C:\Users\isbosykh\AppData\Local\Programs\Python\Python312\python.exe",
        "db_path": str(DEFAULT_DB),
    }
    if CONFIG_PATH.is_file():
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data.update(raw)
        except (OSError, json.JSONDecodeError):
            pass
    return data


def resolve_db_path(explicit: str | None = None) -> Path:
    env = os.environ.get("KIN_BENCHMARK_DB")
    if explicit:
        return Path(explicit)
    if env:
        return Path(env)
    cfg = load_config()
    p = Path(cfg.get("db_path") or DEFAULT_DB)
    if not p.is_absolute():
        p = ROOT / p
    return p


def is_enabled() -> bool:
    if os.environ.get("KIN_BENCHMARK_OFF", "").strip() == "1":
        return False
    return bool(load_config().get("enabled", True))
