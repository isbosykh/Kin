"""Import Cursor Dashboard Usage CSV into usage_csv (idempotent by row hash)."""
from __future__ import annotations

import csv
import hashlib
import uuid
from pathlib import Path

from tools.benchmark import db as dbmod


def _row_hash(parts: list[str]) -> str:
    blob = "|".join(parts).encode("utf-8", errors="replace")
    return hashlib.sha256(blob).hexdigest()


def _int(val: str | None) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(float(val))
    except ValueError:
        return None


def _float(val: str | None) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except ValueError:
        return None


def import_csv(path: str, db_path: str | None = None) -> int:
    from tools.benchmark import config as cfg

    csv_path = Path(path)
    con = dbmod.open_db(db_path or cfg.resolve_db_path())
    batch = uuid.uuid4().hex[:12]
    inserted = 0
    try:
        with csv_path.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                date = (row.get("Date") or "").strip()
                kind = (row.get("Kind") or "").strip()
                model = (row.get("Model") or "").strip()
                max_mode = (row.get("Max Mode") or "").strip()
                iwc = row.get("Input (w/ Cache Write)")
                iwo = row.get("Input (w/o Cache Write)")
                cache = row.get("Cache Read")
                out_tok = row.get("Output Tokens")
                total = row.get("Total Tokens")
                cost = row.get("Cost")
                cloud = (row.get("Cloud Agent ID") or row.get("cloud_agent_id") or "").strip() or None
                auto = (row.get("Automation ID") or row.get("automation_id") or "").strip() or None
                parts = [
                    date,
                    kind,
                    model,
                    max_mode,
                    str(iwc or ""),
                    str(iwo or ""),
                    str(cache or ""),
                    str(out_tok or ""),
                    str(total or ""),
                    str(cost or ""),
                    cloud or "",
                    auto or "",
                ]
                h = _row_hash(parts)
                cur = con.execute(
                    """
                    INSERT OR IGNORE INTO usage_csv(
                      date, kind, model, max_mode,
                      input_with_cache_write, input_without_cache_write, cache_read,
                      output_tokens, total_tokens, cost,
                      cloud_agent_id, automation_id, import_batch_id, raw_row_hash
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        date or None,
                        kind or None,
                        model or None,
                        max_mode or None,
                        _int(iwc),
                        _int(iwo),
                        _int(cache),
                        _int(out_tok),
                        _int(total),
                        _float(cost),
                        cloud,
                        auto,
                        batch,
                        h,
                    ),
                )
                inserted += cur.rowcount
        con.commit()
    finally:
        con.close()
    return inserted


def import_usage_csv(path: str, db_path: str | None = None) -> int:
    return import_csv(path, db_path=db_path)
