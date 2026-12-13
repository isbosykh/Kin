@echo off
setlocal EnableExtensions EnableDelayedExpansion
rem Fail-open Windows hook wrapper: missing python -> exit 0.
rem Order: KIN_BENCHMARK_PYTHON, KIN_BENCHMARK_PYTHON_PATH, optional python_path in config.json (if file exists), py -3.
set "HOOK_DIR=%~dp0"
pushd "%HOOK_DIR%..\.." >nul 2>&1
if errorlevel 1 exit /b 0

set "PY=%KIN_BENCHMARK_PYTHON%"
if not defined PY set "PY=%KIN_BENCHMARK_PYTHON_PATH%"

rem Redirect child stdin from NUL so Cursor hook JSON on stdin reaches collect.py.
if not defined PY (
  for /f "usebackq delims=" %%I in (`powershell -NoProfile -Command "try { (Get-Content -LiteralPath 'tools\benchmark\config.json' -Raw | ConvertFrom-Json).python_path } catch { '' }" ^<nul`) do set "PY=%%I"
)
rem %PY% must be expanded outside the parenthesized block; inside it is empty.
if defined PY if not exist "%PY%" set "PY="

if not defined PY (
  for /f "usebackq delims=" %%I in (`py -3 -c "import sys; print(sys.executable)" 2^>nul ^<nul`) do set "PY=%%I"
)

rem Drop the WindowsApps stub (not a real interpreter).
if defined PY if /i not "!PY:WindowsApps=!"=="!PY!" set "PY="

rem Last resort: newest per-user install, name descending (Python313 before Python312).
if not defined PY (
  for /f "usebackq delims=" %%D in (`dir /b /ad /o-n "%LOCALAPPDATA%\Programs\Python\Python*" 2^>nul ^<nul`) do (
    if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\%%D\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\%%D\python.exe"
  )
)

if not defined PY exit /b 0
if not exist "%PY%" exit /b 0

"%PY%" "%HOOK_DIR%collect.py"
exit /b 0
