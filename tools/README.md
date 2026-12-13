# Batchmode tests (Unity 7000.0.0a23)

Автоматический запуск вместе с остальными проверками: `py tools/ci/check.py --full`, см. [tools/ci/README.md](ci/README.md).

Проверено 2026-12-13 на Windows. Основной Editor держал `Library` — прогон шёл из копии проекта `C:/Users/isbosykh/Kin-batch-bootstrap` (robocopy без `Library`/`Temp`/`Logs`/`Obj`/`UserSettings`/`Artifacts`/`.git`).

## Editor

```text
C:/Program Files/Unity/Hub/Editor/7000.0.0a23/Editor/Unity.exe
```

## Важно

- Не передавать `-quit` вместе с `-runTests`: Test Runner сам завершает Editor. С `-quit` Unity может выйти до тестов (exit 0, без XML).
- На Windows `Unity.exe` через `&` часто возвращает управление сразу. Ждать процесс: `Start-Process -Wait`.
- Каталог `Artifacts/` в `.gitignore`. Создать перед запуском: `mkdir Artifacts`.

## EditMode

```powershell
$UNITY = "C:/Program Files/Unity/Hub/Editor/7000.0.0a23/Editor/Unity.exe"
$PROJECT = "C:/Users/isbosykh/Kin-batch-bootstrap"   # или путь к копии/worktree
New-Item -ItemType Directory -Force -Path "$PROJECT/Artifacts" | Out-Null
$p = Start-Process -FilePath $UNITY -ArgumentList @(
  "-batchmode","-nographics",
  "-projectPath",$PROJECT,
  "-logFile","$PROJECT/Artifacts/editmode.log",
  "-runTests","-testPlatform","EditMode",
  "-testResults","$PROJECT/Artifacts/EditMode-results.xml"
) -Wait -PassThru
$p.ExitCode
```

Фактический результат: **exit 0**, XML `Artifacts/EditMode-results.xml`, лог `Artifacts/editmode.log`.  
`total=1 passed=1 failed=0 skipped=0` — `Game.Core.EditMode.Tests.CommandIdTests.Null_value_creates_empty_command_id`.

## PlayMode

```powershell
$UNITY = "C:/Program Files/Unity/Hub/Editor/7000.0.0a23/Editor/Unity.exe"
$PROJECT = "C:/Users/isbosykh/Kin-batch-bootstrap"
New-Item -ItemType Directory -Force -Path "$PROJECT/Artifacts" | Out-Null
$p = Start-Process -FilePath $UNITY -ArgumentList @(
  "-batchmode","-nographics",
  "-projectPath",$PROJECT,
  "-logFile","$PROJECT/Artifacts/playmode.log",
  "-runTests","-testPlatform","PlayMode",
  "-testResults","$PROJECT/Artifacts/PlayMode-results.xml"
) -Wait -PassThru
$p.ExitCode
```

Фактический результат: **exit 0** (лог: `Exiting with code 0 (Ok)`), XML `Artifacts/PlayMode-results.xml`, лог `Artifacts/playmode.log`.  
`total=1 passed=1 failed=0 skipped=0` — `Game.PlayMode.Tests.SmokeTests.PlayMode_smoke_is_playing`.

## Ожидаемые exit

| Ситуация | Exit |
|---|---|
| Все тесты зелёные | `0` |
| Есть failed | ненулевой (Test Runner `ReturnCodes`) |
| Ошибка CLI / ранний `-quit` без прогона | может быть `0` без XML — смотреть лог |

## Приёмка прогона

- Exit `0` недостаточен: нужен свежий XML и атрибуты `total` / `passed` / `failed` (пример: `failed=0`, `total≥1`).
- Риск: `*.cs` как text без `eol=lf` → `test_guard` ловит CRLF между машинами; эталон и check — на одной политике окончаний строк.

## Python (для QA freeze, не запускался здесь)

```text
C:\Users\isbosykh\AppData\Local\Programs\Python\Python312\python.exe
```

Версия: Python 3.12.10.
