"""Temporary-repository helpers, with every git process cut off from the user's global and system config.

A global config can register commit hooks, signing or rename settings, which slow every test commit and change
what git reports. Importing this module drops that config for the git processes the tests start and for the ones
the scripts under test start.
"""
import atexit
import functools
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

os.environ['GIT_CONFIG_GLOBAL'] = os.devnull
os.environ['GIT_CONFIG_NOSYSTEM'] = '1'


def write(root, files):
    for name, text in files.items():
        path = Path(root) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def git(root, *args):
    subprocess.run(['git', '-c', 'user.name=Example', '-c', 'user.email=dev@example.com', *args],
                   cwd=root, check=True, capture_output=True)


@functools.cache
def template():
    path = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, path)
    git(path, 'init', '--quiet')
    return Path(path, '.git')


def init(root):
    """An empty repository at root, copied from one `git init` per process instead of a git process per test."""
    shutil.copytree(template(), Path(root, '.git'))
