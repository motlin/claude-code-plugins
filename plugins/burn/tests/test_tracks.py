"""Every track file declares the frontmatter the burn Workflow needs, with allowed values."""
from pathlib import Path
import unittest

SKILL = Path(__file__).resolve().parents[1] / 'skills/burn/SKILL.md'
TRACKS = SKILL.parent / 'references/tracks'
KEYS = {'name', 'applies', 'shard', 'invokes', 'evidence'}
OPTIONAL = {'alone'}
APPLIES = {'any', 'has-tests', 'has-coverage-tool', 'lacks-coverage-tool', 'has-mutation-tool', 'has-prompts',
           'has-memories', 'has-docs', 'has-dependencies', 'has-type-checker', 'has-template',
           'has-paid-services', 'has-dead-code-linter'}
SHARDS = {'directory', 'file-set', 'whole-repo', 'skill'}


def parse(path):
    """Split a track file into its flat `key: value` frontmatter and its body."""
    _, frontmatter, body = path.read_text().split('---\n', 2)
    keys = {}
    for line in frontmatter.splitlines():
        key, value = line.split(':', 1)
        keys[key.strip()] = value.strip().strip('"')
    return keys, body.strip()


class TrackFilesTest(unittest.TestCase):
    def test_the_core_and_further_tracks_exist(self):
        self.assertEqual({'code-review', 'coverage', 'coverage-setup', 'mutation', 'test-speed', 'test-assertions',
                              'dead-code', 'docs-drift', 'duplication', 'prompt-audit',
                              'plugin-quality', 'build-warnings', 'memory', 'diataxis',
                              'retry-removal', 'dependency-bumps', 'type-strictness', 'skill-review', 'template-sync',
                              'object-oriented', 'cloud-cost', 'todos'},
                             {path.stem for path in TRACKS.glob('*.md')})

    def test_each_track_declares_every_key_with_an_allowed_value(self):
        for path in sorted(TRACKS.glob('*.md')):
            with self.subTest(track=path.stem):
                keys, body = parse(path)
                self.assertEqual(set(keys) - OPTIONAL, KEYS)
                self.assertIn(keys.get('alone', 'true'), {'true'})
                self.assertEqual(keys['name'], path.stem)
                self.assertIn(keys['applies'], APPLIES | {f'not {key}' for key in APPLIES - {'any'}})
                self.assertIn(keys['shard'], SHARDS)
                self.assertIn('{paths}', keys['invokes'])
                self.assertTrue(keys['evidence'])
                self.assertTrue(body)
                if keys['applies'] != 'any':
                    self.assertIn(f"- `{keys['applies'].removeprefix('not ')}`:", SKILL.read_text())

    def test_tracks_that_compare_full_test_runs_or_timings_run_alone(self):
        alone = {path.stem for path in TRACKS.glob('*.md') if parse(path)[0].get('alone') == 'true'}
        self.assertEqual(alone, {'build-warnings', 'test-speed'})

    def test_plugin_quality_runs_the_instruction_and_mod_skills_wherever_there_are_prompts(self):
        keys, body = parse(TRACKS / 'plugin-quality.md')
        self.assertEqual(keys['applies'], 'has-prompts')
        self.assertEqual(keys['invokes'], 'plugin-and-skill-dev:writing-instructions, '
                         'anthropic-skills:skill-creator and plugin-authoring over {paths}')
        for skill in ('plugin-and-skill-dev:writing-instructions', 'plugin-authoring'):
            with self.subTest(skill=skill):
                self.assertIn(skill, body)

    def test_cloud_cost_applies_to_paid_hosting_and_names_each_provider(self):
        keys, body = parse(TRACKS / 'cloud-cost.md')
        self.assertEqual(keys['applies'], 'has-paid-services')
        for provider in ('Cloudflare', 'Render', 'Firebase Realtime Database'):
            with self.subTest(provider=provider):
                self.assertIn(provider, body)

    def test_todos_does_small_todos_and_marks_finished_tasks_done_only_once_kept(self):
        keys, body = parse(TRACKS / 'todos.md')
        self.assertEqual(keys['applies'], 'any')
        for phrase in ('TODO', '.llm/todo.md', 'afterKept', 'task_mark.py'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, body)
        self.assertNotIn('task_add.py', body)

    def test_coverage_measures_where_a_provider_exists_and_coverage_setup_adds_one_off_by_default(self):
        coverage, _ = parse(TRACKS / 'coverage.md')
        self.assertEqual(coverage['applies'], 'has-coverage-tool')
        keys, body = parse(TRACKS / 'coverage-setup.md')
        self.assertEqual((keys['applies'], keys['shard']), ('lacks-coverage-tool', 'whole-repo'))
        for phrase in ('@vitest/coverage-v8', 'coverage.py', 'just coverage', 'coverage/lcov.info',
                       'default test command', 'git test run', 'CLAUDE.md'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, body)

    def test_dead_code_skips_repos_a_linter_gates_and_turns_one_on_before_sweeping(self):
        keys, body = parse(TRACKS / 'dead-code.md')
        self.assertEqual(keys['applies'], 'not has-dead-code-linter')
        self.assertEqual(keys['shard'], 'whole-repo')
        for phrase in ('knip', 'vulture', 'deadcode', 'clippy', 'test command', 'code:dead-code'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, body)


if __name__ == '__main__':
    unittest.main()
