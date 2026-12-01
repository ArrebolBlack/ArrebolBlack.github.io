"""Serve a disposable build on localhost and rebuild when its inputs change."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
from threading import Lock


def _inputs(config):
    files = [config]
    for name in ('assets', 'blog_src'):
        folder = config.parent / name
        files.extend(path for path in folder.rglob('*') if path.is_file())
    signature = []
    for path in sorted(files):
        stat = path.stat()
        signature.append((path, stat.st_mtime_ns, stat.st_size))
    return signature


def serve_preview(config, port, preview_slug, build_site):
    config = Path(config).resolve()
    with tempfile.TemporaryDirectory(prefix='blog-preview-') as temporary:
        output = Path(temporary) / '_site'
        lock = Lock()
        signature = None
        error = None

        def refresh():
            nonlocal signature, error
            try:
                current = _inputs(config)
            except OSError as exc:
                signature = None
                return str(exc)
            if current == signature:
                return error
            signature = current
            try:
                build_site(config, output, preview_slug=preview_slug)
                error = None
            except (OSError, ValueError, KeyError, TypeError) as exc:
                error = str(exc)
                print(f'Preview build error: {error}', file=sys.stderr, flush=True)
            return error

        class Handler(SimpleHTTPRequestHandler):
            def end_headers(self):
                self.send_header('Cache-Control', 'no-store')
                super().end_headers()

            def send_head(self):
                if 'If-Modified-Since' in self.headers:
                    del self.headers['If-Modified-Since']
                issue = refresh()
                if issue is not None:
                    self.send_error(503, 'Preview build failed', explain=issue)
                    return None
                return super().send_head()

            # Readers finish using the current files before a rebuild replaces them.
            def do_GET(self):
                with lock:
                    super().do_GET()

            def do_HEAD(self):
                with lock:
                    super().do_HEAD()

        handler = partial(Handler, directory=str(output))
        with ThreadingHTTPServer(('127.0.0.1', port), handler) as server:
            path = f'blog/{preview_slug}.html' if preview_slug else ''
            print(f'Preview: http://127.0.0.1:{server.server_port}/{path}', flush=True)
            print('Refresh after editing. Press Ctrl+C to stop.', flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
