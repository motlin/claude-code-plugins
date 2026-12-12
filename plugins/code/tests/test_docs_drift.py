"""Doc-set discovery and claim-checking contracts for docs_drift."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

from git_repo import git, init, write

PLUGIN = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('docs_drift', PLUGIN / 'scripts/docs_drift.py')
docs_drift = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docs_drift)


def commit(root, message):
    git(root, 'add', '-A')
    git(root, 'commit', '-q', '-m', message)


class DocsTest(unittest.TestCase):
    def test_lists_the_doc_set_under_the_paths(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, {
                'README.md': '', 'CLAUDE.md': '', 'AGENTS.md': '', 'notes.md': '',
                'plugins/fake/README.md': '', 'plugins/fake/skills/one/SKILL.md': '',
                'plugins/fake/commands/run.md': '', 'node_modules/dep/README.md': '',
            })
            self.assertEqual(docs_drift.docs(root, []), [
                'AGENTS.md', 'CLAUDE.md', 'README.md', 'plugins/fake/README.md',
                'plugins/fake/commands/run.md', 'plugins/fake/skills/one/SKILL.md',
            ])
            self.assertEqual(docs_drift.docs(root, ['plugins/fake/skills']), ['plugins/fake/skills/one/SKILL.md'])

    def test_since_keeps_only_docs_that_name_a_changed_file(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, {
                'README.md': 'See `src/fake.py`.\n', 'CLAUDE.md': 'See `src/other.py`.\n',
                'src/fake.py': '', 'src/other.py': '',
            })
            init(root)
            commit(root, 'base')
            write(root, {'src/fake.py': 'changed = True\n'})
            commit(root, 'change')
            self.assertEqual(docs_drift.docs(root, [], since='HEAD~1'), ['README.md'])


class ClaimsTest(unittest.TestCase):
    def claims(self, files, doc, history=()):
        with tempfile.TemporaryDirectory() as root:
            init(root)
            for step in history:
                for name, text in step.items():
                    if text is None:
                        git(root, 'mv', *name)
                    else:
                        write(root, {name: text})
                commit(root, 'step')
            write(root, files)
            return docs_drift.claims(root, [doc])

    def test_a_link_or_path_to_a_renamed_file_names_its_replacement(self):
        self.assertEqual(self.claims({
            'README.md': 'Read [the guide](docs/old.md) and run `scripts/old.sh`.\n',
        }, 'README.md', history=[
            {'docs/old.md': 'guide\n', 'scripts/old.sh': 'echo fake\n'},
            {('docs/old.md', 'docs/new.md'): None},
            {('scripts/old.sh', 'scripts/new.sh'): None},
        ]), [
            {'doc': 'README.md', 'line': 1, 'kind': 'path', 'claim': 'docs/old.md',
             'status': 'renamed', 'replacement': 'docs/new.md'},
            {'doc': 'README.md', 'line': 1, 'kind': 'path', 'claim': 'scripts/old.sh',
             'status': 'renamed', 'replacement': 'scripts/new.sh'},
        ])

    def test_a_missing_path_without_a_rename_is_contradicted(self):
        self.assertEqual(self.claims({
            'README.md': '[ok](docs/here.md#usage) [gone](docs/gone.md) [web](https://example.com/x.md)\n',
            'docs/here.md': '',
        }, 'README.md'), [
            {'doc': 'README.md', 'line': 1, 'kind': 'path', 'claim': 'docs/gone.md', 'status': 'contradicted'},
        ])

    def test_paths_resolve_against_the_doc_directory_or_the_root(self):
        self.assertEqual(self.claims({
            'plugins/fake/README.md': 'See [skill](skills/one/SKILL.md) and `plugins/fake/skills/one/SKILL.md`.\n',
            'plugins/fake/skills/one/SKILL.md': '',
        }, 'plugins/fake/README.md'), [])

    def test_paths_resolve_against_any_directory_above_the_doc(self):
        self.assertEqual(self.claims({
            'plugins/fake/skills/one/SKILL.md': 'The plugin root contains this `skills/one/SKILL.md` file.\n',
        }, 'plugins/fake/skills/one/SKILL.md'), [])

    def test_placeholder_and_ignored_paths_are_not_claims(self):
        self.assertEqual(self.claims({
            '.gitignore': '.llm/\n',
            'README.md': 'Run `<plugin-root>/scripts/x.py`, `${ROOT}/a/b.sh`, `src/*.py` or `~/.claude/x.md`.\n'
                         'Write `.llm/fake/ledger.json`, never `.git/index.lock`; see [the page](URL).\n',
        }, 'README.md'), [])

    def test_paths_git_rejects_are_contradicted_without_hiding_ignored_paths(self):
        with tempfile.TemporaryDirectory() as root:
            git(root, 'init', '-q')
            write(root, {
                '.gitignore': '.llm/\n', 'real/kept.md': '', 'module/.git': 'gitdir: elsewhere\n',
                'README.md': '[a](../outside.md) [b](/abs/x.md) [c](linked/x.md) [d](module/x.md) [e](.llm/x.md)\n',
            })
            Path(root, 'linked').symlink_to('real')
            git(root, 'update-index', '--add', '--cacheinfo', f'160000,{"1" * 40},module')
            self.assertEqual(docs_drift.claims(root, ['README.md']), [
                {'doc': 'README.md', 'line': 1, 'kind': 'path', 'claim': claim, 'status': 'contradicted'}
                for claim in ['../outside.md', '/abs/x.md', 'linked/x.md', 'module/x.md']
            ])

    def test_recipes_and_scripts_are_checked_both_ways(self):
        self.assertEqual(self.claims({
            'README.md': 'Run `just test`, `just deploy`, `npm run build` and `npm run lint`.\n'
                         'Check `just` recipes against the `justfile`.\n',
            'justfile': 'set shell := ["bash"]\nroot := "x"\ndefault:\n    @just --list\n\n# Run tests\ntest quick="": install\n    ./run\n\nrelease VERSION:\n    ./r\n',
            'package.json': json.dumps({'scripts': {'build': 'tsc', 'watch': 'tsc -w'}}),
        }, 'README.md'), [
            {'doc': 'README.md', 'line': 1, 'kind': 'recipe', 'claim': 'just deploy', 'status': 'contradicted'},
            {'doc': 'README.md', 'line': 1, 'kind': 'recipe', 'claim': 'npm run lint', 'status': 'contradicted'},
            {'doc': None, 'line': None, 'kind': 'undocumented', 'claim': 'just release', 'status': 'check'},
            {'doc': None, 'line': None, 'kind': 'undocumented', 'claim': 'npm run watch', 'status': 'check'},
        ])

    def test_a_stale_manifest_version_is_contradicted(self):
        self.assertEqual(self.claims({
            'README.md': 'Install fake-tool@1.2.0, or fake-tool@2.0.0 for the latest.\n',
            'package.json': json.dumps({'name': 'fake-tool', 'version': '2.0.0'}),
        }, 'README.md'), [
            {'doc': 'README.md', 'line': 1, 'kind': 'version', 'claim': 'fake-tool@1.2.0',
             'status': 'contradicted', 'replacement': 'fake-tool@2.0.0'},
        ])

    def test_hard_coded_counts_are_flagged_for_checking(self):
        self.assertEqual(self.claims({
            'README.md': 'This repo has 12 plugins and three skills.\nIt took 2 days.\n'
                         'Counts such as "5 tools" are examples. <!-- docs-drift: skip -->\n',
        }, 'README.md'), [
            {'doc': 'README.md', 'line': 1, 'kind': 'count', 'claim': '12 plugins', 'status': 'check'},
            {'doc': 'README.md', 'line': 1, 'kind': 'count', 'claim': 'three skills', 'status': 'check'},
        ])


class MainTest(unittest.TestCase):
    def test_strict_exits_1_while_a_renamed_path_remains(self):
        with tempfile.TemporaryDirectory() as root:
            init(root)
            write(root, {'docs/old.md': 'guide\n'})
            commit(root, 'base')
            git(root, 'mv', 'docs/old.md', 'docs/new.md')
            commit(root, 'rename')
            write(root, {'README.md': '[x](docs/old.md)\n'})
            stdout = io.StringIO()
            with self.assertRaises(SystemExit) as stopped, contextlib.redirect_stdout(stdout):
                docs_drift.main(['--root', root, 'claims', '--strict', 'README.md'])
            self.assertEqual((stopped.exception.code, json.loads(stdout.getvalue())), (1, [
                {'doc': 'README.md', 'line': 1, 'kind': 'path', 'claim': 'docs/old.md', 'status': 'renamed',
                 'replacement': 'docs/new.md'},
            ]))
            write(root, {'README.md': '[x](docs/new.md)\n'})
            stdout = io.StringIO()
            with self.assertRaises(SystemExit) as stopped, contextlib.redirect_stdout(stdout):
                docs_drift.main(['--root', root, 'claims', '--strict', 'README.md'])
            self.assertEqual((stopped.exception.code, json.loads(stdout.getvalue())), (0, []))


if __name__ == '__main__':
    unittest.main()
