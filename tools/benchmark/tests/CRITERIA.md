# M0.0.1 Agent Benchmark — критерии A1…A12 (prep)

Стенд ещё не готов. После появления тестов: `freeze test_guard` на `tools/benchmark/tests`.

| ID | Вход | Действие | Ожидание |
|---|---|---|---|
| A1 | JSON `sessionStart` (fixture `hook_session_start.json`) | ingest/collect в temp DB | 1 строка `sessions` с `session_id=sess-a1-001` |
| A2 | Sparse JSON без model/conversation | ingest | строка есть; `conversation_id`/`model`/`model_id` = NULL |
| A3 | Два `subagentStart` параллельно | ThreadPool ingest | 2 строки `subagents` (`sub-a`,`sub-b`), без ошибки |
| A4 | Некорректный JSON | `hooks/collect.py` stdin | `returncode == 0` (fail-open) |
| A5 | `usage_sample.csv` дважды | `import_usage_csv` | `COUNT(*)=2` в `usage_csv` (без дублей) |
| A6 | DB path = каталог / неWritable | hook + `cli doctor` | hook exit 0; doctor пишет fail/error/db |
| A7 | CLI args из контракта | `cli.py sessions\|agents\|models\|context\|report --last\|doctor` | каждый exit 0 |
| A8 | read/edit/shell с secrets | ingest трёх fixtures | байты секретов отсутствуют в DB-файле |
| A9 | только hook sessionStart | ingest | `usage_csv` пуст; token/cost в sessions не из hook |
| A10 | `KIN_BENCHMARK_OFF=1` | ingest | 0 строк sessions / пустая DB |
| A11 | `KIN_BENCHMARK_COLLECTING=1` | ingest | 0 строк sessions (анти-рекурсия) |
| A12 | dict с `content` | `redact` API | content отсутствует; path/size или hash есть |

Blocked (skip) ≠ Red: skip при отсутствии модуля/пути продукта.
