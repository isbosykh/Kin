@echo off
setlocal EnableExtensions
rem Fail-open Windows hook wrapper: missing python → exit 0.
set "HOOK_DIR=%~dp0"
pushd "%HOOK_DIR%..\.." >nul 2>&1
if errorlevel 1 exit /b 0

set "PY=%KIN_BENCHMARK_PYTHON%"
if not defined PY set "PY=%KIN_BENCHMARK_PYTHON_PATH%"

rem Redirect powershell stdin from NUL so Cursor hook JSON on stdin reaches collect.py.
if not defined PY (
  for /f "usebackq delims=" %%I in (`powershell -NoProfile -Command "try { (Get-Content -LiteralPath 'tools\benchmark\config.json' -Raw | ConvertFrom-Json).python_path } catch { '' }" ^<nul`) do set "PY=%%I"
)

if not defined PY exit /b 0
if not exist "%PY%" exit /b 0

"%PY%" "%HOOK_DIR%collect.py"
exit /b 0
