"""In-process contracts for task_add, task_mark, task_get, task_unblock and task_archive.

Each test runs a script's main() with a patched sys.argv, or task_add's
add_task(), and checks its exit status, stdout, stderr and the exact file
contents it leaves behind.
test/scripts/test-task-scripts.bats keeps one subprocess smoke test per script.
"""
import contextlib
from datetime import date
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

import task_add  # noqa: E402
import task_archive  # noqa: E402
import task_get  # noqa: E402
import task_mark  # noqa: E402
import task_unblock  # noqa: E402

TODAY = date.today().strftime('%Y-%m-%d')
MARK_USAGE = 'usage: task_mark.py [-h] [--index INDEX | --title TITLE] [--marker MARKER] [--reason REASON] filename\n'
GET_USAGE = 'usage: task_get.py [-h] [--index INDEX | --range START-END | --limit LIMIT] filename\n'


def run(module, *args, session=None):
    """Run module.main() as if from the command line and return (status, stdout, stderr).

    COLUMNS keeps argparse usage lines on one line whatever the terminal width.
    """
    stdout, stderr = io.StringIO(), io.StringIO()
    environment = {'COLUMNS': '200'}
    if session is not None:
        environment['CLAUDE_CODE_SESSION_ID'] = session

    with (
        mock.patch.object(sys, 'argv', [f'{module.__name__}.py', *map(str, args)]),
        mock.patch.dict(os.environ, environment),
        contextlib.redirect_stdout(stdout),
        contextlib.redirect_stderr(stderr),
    ):
        if session is None:
            os.environ.pop('CLAUDE_CODE_SESSION_ID', None)
        try:
            module.main()
            status = 0
        except SystemExit as exit:
            status = exit.code

    return status, stdout.getvalue(), stderr.getvalue()


class TaskFileTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = Path(directory.name)

    def write(self, name, text):
        path = self.dir / name
        path.write_text(text)
        return path

    def files(self):
        return {path.name: path.read_text() for path in sorted(self.dir.iterdir())}


class AddTest(TaskFileTest):
    def add(self, todo, description):
        """Run add_task(), since task_add has no main(), and return (stdout, stderr)."""
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            task_add.add_task(str(todo), description)
        return stdout.getvalue(), stderr.getvalue()

    def test_excludes_the_list_from_git_and_warns_when_it_is_already_tracked(self):
        no_user_config = {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1'}
        self.enterContext(mock.patch.dict(os.environ, no_user_config))
        subprocess.run(['git', 'init', '--quiet', self.dir], check=True)
        exclude = self.write('.git/info/exclude', '*.log')
        todo = self.dir / '.llm' / 'todo.md'

        self.assertEqual(self.add(todo, 'First task'), ('- [ ] First task\n', ''))
        self.assertEqual(exclude.read_text(), '*.log\n/.llm\n')

        self.assertEqual(self.add(todo, 'Second task'), ('- [ ] Second task\n', ''))
        self.assertEqual(exclude.read_text(), '*.log\n/.llm\n')

        subprocess.run(['git', '-C', self.dir, 'add', '--force', todo], check=True)
        self.assertEqual(self.add(todo, 'Third task'), (
            '- [ ] Third task\n',
            f'Warning: {todo} is tracked by git and cannot be excluded. Run: git rm --cached {todo}\n'))
        self.assertEqual(exclude.read_text(), '*.log\n/.llm\n')
        self.assertEqual(todo.read_text(), '- [ ] First task\n\n- [ ] Second task\n\n- [ ] Third task\n')


class MarkTest(TaskFileTest):
    def test_default_marker_completes_the_first_task_and_prints_its_block(self):
        todo = self.write('todo.md', '- [ ] First task\n      Context line one\n\n- [ ] Second task\n')

        self.assertEqual(run(task_mark, todo), (0, '- [x] First task\n      Context line one\n', ''))
        self.assertEqual(self.files(), {'todo.md': '- [x] First task\n      Context line one\n\n- [ ] Second task\n'})

    def test_reason_lands_below_the_task_body_with_a_label_for_its_marker(self):
        cases = [
            ('!', 'Blocked'),
            ('x', 'Completed'),
            ('>', 'Claimed'),
            ('c', 'Marked [c]'),
        ]
        for marker, label in cases:
            with self.subTest(marker=marker):
                todo = self.write('todo.md', '- [ ] First task\n      Context line one\n      Context line two\n'
                                             '- [ ] Second task\n      Second context\n')
                block = (f'- [{marker}] First task\n      Context line one\n      Context line two\n'
                         f'  {label} {TODAY} session test-session-id: precommit failed on the parser rewrite\n')

                self.assertEqual(
                    run(task_mark, todo, f'--marker={marker}', '--reason=precommit  failed on the parser rewrite',
                        session='test-session-id'),
                    (0, block, ''))
                self.assertEqual(self.files(), {'todo.md': block + '- [ ] Second task\n      Second context\n'})

    def test_reason_keeps_trailing_blank_lines_below_the_stamp(self):
        todo = self.write('todo.md', '- [ ] First task\n      Context line one\n\n- [ ] Second task\n')

        self.assertEqual(
            run(task_mark, todo, '--marker=!', '--reason=worker left the tree dirty', session='test-session-id'),
            (0, f'- [!] First task\n      Context line one\n'
                f'  Blocked {TODAY} session test-session-id: worker left the tree dirty\n', ''))
        self.assertEqual(self.files(), {
            'todo.md': f'- [!] First task\n      Context line one\n'
                       f'  Blocked {TODAY} session test-session-id: worker left the tree dirty\n\n- [ ] Second task\n',
        })

    def test_reason_on_the_last_line_of_a_file_without_a_final_newline(self):
        todo = self.write('todo.md', '- [ ] Only task\n      Context line one')

        self.assertEqual(
            run(task_mark, todo, '--marker=!', '--reason=no session here'),
            (0, f'- [!] Only task\n      Context line one\n  Blocked {TODAY}: no session here\n', ''))
        self.assertEqual(self.files(), {
            'todo.md': f'- [!] Only task\n      Context line one\n  Blocked {TODAY}: no session here\n',
        })

    def test_reason_on_a_task_without_context_names_the_session_only_when_one_is_set(self):
        cases = [
            ('', ''),
            ('   ', ''),
            ('test-session-id', ' session test-session-id'),
        ]
        for session, field in cases:
            with self.subTest(session=session):
                todo = self.write('todo.md', '- [ ] First task\n\n- [ ] Second task\n')
                block = f'- [!] First task\n  Blocked {TODAY}{field}: worker left the tree dirty\n'

                self.assertEqual(
                    run(task_mark, todo, '--marker=!', '--reason=worker left the tree dirty', session=session),
                    (0, block, ''))
                self.assertEqual(self.files(), {'todo.md': f'{block}\n- [ ] Second task\n'})

    def test_index_counts_only_incomplete_tasks(self):
        todo = self.write('todo.md', '- [!] Blocked task\n- [ ] First task\n- [>] Claimed task\n'
                                     '- [ ] Second task\n      Second context\n- [ ] Third task\n')

        self.assertEqual(run(task_mark, todo, '--index', 2, '--marker=>'),
                         (0, '- [>] Second task\n      Second context\n', ''))
        self.assertEqual(self.files(), {
            'todo.md': '- [!] Blocked task\n- [ ] First task\n- [>] Claimed task\n'
                       '- [>] Second task\n      Second context\n- [ ] Third task\n',
        })

    def test_title_marks_an_open_or_claimed_task_out_of_order(self):
        todo = self.write('todo.md', '- [>] Claimed task\n      Claimed context\n- [ ] First task\n'
                                     '- [ ] Second task\n      Second context\n')

        self.assertEqual(run(task_mark, todo, '--title', 'Second task', '--marker=>'),
                         (0, '- [>] Second task\n      Second context\n', ''))
        self.assertEqual(run(task_mark, todo, '--title', 'Claimed task', '--marker=!', '--reason=worker failed',
                             session='test-session-id'),
                         (0, f'- [!] Claimed task\n      Claimed context\n'
                             f'  Blocked {TODAY} session test-session-id: worker failed\n', ''))
        self.assertEqual(run(task_mark, todo, '--title', 'Second task'),
                         (0, '- [x] Second task\n      Second context\n', ''))
        self.assertEqual(self.files(), {
            'todo.md': f'- [!] Claimed task\n      Claimed context\n'
                       f'  Blocked {TODAY} session test-session-id: worker failed\n'
                       f'- [ ] First task\n- [x] Second task\n      Second context\n',
        })

    def test_refusals_exit_1_and_leave_the_file_byte_identical(self):
        content = '- [x] Done task\n- [!] Blocked task\n- [ ] First task with more words\n      Context\n'
        marker_error = 'Error: --marker must be exactly one non-space character\n'
        reason_error = "Error: --reason is required with --marker='!' so the next attempt knows what failed\n"
        cases = [
            (content, ['--marker=!'], reason_error),
            (content, ['--marker=!', '--reason=   '], reason_error),
            (content, ['--marker='], marker_error),
            (content, ['--marker=xx'], marker_error),
            (content, ['--marker= '], marker_error),
            (content, ['--index', 2], 'Error: --index 2 is out of range; 1 incomplete task\n'),
            (content, ['--index', 0], f"{MARK_USAGE}task_mark.py: error: argument --index: '0' must be 1 or greater\n"),
            (content, ['--title', 'Done task'], "Error: no [ ] or [>] task titled 'Done task'\n"),
            (content, ['--title', 'Blocked task'], "Error: no [ ] or [>] task titled 'Blocked task'\n"),
            (content, ['--title', 'First task'], "Error: no [ ] or [>] task titled 'First task'\n"),
            (content, ['--index', 1, '--title', 'First task'],
             f'{MARK_USAGE}task_mark.py: error: argument --title: not allowed with argument --index\n'),
            ('- [x] Done task\n- [>] Claimed task\n', [], 'No incomplete tasks found\n'),
            ('- [x] Done task\n- [>] Claimed task\n', ['--index', 1],
             'Error: --index 1 is out of range; 0 incomplete tasks\n'),
        ]
        for text, args, stderr in cases:
            with self.subTest(args=args):
                todo = self.write('todo.md', text)

                self.assertEqual(run(task_mark, todo, *args), (1, '', stderr))
                self.assertEqual(self.files(), {'todo.md': text})

    def test_missing_file_exits_1(self):
        self.assertEqual(run(task_mark, self.dir / 'todo.md'), (1, '', "No tasks found (file doesn't exist)\n"))

    def test_warns_while_git_would_commit_the_list(self):
        no_user_config = {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1'}
        self.enterContext(mock.patch.dict(os.environ, no_user_config))
        subprocess.run(['git', 'init', '--quiet', self.dir], check=True)
        (self.dir / '.llm').mkdir()
        todo = self.write('.llm/todo.md', '- [ ] First task\n- [ ] Second task\n- [ ] Third task\n')

        self.assertEqual(run(task_mark, todo), (
            0, '- [x] First task\n', f'Warning: {todo} is not gitignored. Add /.llm to .git/info/exclude\n'))

        self.write('.git/info/exclude', '/.llm\n')
        self.assertEqual(run(task_mark, todo), (0, '- [x] Second task\n', ''))

        subprocess.run(['git', '-C', self.dir, 'add', '--force', todo], check=True)
        self.assertEqual(run(task_mark, todo), (
            0, '- [x] Third task\n',
            f'Warning: {todo} is tracked by git and cannot be excluded. Run: git rm --cached {todo}\n'))


class GetTest(TaskFileTest):
    CONTENT = ('- [x] Done task\n      Done context\n- [ ] First task\n      First context\n'
               '- [!] Blocked task\n      Blocked context\n- [>] Claimed task\n      Claimed context\n'
               '- [ ] Second task\n      Second context\n\n- [ ] Third task\n')
    FIRST = '- [ ] First task\n      First context\n'
    SECOND = '- [ ] Second task\n      Second context\n'
    THIRD = '- [ ] Third task\n'

    def test_selections_print_incomplete_tasks_separated_by_blank_lines(self):
        cases = [
            ([], self.FIRST),
            (['--index', 1], self.FIRST),
            (['--index', 2], self.SECOND),
            (['--index', 3], self.THIRD),
            (['--range', '3-3'], self.THIRD),
            (['--range', '2-3'], f'{self.SECOND}\n{self.THIRD}'),
            (['--range', '1-10'], f'{self.FIRST}\n{self.SECOND}\n{self.THIRD}'),
            (['--limit', 2], f'{self.FIRST}\n{self.SECOND}'),
            (['--limit', 10], f'{self.FIRST}\n{self.SECOND}\n{self.THIRD}'),
        ]
        todo = self.write('todo.md', self.CONTENT)
        for args, stdout in cases:
            with self.subTest(args=args):
                self.assertEqual(run(task_get, todo, *args), (0, stdout, ''))

        self.assertEqual(self.files(), {'todo.md': self.CONTENT})

    def test_skips_a_leading_blocked_task_and_prints_nothing_when_none_are_open(self):
        todo = self.write('todo.md', '- [!] Blocked task\n      Blocked context\n- [ ] Next task\n      Next context\n')
        self.assertEqual(run(task_get, todo), (0, '- [ ] Next task\n      Next context\n', ''))

        todo = self.write('todo.md', '- [x] Done\n- [!] Blocked\n')
        self.assertEqual(run(task_get, todo, '--limit', 5), (0, '', ''))

    def test_bad_selections_exit_1(self):
        cases = [
            (['--index', 4], 'Error: --index 4 is out of range; 3 incomplete tasks\n'),
            (['--range', '4-6'], 'Error: --range 4-6 is out of range; 3 incomplete tasks\n'),
            (['--index', 0], f"{GET_USAGE}task_get.py: error: argument --index: '0' must be 1 or greater\n"),
            (['--limit', 'x'], f"{GET_USAGE}task_get.py: error: argument --limit: 'x' is not a whole number\n"),
            (['--range', '3-2'], f"{GET_USAGE}task_get.py: error: argument --range: '3-2' needs 1 <= START <= END\n"),
            (['--range', '0-2'], f"{GET_USAGE}task_get.py: error: argument --range: '0-2' needs 1 <= START <= END\n"),
            (['--range', '1-2,3'], f"{GET_USAGE}task_get.py: error: argument --range: '1-2,3' is not START-END\n"),
            (['--range', '2'], f"{GET_USAGE}task_get.py: error: argument --range: '2' is not START-END\n"),
            (['--index', 1, '--limit', 2],
             f'{GET_USAGE}task_get.py: error: argument --limit: not allowed with argument --index\n'),
        ]
        todo = self.write('todo.md', self.CONTENT)
        for args, stderr in cases:
            with self.subTest(args=args):
                self.assertEqual(run(task_get, todo, *args), (1, '', stderr))

    def test_missing_file_exits_1(self):
        self.assertEqual(run(task_get, self.dir / 'todo.md'), (1, '', "No tasks found (file doesn't exist)\n"))


class UnblockTest(TaskFileTest):
    def test_moves_a_blocked_task_from_an_archive_below_the_open_tasks_in_todo(self):
        self.write('2025-11-19-todo.md', '- [x] Finished task\n- [!] Blocked task\n      First context line\n'
                                         '      Second context line\n'
                                         '      Blocked: the API returned 500 on every attempt\n')
        self.write('todo.md', '- [ ] Existing open task\n      Existing context\n')

        self.assertEqual(run(task_unblock, self.dir), (0, (
            f'{self.dir}/2025-11-19-todo.md: 1 blocked task\n'
            f'  - [!] Blocked task\n'
            f'Total: 1 blocked task recovered into {self.dir}/todo.md\n'), ''))
        self.assertEqual(self.files(), {
            '2025-11-19-todo.md': '- [x] Finished task\n',
            'todo.md': f'- [ ] Existing open task\n      Existing context\n\n'
                       f'- [ ] Blocked task\n      First context line\n      Second context line\n'
                       f'      Blocked: the API returned 500 on every attempt\n  Recovered {TODAY}\n',
        })

    def test_dry_run_reports_every_archive_and_rewrites_nothing(self):
        archives = {
            '2025-11-19-todo.md': '- [!] First blocked task\n      Context one\n'
                                  '- [!] Second blocked task\n      Context two\n',
            '2025-12-04-todo.md': '- [!] Third blocked task\n',
        }
        for name, text in archives.items():
            self.write(name, text)

        self.assertEqual(run(task_unblock, self.dir, '--dry-run'), (0, (
            f'DRY RUN: no files were modified\n'
            f'{self.dir}/2025-11-19-todo.md: 2 blocked tasks\n'
            f'  - [!] First blocked task\n'
            f'  - [!] Second blocked task\n'
            f'{self.dir}/2025-12-04-todo.md: 1 blocked task\n'
            f'  - [!] Third blocked task\n'
            f'Total: 3 blocked tasks would move to {self.dir}/todo.md\n'), ''))
        self.assertEqual(self.files(), archives)

    def test_recovers_from_every_archive_and_todo_below_its_open_tasks(self):
        self.write('2025-11-19-todo.md', '- [!] First archived task\n      Context one\n')
        self.write('2025-12-04-todo.md', '- [!] Second archived task\n      Context two\n')
        self.write('todo.md', '- [!] Blocked in todo\n      Context line\n'
                              '- [ ] Existing open task\n      Existing context\n')

        self.assertEqual(run(task_unblock, self.dir, session='abc-123'), (0, (
            f'{self.dir}/2025-11-19-todo.md: 1 blocked task\n'
            f'  - [!] First archived task\n'
            f'{self.dir}/2025-12-04-todo.md: 1 blocked task\n'
            f'  - [!] Second archived task\n'
            f'{self.dir}/todo.md: 1 blocked task\n'
            f'  - [!] Blocked in todo\n'
            f'Total: 3 blocked tasks recovered into {self.dir}/todo.md\n'), ''))
        self.assertEqual(self.files(), {
            '2025-11-19-todo.md': '',
            '2025-12-04-todo.md': '',
            'todo.md': f'- [ ] Existing open task\n      Existing context\n\n'
                       f'- [ ] First archived task\n      Context one\n  Recovered {TODAY} session abc-123\n\n'
                       f'- [ ] Second archived task\n      Context two\n  Recovered {TODAY} session abc-123\n\n'
                       f'- [ ] Blocked in todo\n      Context line\n  Recovered {TODAY} session abc-123\n',
        })

    def test_keeps_history_and_unblocked_tasks_and_a_second_run_changes_nothing(self):
        self.write('2025-11-19-todo.md', '# Sprint\n\n- [x] Finished task\n      Finished context\n\n'
                                         '- [!] Blocked task\n      Context line\n      Blocked: first failure\n'
                                         '      Recovered 2025-12-04\n      Blocked: second failure\n\n'
                                         '- [ ] Never started task\n      Pending context\n')
        expected = {
            '2025-11-19-todo.md': '# Sprint\n\n- [x] Finished task\n      Finished context\n\n'
                                  '- [ ] Never started task\n      Pending context\n',
            'todo.md': f'- [ ] Blocked task\n      Context line\n      Blocked: first failure\n'
                       f'      Recovered 2025-12-04\n      Blocked: second failure\n  Recovered {TODAY}\n',
        }

        self.assertEqual(run(task_unblock, self.dir)[0], 0)
        self.assertEqual(self.files(), expected)
        self.assertEqual(run(task_unblock, self.dir), (0, 'No blocked tasks found\n', ''))
        self.assertEqual(self.files(), expected)

    def test_trims_whitespace_only_lines_and_never_rewrites_an_archive_without_blocked_tasks(self):
        finished = self.write('2025-11-19-todo.md', '- [x] Finished task\n')
        os.utime(finished, (0, 0))
        self.write('2025-12-04-todo.md', '- [!] Blocked task\n      Context line\n      \n- [x] Finished task\n')

        self.assertEqual(run(task_unblock, self.dir), (0, (
            f'{self.dir}/2025-12-04-todo.md: 1 blocked task\n'
            f'  - [!] Blocked task\n'
            f'Total: 1 blocked task recovered into {self.dir}/todo.md\n'), ''))
        self.assertEqual(self.files(), {
            '2025-11-19-todo.md': '- [x] Finished task\n',
            '2025-12-04-todo.md': '- [x] Finished task\n',
            'todo.md': f'- [ ] Blocked task\n      Context line\n  Recovered {TODAY}\n',
        })
        self.assertEqual(finished.stat().st_mtime, 0)

    def test_nothing_to_recover_creates_no_todo(self):
        self.write('2025-11-19-todo.md', '- [x] Finished task\n')

        self.assertEqual(run(task_unblock, self.dir), (0, 'No blocked tasks found\n', ''))
        self.assertEqual(self.files(), {'2025-11-19-todo.md': '- [x] Finished task\n'})

    def test_a_failed_write_of_todo_leaves_the_blocked_task_in_its_archive(self):
        archive = '- [!] Blocked task\n      Context line\n'
        self.write('2025-11-19-todo.md', archive)

        with mock.patch.object(task_unblock, 'append_tasks', side_effect=OSError('disk full')):
            self.assertEqual(run(task_unblock, self.dir), (1, '', 'Error: disk full\n'))
        self.assertEqual(self.files(), {'2025-11-19-todo.md': archive})

    def test_usage_error_exits_1(self):
        self.assertEqual(run(task_unblock, self.dir, '--bogus'), (
            1, '', 'usage: task_unblock.py [-h] [--dry-run] [directory]\n'
                   'task_unblock.py: error: unrecognized arguments: --bogus\n'))

    def test_missing_directory_exits_1(self):
        missing = self.dir / 'missing'

        self.assertEqual(run(task_unblock, missing), (1, '', f"Error: Directory '{missing}' not found\n"))


class ArchiveTest(TaskFileTest):
    def test_archives_the_list_and_carries_blocked_tasks_forward_still_blocked(self):
        todo = self.write('todo.md', '# Sprint\n\n- [!] First blocked task\n      Context one\n'
                                     '- [x] Finished task\n      Finished context\n\n'
                                     '- [!] Second blocked task\n      Context two\n'
                                     '      Blocked: the API returned 500 on every attempt\n')

        self.assertEqual(run(task_archive, todo), (0, (
            f'Archived to: {self.dir}/{TODAY}-todo.md\n'
            f'Carried forward: 2 blocked tasks\n'), ''))
        self.assertEqual(self.files(), {
            f'{TODAY}-todo.md': '# Sprint\n\n- [x] Finished task\n      Finished context\n\n',
            'todo.md': '- [!] First blocked task\n      Context one\n\n'
                       '- [!] Second blocked task\n      Context two\n'
                       '      Blocked: the API returned 500 on every attempt\n',
        })
        self.assertEqual(run(task_get, todo), (0, '', ''))

    def test_removes_todo_when_nothing_is_blocked_and_numbers_a_taken_archive_name(self):
        self.write(f'{TODAY}-todo.md', '- [x] Older archive\n')
        todo = self.write('todo.md', '- [x] Finished task\n      Finished context\n')

        self.assertEqual(run(task_archive, todo), (0, (
            f'Archived to: {self.dir}/{TODAY}-todo-1.md\n'
            f'Carried forward: 0 blocked tasks\n'), ''))
        self.assertEqual(self.files(), {
            f'{TODAY}-todo-1.md': '- [x] Finished task\n      Finished context\n',
            f'{TODAY}-todo.md': '- [x] Older archive\n',
        })

    def test_never_overwrites_an_archive_whose_numbered_name_is_taken_too(self):
        archives = {f'{TODAY}-todo.md': '- [x] First archive\n', f'{TODAY}-todo-1.md': '- [x] Second archive\n'}
        for name, text in archives.items():
            self.write(name, text)
        todo = self.write('todo.md', '- [x] Finished task\n')

        self.assertEqual(run(task_archive, todo), (0, (
            f'Archived to: {self.dir}/{TODAY}-todo-2.md\n'
            f'Carried forward: 0 blocked tasks\n'), ''))
        self.assertEqual(self.files(), {**archives, f'{TODAY}-todo-2.md': '- [x] Finished task\n'})

    def test_a_failed_carry_forward_leaves_the_blocked_task_in_the_archive(self):
        text = '- [x] Finished task\n- [!] Blocked task\n      Context line\n'
        todo = self.write('todo.md', text)

        with mock.patch.object(task_archive, 'join_sections', side_effect=OSError('disk full')):
            self.assertEqual(run(task_archive, todo), (1, '', 'Error: disk full\n'))
        self.assertEqual(self.files(), {f'{TODAY}-todo.md': text, 'todo.md': ''})

    def test_refuses_any_argument_count_but_one(self):
        todo = self.write('todo.md', '- [x] Finished task\n')

        for args in [], [todo, todo]:
            with self.subTest(args=args):
                self.assertEqual(run(task_archive, *args), (1, '', 'Usage: task_archive.py <filename>\n'))
                self.assertEqual(self.files(), {'todo.md': '- [x] Finished task\n'})

    def test_missing_file_exits_1(self):
        missing = self.dir / 'missing.md'

        self.assertEqual(run(task_archive, missing), (1, '', f"No file to archive (file doesn't exist): {missing}\n"))


if __name__ == '__main__':
    unittest.main()
