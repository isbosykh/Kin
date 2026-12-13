PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
  session_id TEXT PRIMARY KEY,
  conversation_id TEXT,
  model TEXT,
  model_id TEXT,
  cursor_version TEXT,
  composer_mode TEXT,
  is_background_agent INTEGER,
  workspace_root TEXT,
  git_branch TEXT,
  git_commit TEXT,
  started_at TEXT,
  ended_at TEXT,
  total_tokens INTEGER,
  input_tokens INTEGER,
  output_tokens INTEGER,
  cost REAL
);

CREATE TABLE IF NOT EXISTS subagents (
  subagent_id TEXT PRIMARY KEY,
  conversation_id TEXT,
  subagent_type TEXT,
  task_len INTEGER,
  task_hash TEXT,
  subagent_model TEXT,
  is_parallel_worker INTEGER,
  status TEXT,
  duration_ms INTEGER,
  message_count INTEGER,
  tool_call_count INTEGER,
  loop_count INTEGER,
  modified_file_count INTEGER,
  started_at TEXT,
  stopped_at TEXT
);

CREATE TABLE IF NOT EXISTS tool_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id TEXT,
  generation_id TEXT,
  tool_use_id TEXT,
  phase TEXT,
  tool_name TEXT,
  duration_ms INTEGER,
  ok INTEGER,
  failure_type TEXT,
  ts TEXT
);

CREATE TABLE IF NOT EXISTS shell_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id TEXT,
  phase TEXT,
  cwd TEXT,
  command_hash TEXT,
  command_len INTEGER,
  duration_ms INTEGER,
  sandbox TEXT,
  exit_ok INTEGER,
  ts TEXT
);

CREATE TABLE IF NOT EXISTS file_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id TEXT,
  phase TEXT,
  file_path TEXT,
  path_hash TEXT,
  byte_size INTEGER,
  edit_hunk_count INTEGER,
  ts TEXT
);

CREATE TABLE IF NOT EXISTS compact_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id TEXT,
  trigger TEXT,
  context_usage_percent REAL,
  context_tokens INTEGER,
  context_window_size INTEGER,
  message_count INTEGER,
  messages_to_compact INTEGER,
  is_first_compaction INTEGER,
  ts TEXT
);

CREATE TABLE IF NOT EXISTS stop_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id TEXT,
  status TEXT,
  loop_count INTEGER,
  ts TEXT
);

CREATE TABLE IF NOT EXISTS usage_csv (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT,
  kind TEXT,
  model TEXT,
  max_mode TEXT,
  input_with_cache_write INTEGER,
  input_without_cache_write INTEGER,
  cache_read INTEGER,
  output_tokens INTEGER,
  total_tokens INTEGER,
  cost REAL,
  cloud_agent_id TEXT,
  automation_id TEXT,
  import_batch_id TEXT,
  raw_row_hash TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS hook_errors (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  hook_event_name TEXT,
  error_class TEXT,
  message_short TEXT,
  ts TEXT
);

CREATE INDEX IF NOT EXISTS idx_sessions_conv ON sessions(conversation_id);
CREATE INDEX IF NOT EXISTS idx_subagents_conv ON subagents(conversation_id);
CREATE INDEX IF NOT EXISTS idx_tool_conv_ts ON tool_events(conversation_id, ts);
CREATE INDEX IF NOT EXISTS idx_file_conv_ts ON file_events(conversation_id, ts);
CREATE INDEX IF NOT EXISTS idx_usage_date_model ON usage_csv(date, model);
