"""Git queries the task scripts use to keep .llm/ out of commits."""

import os
import subprocess


def find_git_root(start_path):
    try:
        result = subprocess.run(
            ["git", "-C", start_path, "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError:
        return None


def git_prints_output(filename, *command):
    """Run a git command on filename from its repository root, and return whether it printed anything."""
    git_root = find_git_root(os.path.dirname(filename) or ".")

    if not git_root:
        return False

    relative_filename = os.path.relpath(
        os.path.realpath(filename), os.path.realpath(git_root)
    )

    try:
        result = subprocess.run(
            ["git", "-C", git_root, *command, relative_filename],
            capture_output=True,
            text=True,
            check=True,
        )
        return bool(result.stdout.strip())
    except subprocess.CalledProcessError:
        return False


def is_file_in_git_status(filename):
    return git_prints_output(filename, "status", "--short")


def is_file_tracked(filename):
    return git_prints_output(filename, "ls-files")
