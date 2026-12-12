"""Every track file declares the frontmatter the burn Workflow needs, with allowed values."""
from pathlib import Path
import unittest

TRACKS = Path(__file__).resolve().parents[1] / 'skills/burn/references/tracks'
KEYS = {'name', 'applies', 'shard', 'invokes', 'evidence'}
APPLIES = {'any', 'has-tests', 'has-coverage-tool', 'has-mutation-tool', 'has-prompts',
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
        self.assertLessEqual({'code-review', 'coverage', 'mutation', 'test-speed', 'test-assertions',
                              'dead-code', 'docs-drift', 'duplication', 'prompt-audit',
                              'plugin-quality', 'build-warnings', 'memory', 'diataxis',
                              'retry-removal', 'dependency-bumps', 'type-strictness', 'skill-review', 'template-sync',
                              'object-oriented', 'cloud-cost', 'todos'},
                             {path.stem for path in TRACKS.glob('*.md')})

    def test_each_track_declares_every_key_with_an_allowed_value(self):
        for path in sorted(TRACKS.glob('*.md')):
            with self.subTest(track=path.stem):
                keys, body = parse(path)
                self.assertEqual(set(keys), KEYS)
                self.assertEqual(keys['name'], path.stem)
                self.assertIn(keys['applies'], APPLIES | {f'not {key}' for key in APPLIES - {'any'}})
                self.assertIn(keys['shard'], SHARDS)
                self.assertIn('{paths}', keys['invokes'])
                self.assertTrue(keys['evidence'])
                self.assertTrue(body)

    def test_plugin_quality_runs_the_instruction_and_mod_skills_wherever_there_are_prompts(self):
        keys, body = parse(TRACKS / 'plugin-quality.md')
        self.assertEqual(keys['applies'], 'has-prompts')
        for skill in ('plugin-and-skill-dev:writing-instructions', 'plugin-authoring'):
            with self.subTest(skill=skill):
                self.assertIn(skill, keys['invokes'])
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

    def test_dead_code_skips_repos_a_linter_gates_and_turns_one_on_before_sweeping(self):
        keys, body = parse(TRACKS / 'dead-code.md')
        self.assertEqual(keys['applies'], 'not has-dead-code-linter')
        self.assertEqual(keys['shard'], 'whole-repo')
        for phrase in ('knip', 'vulture', 'deadcode', 'clippy', 'test command', 'code:dead-code'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, body)


if __name__ == '__main__':
    unittest.main()
