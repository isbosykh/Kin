# Agent Benchmark (M0.0.1)

Local Cursor Hooks → SQLite collector. **Implemented:** Python 3.12, stdlib only, fail-open, no network I/O from this package.

This file is the primary operator source for M0.0.1.

## Requirements / install

- Python **3.12**. Interpreter = `sys.executable` of whoever runs the CLI/tests.
  Optional `python_path` in `config.json` is used only if that file exists; it is a local override, not part of the shared contract (no machine path is committed).
- No third-party packages (stdlib: `sqlite3`, `json`, `csv`, `argparse`, …)
- Cursor Hooks enabled for this workspace (`.cursor/hooks.json`)

Runtime dirs (gitignored): `tools/benchmark/data/`, `tools/benchmark/reports/`.

## Hooks activation

Chain (as wired in repo):

1. `.cursor/hooks.json` — registers `sessionStart` / `sessionEnd` / `subagentStart` / `subagentStop` / tool / shell / file / `preCompact` / `stop` → `.cursor/hooks/collect.cmd`
2. `collect.cmd` — picks python in order: `KIN_BENCHMARK_PYTHON`, `KIN_BENCHMARK_PYTHON_PATH`, optional `python_path` from `config.json` (if file exists), fallback `py -3`, then `%LOCALAPPDATA%\Programs\Python\Python*` (directory name descending, not a numeric version sort: `Python39` sorts before `Python313`; WindowsApps stub ignored); python not found → **exit 0**
3. `.cursor/hooks/collect.py` — stdin JSON → `tools.benchmark.collector.ingest`; any exception → **exit 0** (fail-open)

Subagent **task text is not stored** — only `task_len` / `task_hash`. File/shell payloads are redacted (`redact.py`: path/size/hash; no content, edits text, or full command).

## Disable

| Switch | Effect |
|--------|--------|
| `config.json` `"enabled": false` | Collector skips writes (`config.is_enabled`) |
| `KIN_BENCHMARK_OFF=1` | Same kill switch |
| `KIN_BENCHMARK_COLLECTING=1` | Anti-recursion skip (set by collector while writing) |

`KIN_BENCHMARK_DB` overrides SQLite path (also `cli --db`).

## CLI

Run from repo root with Python 3.12 (`python` / `python3` / `py -3`):

```text
python tools/benchmark/cli.py doctor
python tools/benchmark/cli.py sessions
python tools/benchmark/cli.py agents
python tools/benchmark/cli.py models
python tools/benchmark/cli.py context
python tools/benchmark/cli.py report --last
python tools/benchmark/cli.py export [--out path.json]
python tools/benchmark/cli.py import-csv path/to/usage.csv
```

| Command | Behavior (implemented) |
|---------|-------------------------|
| `sessions` | TSV: session_id, conversation_id, model, model_id, started_at, ended_at |
| `agents` | TSV: subagent_id, conversation_id, subagent_type, status, started_at, stopped_at |
| `models` | Session model counts + separate `usage` lines from `usage_csv` sums |
| `context` | JSON metrics + recommendations only (`analyze_context`); does not block agents |
| `report --last` | Last session fields; token/cost columns print as stored (usually NULL) + `usage_csv_rows` |
| `doctor` | Checks python (`sys.executable` or existing `python_path`), hooks files, enabled/OFF, DB writable; prints OK/FAIL/WARN; exit 0 |
| `export` | JSON dump of sessions + subagents (subset of columns) |
| `import-csv` | Idempotent Dashboard Usage CSV → `usage_csv` (`INSERT OR IGNORE` by row hash) |

## Data layout (tables)

SQLite WAL (`schema.sql` / `db.py`):

| Table | Role |
|-------|------|
| `meta` | Key/value |
| `sessions` | Session metadata; token/cost columns exist but hooks write **NULL** |
| `subagents` | Subagent lifecycle; task → len/hash only |
| `tool_events` | pre/post/fail tool use |
| `shell_events` | Shell before/after (command hash/len, not full text) |
| `file_events` | Read/edit path/size/hash (no content) |
| `compact_events` | `preCompact` context stats |
| `stop_events` | Stop status |
| `usage_csv` | Imported Usage CSV rows (tokens/cost live here) |
| `hook_errors` | Schema present for errors |

Default DB: `tools/benchmark/data/benchmark.sqlite3`.

## Metrics sources vs NULL

| Metric | Source in M0.0.1 |
|--------|------------------|
| Session/model/git/workspace, tool/shell/file/compact/stop | Hooks → SQLite |
| `sessions.total_tokens` / `input_tokens` / `output_tokens` / `cost` | Always **NULL** from hooks (explicit INSERT NULLs) |
| Tokens / cost | **Only** via `import-csv` into `usage_csv` |

There is **no** implemented join that copies CSV token/cost onto `sessions` rows. `models` / `report` show CSV aggregates or row counts separately. Treating CSV rows as per-session costs would be a weak/manual match at best — not automated here.

## Limits (implemented)

- No network calls from this package
- No storage of prompts, file content, edit text, or full shell commands
- Subagent task text not stored — only `task_len` / `task_hash`
- Fail-open: hooks always exit 0; bad JSON / DB issues must not block the agent
- Weak CSV linkage: usage lives in `usage_csv` only; no reliable session-level join
- CLI `context` **detects** (recommendations only, no agent blocking): repeated file reads; `docs/` paths across multiple conversations; large files (`byte_size`); Unity gen dirs (`Library`/`Temp`/`Logs`/`Obj`/`Build`); heavy shell by `command_len`; repeated fail tool loops; frequent `compact_events`

## Out of scope for M0.0.1

Not in this stage (do not expect them in this package):

- Live Dashboard / UI charts
- Automatic session↔CSV cost attribution
- Network upload/sync of telemetry
- Storing prompt or response content
- Auto-optimization of context (CLI `context` is recommendations only)

## Layout (code)

- `config.json` / `config.py` — enabled, db_path, optional local python_path (`resolve_python()`)
- `schema.sql` / `db.py` — WAL SQLite
- `collector.py` — hook JSON → rows
- `redact.py` — path/size/hash only
- `import_usage_csv.py` — Usage CSV import
- `analyze_context.py` — recommendations only
- `cli.py` / `doctor.py` — operator surface
- `.cursor/hooks/collect.cmd` + `collect.py` — hook entry
