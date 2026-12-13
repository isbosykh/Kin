"""Temp-tree helpers: negative fixtures are built in temp dirs, never in the real repo."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

GIT = ['git', '-c', 'user.email=t@t', '-c', 'user.name=t', '-c', 'commit.gpgsign=false']


def git(root, *args):
    subprocess.run([*GIT, *args], cwd=root, check=True, capture_output=True)


class TreeCase(unittest.TestCase):
    """Each test gets self.root, an empty temp directory."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def write(self, rel, text=''):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8')
        return p

    def asset(self, rel, guid):
        """Asset file plus its .meta."""
        self.write(f'Assets/{rel}', 'x')
        self.write(f'Assets/{rel}.meta', f'fileFormatVersion: 2\nguid: {guid}\n')

    def repo(self, files):
        """git repo with one commit holding files {rel: text}."""
        git(self.root, 'init', '-q')
        for rel, text in files.items():
            self.write(rel, text)
        git(self.root, 'add', '-A')
        git(self.root, 'commit', '-q', '-m', 'base')
