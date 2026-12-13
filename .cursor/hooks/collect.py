#!/usr/bin/env python3
"""Thin Cursor hook entry: stdin JSON → benchmark collector. Always fail-open exit 0."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        raw = sys.stdin.read()
        from tools.benchmark.collector import ingest

        db = os.environ.get("KIN_BENCHMARK_DB")
        ingest(raw, db_path=db)
    except Exception:
        # fail-open: never block the agent
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
