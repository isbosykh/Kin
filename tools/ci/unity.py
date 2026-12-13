"""Unity EditMode/PlayMode batch run (tools/README.md). Never green without a fresh XML with total >= 1."""
import os
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

DEFAULT_EDITOR = 'C:/Program Files/Unity/Hub/Editor/7000.0.0a23/Editor/Unity.exe'
TIMEOUT = 1800


def verify(mode, rc, xml, log):
    """Check one run: exit code, XML present and parsable, total >= 1, passed >= 1, failed == 0."""
    if not xml.is_file():
        return [f'{mode}: no results XML {xml} (Unity exit {rc}); see {log}']
    try:
        run = ET.parse(xml).getroot()
        total, failed, passed = (int(run.get(k)) for k in ('total', 'failed', 'passed'))
    except (ET.ParseError, TypeError, ValueError):
        return [f'{mode}: unreadable results XML {xml} (needs total, passed and failed attributes)']
    print(f'  {mode}: total={total} passed={run.get("passed")} failed={failed} skipped={run.get("skipped")}')
    errs = []
    if rc:
        errs.append(f'{mode}: Unity exit code {rc}; see {log}')
    if total < 1:
        errs.append(f'{mode}: zero tests discovered')
    elif passed < 1:
        errs.append(f'{mode}: no passed tests (all ignored or skipped); see {xml}')
    if failed:
        errs.append(f'{mode}: {failed} failed test(s); see {xml}')
    return errs


def run(root):
    editor = Path(os.environ.get('UNITY_EDITOR') or DEFAULT_EDITOR)
    project = Path(os.environ.get('KIN_BATCH_PROJECT') or root)
    if not editor.is_file():
        return [f'Unity Editor not found: {editor} (set UNITY_EDITOR); --full cannot pass without it']
    out = project / 'Artifacts'
    out.mkdir(parents=True, exist_ok=True)
    errs = []
    for mode in ('EditMode', 'PlayMode'):
        xml, log = out / f'{mode}-results.xml', out / f'{mode.lower()}.log'
        xml.unlink(missing_ok=True)  # stale XML must never count
        # No -quit: Test Runner exits by itself. subprocess.run waits for the process.
        cmd = [str(editor), '-batchmode', '-nographics', '-projectPath', str(project),
               '-logFile', str(log), '-runTests', '-testPlatform', mode, '-testResults', str(xml)]
        try:
            rc = subprocess.run(cmd, timeout=TIMEOUT).returncode
        except (OSError, subprocess.TimeoutExpired) as e:
            errs.append(f'{mode}: Unity did not run: {e}')
            continue
        errs += verify(mode, rc, xml, log)
    return errs
