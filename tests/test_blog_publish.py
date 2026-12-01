import base64
import json
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import unquote, urlsplit


REPO = Path(__file__).resolve().parents[1]
PIXEL = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP49esXAAXgAu+YSct+AAAAAElFTkSuQmCC'
)
BLUE_PIXEL = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYPgPAAEDAQAIicLsAAAAAElFTkSuQmCC'
)


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.elements = []
        self.html = path.read_text(encoding='utf-8')
        self.feed(self.html)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    def urls(self, tag, attr):
        return [attrs[attr] for name, attrs in self.elements if name == tag and attr in attrs]


class BlogPublishTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.site = self.root / '_site'
        for script in ('build.py', 'blog_content.py'):
            shutil.copyfile(REPO / script, self.root / script)
        self.config = {'name': 'Author', 'title': 'Researcher', 'affiliation': 'Lab',
                       'nav': ['Blog'], 'contact': {}, 'avatar': 'assets/portrait.png', 'blog': []}
        self.save_config()
        (self.root / 'assets').mkdir()
        (self.root / 'assets' / 'portrait.png').write_bytes(PIXEL)

    def save_config(self):
        (self.root / 'config.json').write_text(json.dumps(self.config), encoding='utf-8')

    def post(self, slug, date, draft='false', pixel=PIXEL):
        folder = self.root / 'blog_src' / slug
        (folder / 'images').mkdir(parents=True)
        (folder / 'images' / 'figure.png').write_bytes(pixel)
        body = (f'Body of {slug}.\n\n![Figure](images/figure.png)\n\n'
                '[Download](images/figure.png)\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n'
                '```python\nprint(42)\n```\n')
        metadata = (f'---\ntitle: {slug}\ndate: {date}\nsummary: Notes\ntags: [Test]\n'
                    f'image: images/figure.png\ndraft: {draft}\n---\n\n')
        (folder / 'post.md').write_text((metadata if draft else '') + body, encoding='utf-8')
        return folder

    def build(self, success=True):
        result = subprocess.run([sys.executable, 'build.py', '--site-dir', str(self.site)],
                                cwd=self.root, capture_output=True, encoding='utf-8', errors='replace')
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)

    def snapshot(self):
        return {p.relative_to(self.site): p.read_bytes() for p in self.site.rglob('*') if p.is_file()}

    def test_two_posts_sort_assets_drafts_and_withdrawal(self):
        older = self.post('a-older', '2026-01-02')
        self.post('z-newer', '2026-02-01', pixel=BLUE_PIXEL)
        self.post('_reserved', '2026-12-01')
        self.post('unfinished', '2026-12-01', draft='true')
        self.post('unmarked', '2026-12-01', draft='')
        undecided = self.post('undecided', '2026-12-01') / 'post.md'
        source = undecided.read_text(encoding='utf-8').replace('draft: false\n', '')
        undecided.write_text(source, encoding='utf-8')
        self.build()

        expected = ['blog/z-newer.html', 'blog/a-older.html']
        for name in ('index.html', 'blog.html'):
            page = Page(self.site / name)
            self.assertEqual([u for u in page.urls('a', 'href') if u.startswith('blog/')], expected)
            covers = [u for u in page.urls('img', 'src') if u != self.config['avatar']]
            self.assertEqual(len(covers), 2)
            self.assertNotEqual(covers[0], covers[1])
            for cover, pixel in zip(covers, [BLUE_PIXEL, PIXEL]):
                self.assertEqual((self.site / unquote(urlsplit(cover).path)).read_bytes(), pixel)

        for url, pixel in zip(expected, [BLUE_PIXEL, PIXEL]):
            path = self.site / url
            page = Page(path)
            self.assertIn(f'Body of {path.stem}.', page.html)
            self.assertIn('<table>', page.html)
            self.assertIn('<pre><code', page.html)
            images = page.urls('img', 'src')
            self.assertGreaterEqual(len(images), 2)  # Cover and in-article figure.
            downloads = [u for u in page.urls('a', 'href') if urlsplit(u).path.endswith('.png')]
            self.assertEqual(len(downloads), 1)
            for asset in images + downloads:
                target = (path.parent / unquote(urlsplit(asset).path)).resolve()
                self.assertTrue(target.is_relative_to(self.site))
                self.assertEqual(target.read_bytes(), pixel)

        files = [p.as_posix() for p in self.snapshot()]
        for private in ('blog_src', '_reserved', 'unfinished', 'unmarked', 'undecided', 'post.md'):
            self.assertFalse(any(private in filename for filename in files), private)
        shutil.rmtree(older)
        self.build()
        self.assertFalse((self.site / expected[1]).exists())
        self.assertTrue((self.site / expected[0]).is_file())
        self.assertNotIn(expected[1], Page(self.site / 'index.html').urls('a', 'href'))

    def test_errors_preserve_last_successful_build(self):
        post = self.post('working', '2026-01-02')
        self.build()
        previous = self.snapshot()
        image = post / 'images' / 'figure.png'
        image.unlink()
        self.build(success=False)
        self.assertEqual(self.snapshot(), previous)
        image.write_bytes(PIXEL)

        cases = {
            'missing body': {'title': 'Missing', 'date': '2026-01-02', 'file': 'blog_src/missing/post.md'},
            'duplicate URL': {'title': 'Working', 'date': '2026-01-03', 'summary': 'A separate entry'},
        }
        for problem, entry in cases.items():
            with self.subTest(problem=problem):
                self.config['blog'] = [entry]
                self.save_config()
                self.build(success=False)
                self.assertEqual(self.snapshot(), previous)


if __name__ == '__main__':
    unittest.main()
