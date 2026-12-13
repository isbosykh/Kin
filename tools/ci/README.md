# CI и контроль качества (M0.0.2)

Один вход: `tools/ci/check.py`. Python 3.12, только стандартная библиотека, новых зависимостей нет.

## Локальный запуск

```powershell
py tools/ci/check.py            # то же, что --quick
py tools/ci/check.py --quick
py tools/ci/check.py --full     # quick + Unity EditMode/PlayMode
py tools/ci/check.py --base <rev>   # с чем сравнивать для отчёта Sensitive
python -B -m unittest discover -s tools/ci/tests -v   # тесты самих проверок
```

Exit 0 только если все проверки зелёные. Нулевое число проверок или упавшая проверка даёт exit 1. Исключение внутри проверки тоже красное.

### Что входит в quick

| Проверка | Что ломает сборку |
|---|---|
| python syntax | `.py` с синтаксической ошибкой |
| python unittests | падение, 0 тестов или все пропущены (skipped >= ran) в `tools/benchmark/tests` и `tools/ci/tests` |
| json configs | битый `*.json`, `*.asmdef`, `*.asmref`, `*.inputactions` (каталоги `fixtures` пропускаются) |
| asmdef | нет `name`, дубль имени, `references` не список строк |
| agents and hooks | `.cursor/agents/*.md` без front matter, `name` != имя файла; `hooks.json` невалиден или команда не найдена |
| asset integrity | в `Assets/`: файл или папка без `.meta`, orphan `.meta`, дубль GUID, `.meta` без GUID. Только чтение |
| case-conflicting paths | пути, различающиеся только регистром |
| accidental tracked files | в индексе `Library/Temp/Logs/Obj/UserSettings/Artifacts`, `__pycache__`, `*.sqlite*`, `*.db`, `*.csproj/*.sln/*.slnx` |
| doc links | битая относительная ссылка в `docs/**/*.md` и `AGENTS.md` |
| workflows | нет `ci.yml`; `continue-on-error`, `\|\| true`, `pull_request_target`; action не закреплён по SHA |
| tools/ci stdlib only | сторонний импорт в `tools/ci` |
| context.py | `tools/context.py bootstrap` падает или пуст |
| test_guard smoke | `test_guard.py` не принимает чистый снимок или принимает изменённый (временный git-репозиторий) |

Исключения: `*.gen.props` в `Assets/` Unity пишет без `.meta`, их проверка `.meta` пропускает. Скрытые (`.x`), `x~` и `*.tmp` Unity игнорирует, проверка тоже.

### --full

После quick запускает Unity по схеме из [tools/README.md](../README.md) (без `-quit`, ожидание процесса) для EditMode и PlayMode. Красный, если: нет Unity, exit != 0, нет свежего XML (старый удаляется перед запуском), `total` < 1, `passed` < 1 (все Ignore/skip), `failed` > 0. Тихо зелёным без Unity не бывает.

Переменные:

- `UNITY_EDITOR` — путь к Editor, по умолчанию `C:/Program Files/Unity/Hub/Editor/7000.0.0a23/Editor/Unity.exe`.
- `KIN_BATCH_PROJECT` — проект для прогона, по умолчанию корень репозитория.

Если проект открыт в Unity, пакетный запуск упадёт (блокировка `Library`, exit 1, XML нет). Закрой Editor или запусти на копии без `Library/Temp/Logs/Obj/UserSettings/Artifacts/.git` и укажи её в `KIN_BATCH_PROJECT`. Результаты и логи: `<проект>/Artifacts/`.

## Отчёт Sensitive changes

Сравнение рабочего дерева с merge-base. База берётся по порядку: `--base`, `GITHUB_BASE_SHA`, `origin/$GITHUB_BASE_REF`, `origin/main`, `1f8a88bafbaee8b7cf13434875e5348b1ca1d210`. Если ничего не найдено, раздел помечается `skipped`.

Категории: удалённые тесты; изменения в защищённых путях (`Assets/Tests`, `tools/benchmark/tests`, `tools/ci/tests`, `tools/test_guard.py`); пути Acceptance/Regression/Simulation/Perf/Invariant; добавленные `[Ignore]`, `[Explicit]`, `skip`; test asmdef; `tools/ci` и `.github/workflows`; строки с threshold/tolerance/epsilon и подобные.

Это предупреждение: exit code не меняется, в GitHub Actions выводится `::warning::`. Это обнаружение, а не защита от обхода: кто правит проверки, правит и отчёт. Эвристики по строкам дают и ложные срабатывания, и пропуски. Защита — CODEOWNERS и правила ветки (ниже).

## GitHub Actions

Файл `.github/workflows/ci.yml`: триггеры `pull_request` и `push` в `main`, `workflow_dispatch`; `ubuntu-latest`, Python 3.12; `permissions: contents: read`; `concurrency` по workflow+ref с `cancel-in-progress`; `timeout-minutes: 15`. Запускается только `--quick`, без Unity, секретов и платных сервисов. `pull_request_target` не используется.

Закреплённые actions:

| Action | Commit SHA | Версия |
|---|---|---|
| `actions/checkout` | `11d5960a326750d5838078e36cf38b85af677262` | v4.4.0 |
| `actions/setup-python` | `a26af69be951a213d495a4c3e4e4022e16d87065` | v5.6.0 |

Обновлять SHA осознанно, вместе с комментарием версии. Проверка `workflows` отклонит action без 40-символьного SHA.

Настройка: включить Actions в репозитории, после первого зелёного прогона выбрать проверку `quick` обязательной.

## Рекомендованная защита main

1. Запретить прямой push в `main`, слияние только через PR.
2. Обязательная проверка `CI / quick`, ветка должна быть актуальной.
3. CODEOWNERS на `tools/ci/`, `.github/`, `Assets/Tests/`, `tools/benchmark/tests/`, `tools/test_guard.py` ([пример](../github/CODEOWNERS.example)), одобрение владельцев, сброс устаревших одобрений.
4. Не давать агентам права администратора и обхода правил.

## Ограничения

- GitHub-проверка не запускает Unity: C# не компилируется и Unity-тесты не идут. Их закрывает только `--full` локально.
- Проверка прогонов на Linux ограничена: локально проверялось на Windows.
- Тесты и проверки лежат в том же репозитории, что и проверяемый код. PR может изменить и то и другое. Sensitive это только показывает.
- `.meta` проверяются на согласованность, а не на соответствие реальному импорту Unity.
- Ссылки в документах проверяются на существование файла, якоря не проверяются.

## Позже: Unity runner

Для `--full` в CI нужен self-hosted раннер с Unity и лицензией (или образ GameCI), запуск на доверенных ветках, без секретов для кода из форков, с отдельной задачей и загрузкой XML. Не активировано.
