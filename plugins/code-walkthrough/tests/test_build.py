"""Source alignment and reproducibility contracts for the walkthrough renderer."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from html.parser import HTMLParser
import importlib.util
import io
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[1]
RUNTIME = PLUGIN.parents[1] / '.llm/code-walkthrough'
spec = importlib.util.spec_from_file_location('walkthrough_build', PLUGIN / 'scripts/build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def fake_render(spec, sections, root, runtime=None, single=False):
    """Stand in for Astro: the page shows each step's lines and digest, so a moved or changed excerpt changes it."""
    return {'index.html': repr(sections)}, [step['id'] for section in sections for step in section['steps'] if step['stale']]


class CodeText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_code = False
        self.in_number = False
        self.lines = []

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag == 'code':
            self.in_code = True
        if self.in_code and attributes.get('class') == 'line':
            self.lines.append('')
        if attributes.get('class') == 'number':
            self.in_number = True

    def handle_endtag(self, tag):
        if tag == 'code':
            self.in_code = False
        if tag == 'span':
            self.in_number = False

    def handle_data(self, value):
        if self.in_code and not self.in_number:
            self.lines[-1] += value


class RendererTests(unittest.TestCase):
    def setUp(self):
        scratch = PLUGIN.parents[1] / '.llm'
        scratch.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = 'local x = 1\nfunction tick()\n    return x\nend -- tick\n'
        (self.root / 'sample.lua').write_text(self.source)
        self.spec = {'title': 'Example', 'sections': [{'file': 'sample.lua', 'title': 'Frame', 'steps': [
            {'id': 'tick', 'title': 'Read x', 'start': 'function tick()', 'end': 'end -- tick', 'html': '<p>Return x.</p>'}
        ]}]}
        self.spec_path = self.root / 'walkthrough.json'
        self.output = self.root / 'walkthrough.html'
        self.spec_path.write_text(json.dumps(self.spec))

    def cli(self, *arguments, output=None):
        mode = [] if output else ['--single-page']
        return subprocess.run([sys.executable, str(PLUGIN / 'scripts/build.py'), '--runtime', str(RUNTIME), '--root', str(self.root), '--spec', str(self.spec_path), '--output', str(output or self.output), *mode, *arguments], capture_output=True, text=True)

    def main(self, *arguments):
        """Run build.main in-process on the single-page output with fake_render: (exit code, stdout, stderr)."""
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = build.main(['--root', str(self.root), '--spec', str(self.spec_path), '--output', str(self.output), '--single-page', *arguments], render=fake_render)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_anchor_range_and_review_survive_line_insertion(self):
        first, last, digest = build.resolve(self.source, 'function tick()', 'end -- tick')
        shifted = build.resolve('-- extra\n' + self.source, 'function tick()', 'end -- tick')
        self.assertEqual((first, last, digest, shifted), (2, 4, hashlib.sha256(b'function tick()\n    return x\nend -- tick').hexdigest(), (3, 5, digest)))

    def test_ambiguous_missing_and_reversed_anchors_fail(self):
        cases = [('x', None, "Anchor must occur exactly once: 'x'"), ('missing', None, "Anchor must occur exactly once: 'missing'"), ('end -- tick', 'function tick()', 'End anchor precedes start anchor')]
        for start, end, message in cases:
            with self.subTest(start=start):
                with self.assertRaises(ValueError) as error:
                    build.resolve(self.source, start, end)
                self.assertEqual(str(error.exception), message)

    def test_complete_listing_preserves_code_and_escapes_html(self):
        source = '\n\nlocal text = "<script>alert(1)</script> & {{TITLE}}"\nreturn text\n\n'
        (self.root / 'sample.lua').write_text(source)
        self.spec['sections'][0]['steps'][0].update(start='return text', end='return text')
        sections = build.prepare(self.spec, self.root)
        files, warnings = build.render(self.spec, sections, self.root, RUNTIME, single=True)
        page = files['index.html']
        parser = CodeText()
        parser.feed(page)
        self.assertEqual((parser.lines, warnings), (source.splitlines(), ['tick']))

    def test_spec_lexers_highlight_by_filename_and_alias_before_pygments(self):
        (self.root / 'lexers').mkdir()
        (self.root / 'lexers/toy.py').write_text(
            'from pygments.lexer import RegexLexer\n'
            'from pygments.token import Keyword, Text\n'
            'class ToyLexer(RegexLexer):\n'
            '    name = "Toy"\n'
            '    aliases = ["toy"]\n'
            '    filenames = ["*.toy", "*.lua"]\n'
            '    tokens = {"root": [(r"\\btick\\b", Keyword), (r"(?s).", Text)]}\n'
        )
        (self.root / 'sample.toy').write_text(self.source)
        self.spec['lexers'] = [{'module': 'lexers/toy.py', 'class': 'ToyLexer'}]
        step = self.spec['sections'][0]['steps'][0]
        self.spec['sections'] = [dict(self.spec['sections'][0], file=name, steps=[dict(step, id=f'tick-{index}')], **extra)
                                 for index, (name, extra) in enumerate([('sample.toy', {}), ('sample.lua', {'language': 'toy'}), ('sample.lua', {})])]
        sections = build.prepare(self.spec, self.root)
        files, _ = build.render(self.spec, sections, self.root, RUNTIME, single=True)
        page = files['index.html']
        self.assertEqual((page.count('Toy · Complete file'), page.count('<span class="k">tick</span>'), page.count('Lua · Complete file')), (3, 6, 0))

    def test_python_experiment_and_scripts_are_embedded_and_rebuild_identically(self):
        (self.root / 'sample.py').write_text('def tick():\n    return 1\n')
        (self.root / 'experiment.html').write_text('<div class="lab">A counter experiment</div>')
        (self.root / 'experiment.js').write_text('window.exampleCounter = 0;')
        (self.root / 'demo.html').write_text('<pre><code>$ counter --help</code></pre>')
        self.spec['sections'] = [{'file': 'sample.py', 'title': 'Counter', 'steps': [
            {'id': 'tick', 'title': 'Return one', 'start': 'return 1', 'html': '<p>Return one.</p>'}
        ], 'experiments': [{'id': 'counter', 'title': 'Try a counter', 'html': '<p>Increment the count.</p>', 'file': 'experiment.html'}]}]
        self.spec['scripts'] = ['experiment.js']
        self.spec['preface'] = [{'id': 'demo', 'title': 'Run the counter', 'file': 'demo.html'}]
        self.spec_path.write_text(json.dumps(self.spec))
        result = self.cli('--review', 'all')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        page = self.output.read_text()
        astro = json.loads((PLUGIN / 'assets/astro/package.json').read_text())['dependencies']['astro']
        for text in [f'Astro v{astro}', 'Python · Complete file', 'A counter experiment', 'window.exampleCounter = 0;']:
            with self.subTest(text=text):
                self.assertIn(text, page)
        preface = '<section class="preface" id="demo"><div class="preface-body"><h2>Run the counter</h2><pre><code>$ counter --help</code></pre></div></section>'
        self.assertLess(page.index(preface), page.index('id="section-1"'))
        check = self.cli('--check')
        self.assertEqual((check.returncode, check.stdout, check.stderr), (0, 'HTML matches current source and reviewed excerpts.\n', ''))

    def test_pages_give_each_preface_and_section_its_own_url(self):
        (self.root / 'other.lua').write_text('return 2\n')
        (self.root / 'demo.html').write_text('<p>See <a href="#tick">tick</a> and <a href="#two">two</a>.</p>')
        self.spec['sections'][0]['steps'][0]['html'] = '<p>Compare <a href="#two">two</a>.</p>'
        self.spec['sections'].append({'id': 'second', 'file': 'other.lua', 'title': 'Other', 'steps': [
            {'id': 'two', 'title': 'Return two', 'start': 'return 2', 'html': '<p>Back to <a href="#tick">tick</a> and <a href="#demo">the demo</a>.</p>'}
        ]})
        self.spec['preface'] = [{'id': 'demo', 'title': 'Run it', 'file': 'demo.html'}]
        self.spec_path.write_text(json.dumps(self.spec))
        site = self.root / 'site'
        result = self.cli('--review', 'all', output=site)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        files = sorted(path.relative_to(site).as_posix() for path in site.rglob('*') if path.is_file())
        pages = {name: (site / name).read_text() for name in files}
        links = {name: re.findall(r'(?:href|data-page-[a-z]+|value)="([^"]*)"', page) for name, page in pages.items()}
        code = {name: CodeText() for name in files}
        for name, parser in code.items():
            parser.feed(pages[name])
        self.assertEqual(
            (files, links, {name: parser.lines for name, parser in code.items()}, re.search(r'const moved = (\{.*?\});', pages['index.html']).group(1)),
            (
                ['demo/index.html', 'index.html', 'second/index.html', 'tick/index.html'],
                {
                    'demo/index.html': ['../', '../tick/', '../', '../', '../demo/', '../tick/', '../second/', '../tick/#tick', '../second/#two', '../', '../tick/'],
                    'index.html': ['./', 'demo/', './', './', 'demo/', 'tick/', 'second/', 'demo/', 'tick/', 'second/', 'demo/'],
                    'second/index.html': ['#section-2', '../', '../tick/#tick', '../', '../', '../demo/', '../tick/', '../second/', '#two', '../tick/#tick', '../demo/#demo', '../tick/'],
                    'tick/index.html': ['#section-1', '../', '../demo/', '../second/', '../', '../', '../demo/', '../tick/', '../second/', '#tick', '../second/#two', '../demo/', '../second/'],
                },
                {'demo/index.html': [], 'index.html': [], 'second/index.html': ['return 2'], 'tick/index.html': self.source.splitlines()},
                '{"demo":"demo","section-1":"tick","tick":"tick","section-2":"second","two":"second"}',
            ),
        )

    def test_pages_need_a_directory(self):
        result = self.cli(output=self.root / 'site.html')
        self.assertEqual((result.returncode, result.stderr), (2, 'Pages are written to a directory; pass --single-page for one HTML file: ' + str(self.root / 'site.html') + '\n'))

    def test_changed_excerpt_requires_review_but_relocation_does_not(self):
        built, matches = (0, f'Built {self.output}: 1 complete source panels.\n', ''), (0, 'HTML matches current source and reviewed excerpts.\n', '')
        self.assertEqual(self.main('--review', 'tick'), built)
        (self.root / 'sample.lua').write_text('-- extra\n' + self.source)
        self.assertEqual((self.main(), self.main('--check')), (built, matches))
        (self.root / 'sample.lua').write_text(self.source.replace('return x', 'return x + 1'))
        self.assertEqual((self.main(), self.main('--check')), ((0, built[1], 'Needs review: tick\n'), (1, '', 'Needs review: tick\n')))

    def test_check_and_plain_builds_leave_the_spec_alone_and_a_failing_check_writes_nothing(self):
        self.assertEqual(self.main('--review', 'all')[0], 0)
        before = (self.spec_path.read_bytes(), self.output.read_bytes())
        self.assertEqual((self.main('--check')[0], self.main()[0], self.spec_path.read_bytes(), self.output.read_bytes()), (0, 0, *before))
        (self.root / 'sample.lua').write_text('-- extra\n' + self.source)
        self.assertEqual((self.main('--check'), self.spec_path.read_bytes(), self.output.read_bytes()), ((1, '', 'Rendered HTML is stale.\n'), *before))
        self.output.write_text('stale output')
        self.assertEqual((self.main('--check'), self.output.read_text()), ((1, '', 'Rendered HTML is stale.\n'), 'stale output'))

    def test_invalid_anchor_does_not_overwrite_existing_output(self):
        self.output.write_text('previous output')
        (self.root / 'sample.lua').write_text('return 1\n')
        result = self.cli('--review', 'all')
        self.assertEqual((result.returncode, result.stderr, self.output.read_text(), self.spec_path.read_text()), (2, "Anchor must occur exactly once: 'function tick()'\n", 'previous output', json.dumps(self.spec)))

    def test_duplicate_ids_and_escape_paths_fail(self):
        self.spec['sections'][0]['steps'] *= 2
        with self.assertRaises(ValueError) as error:
            build.prepare(self.spec, self.root)
        self.assertEqual(str(error.exception), 'Duplicate step ID: tick')
        with self.assertRaises(ValueError) as error:
            build.within(self.root, '../outside.lua')
        self.assertEqual(str(error.exception), 'Path escapes source root: ../outside.lua')

    def test_review_only_accepts_selected_steps(self):
        self.spec['sections'][0]['steps'].append({'id': 'setup', 'title': 'Initialize x', 'start': 'local x = 1', 'html': '<p>Start at one.</p>'})
        self.spec_path.write_text(json.dumps(self.spec))
        self.assertEqual(self.main('--review', 'tick')[0], 0)
        resolved = build.prepare(json.loads(self.spec_path.read_text()), self.root)
        self.assertEqual([(s['id'], s['stale']) for s in resolved[0]['steps']], [('tick', False), ('setup', True)])


if __name__ == '__main__':
    unittest.main()
