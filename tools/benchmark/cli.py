#!/usr/bin/env python3
"""CLI: sessions | agents | models | context | report --last | doctor | import-csv | export."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.benchmark import analyze_context, config as cfg, db as dbmod, doctor
from tools.benchmark import import_usage_csv as usage_mod


def _open(db_path: str | None):
    path = cfg.resolve_db_path(db_path)
    return dbmod.open_db(path)


def cmd_sessions(args: argparse.Namespace) -> int:
    con = _open(args.db)
    try:
        rows = con.execute(
            "SELECT session_id, conversation_id, model, model_id, started_at, ended_at "
            "FROM sessions ORDER BY started_at DESC"
        ).fetchall()
        for r in rows:
            print("\t".join("" if x is None else str(x) for x in r))
        if not rows:
            print("(no sessions)")
    finally:
        con.close()
    return 0


def cmd_agents(args: argparse.Namespace) -> int:
    con = _open(args.db)
    try:
        rows = con.execute(
            "SELECT subagent_id, conversation_id, subagent_type, status, started_at, stopped_at "
            "FROM subagents ORDER BY started_at DESC"
        ).fetchall()
        for r in rows:
            print("\t".join("" if x is None else str(x) for x in r))
        if not rows:
            print("(no agents)")
    finally:
        con.close()
    return 0


def cmd_models(args: argparse.Namespace) -> int:
    con = _open(args.db)
    try:
        rows = con.execute(
            "SELECT model, model_id, COUNT(*) FROM sessions "
            "GROUP BY model, model_id ORDER BY COUNT(*) DESC"
        ).fetchall()
        for r in rows:
            print("\t".join("" if x is None else str(x) for x in r))
        usage = con.execute(
            "SELECT model, SUM(total_tokens), SUM(cost) FROM usage_csv GROUP BY model"
        ).fetchall()
        for r in usage:
            print("usage\t" + "\t".join("" if x is None else str(x) for x in r))
        if not rows and not usage:
            print("(no models)")
    finally:
        con.close()
    return 0


def cmd_context(args: argparse.Namespace) -> int:
    con = _open(args.db)
    try:
        report = analyze_context.analyze(con)
        print(json.dumps(report, indent=2, default=str))
    finally:
        con.close()
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    con = _open(args.db)
    try:
        last = con.execute(
            "SELECT session_id, conversation_id, model, model_id, git_branch, git_commit, "
            "started_at, ended_at, total_tokens, input_tokens, output_tokens, cost "
            "FROM sessions ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        cols = [
            "session_id",
            "conversation_id",
            "model",
            "model_id",
            "git_branch",
            "git_commit",
            "started_at",
            "ended_at",
            "total_tokens",
            "input_tokens",
            "output_tokens",
            "cost",
        ]
        if last is None:
            print("last session: (none)")
            for c in cols:
                if c.endswith("tokens") or c == "cost":
                    print(f"  {c}: NULL")
        else:
            print("last session:")
            for c, v in zip(cols, last):
                print(f"  {c}: {v if v is not None else 'NULL'}")
        n_usage = con.execute("SELECT COUNT(*) FROM usage_csv").fetchone()[0]
        print(f"usage_csv_rows: {n_usage}")
    finally:
        con.close()
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    code, lines = doctor.run_doctor(args.db)
    for line in lines:
        print(line)
    return code


def cmd_import_csv(args: argparse.Namespace) -> int:
    n = usage_mod.import_csv(args.path, db_path=args.db)
    print(f"imported_or_kept rows delta={n}")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    con = _open(args.db)
    try:
        out = {
            "sessions": [
                dict(
                    zip(
                        ["session_id", "conversation_id", "model", "model_id", "started_at"],
                        r,
                    )
                )
                for r in con.execute(
                    "SELECT session_id, conversation_id, model, model_id, started_at FROM sessions"
                )
            ],
            "subagents": [
                dict(zip(["subagent_id", "conversation_id", "subagent_type"], r))
                for r in con.execute(
                    "SELECT subagent_id, conversation_id, subagent_type FROM subagents"
                )
            ],
        }
        text = json.dumps(out, indent=2, default=str)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
            print(f"wrote {args.out}")
        else:
            print(text)
    finally:
        con.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="benchmark")
    parser.add_argument("--db", default=None, help="SQLite path (or KIN_BENCHMARK_DB)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("sessions")
    sub.add_parser("agents")
    sub.add_parser("models")
    sub.add_parser("context")
    p_report = sub.add_parser("report")
    p_report.add_argument("--last", action="store_true", help="Show last session")
    sub.add_parser("doctor")
    p_imp = sub.add_parser("import-csv")
    p_imp.add_argument("path")
    p_exp = sub.add_parser("export")
    p_exp.add_argument("--out", default=None)

    args = parser.parse_args(argv)
    dispatch = {
        "sessions": cmd_sessions,
        "agents": cmd_agents,
        "models": cmd_models,
        "context": cmd_context,
        "report": cmd_report,
        "doctor": cmd_doctor,
        "import-csv": cmd_import_csv,
        "export": cmd_export,
    }
    return dispatch[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
