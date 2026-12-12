#!/usr/bin/env python3
"""Rank files for new tests by churn x (1 - coverage), skipping generated, vendored, test and trivial files.

Input is a normalized report from coverage_baseline.py. Churn is the number of commits that touched a
file since a git date such as `1.year`. Output is JSON: ranked targets with their uncovered lines, and
skipped files with the reason.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

VENDORED = re.compile(r'(^|/)(vendor|vendored|third_party|node_modules)/')
GENERATED = re.compile(r'(^|/)(generated|gen|dist|build|target)/|_pb2\.py$|\.pb\.go$|_generated\.|\.min\.js$|\.g\.dart$')
TEST = re.compile(r'(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]*$|_test\.\w+$|\.(test|spec)\.\w+$|Tests?\.\w+$')


def relative(root, path):
    """path relative to root in POSIX form when it lies under root, otherwise path unchanged; '' stays ''."""
    if not path:
        return ''
    path = Path(path)
    if path.is_absolute():
        try:
            return path.resolve().relative_to(Path(root).resolve()).as_posix()
        except ValueError:
            pass
    return path.as_posix()


def git(root, *args):
    return subprocess.run(['git', *args], cwd=root, check=True, capture_output=True, text=True).stdout


def mentions(root, names, needle):
    """Whether any of the named files under root contains needle."""
    for name in names:
        path = Path(root) / name
        if path.is_file() and needle in path.read_text(errors='replace'):
            return True
    return False


def within(path, scopes):
    """Whether path is one of scopes or lies under one of them; with no scopes, every path is."""
    return not scopes or path in scopes or path.startswith(tuple(scope.rstrip('/') + '/' for scope in scopes))


def excluded(path):
    """Why path is not first-party source: vendored, generated or test file, else None."""
    return next((reason for reason, pattern in (('vendored', VENDORED), ('generated', GENERATED), ('test file', TEST))
                 if pattern.search(path)), None)


def skip_reason(path, entry, churn, min_lines):
    if reason := excluded(path):
        return reason
    if entry['lines'] < min_lines:
        return 'trivial'
    if entry['covered'] >= entry['lines']:
        return 'fully covered'
    if not churn:
        return 'no recent churn'
    return None


def rank(coverage, churn, min_lines, limit):
    targets, skipped = [], []
    for path, entry in sorted(coverage.items()):
        commits = churn.get(path, 0)
        if reason := skip_reason(path, entry, commits, min_lines):
            skipped.append({'path': path, 'reason': reason})
            continue
        share = entry['covered'] / entry['lines']
        targets.append({'path': path, 'churn': commits, 'coverage': round(100 * share, 2),
                        'score': round(commits * (1 - share), 2), 'uncovered': entry['uncovered']})
    targets.sort(key=lambda target: (-target['score'], target['path']))
    return {'targets': targets[:limit], 'skipped': skipped}


def churn_counts(repo, since):
    log = git(repo, 'log', f'--since={since}', '--no-renames', '--relative', '--name-only', '--format=')
    counts = {}
    for path in filter(None, log.splitlines()):
        counts[path] = counts.get(path, 0) + 1
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('coverage', help='Normalized report from coverage_baseline.py')
    parser.add_argument('--root', default='.')
    parser.add_argument('--since', default='1.year')
    parser.add_argument('--min-lines', type=int, default=5)
    parser.add_argument('--limit', type=int, default=10)
    parser.add_argument('--paths', nargs='*', default=[], help='Only rank these files and files under these directories')
    args = parser.parse_args(argv)

    coverage = {path: entry for path, entry in json.loads(Path(args.coverage).read_text()).items()
                if within(path, args.paths)}
    print(json.dumps(rank(coverage, churn_counts(args.root, args.since), args.min_lines, args.limit), indent=2))


if __name__ == '__main__':
    main()
