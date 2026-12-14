"""Serve the Mini-Copilot code editor and its completion models locally."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from urllib.parse import urlsplit
import webbrowser

from copilot.autocomplete import complete
from copilot.dataset import LOCK, ROOT, load_lock, sha256
from copilot.predict import MODEL_IDS
from copilot.train import load_models

ASSETS = {'/': ('index.html', 'text/html; charset=utf-8'),
          '/index.html': ('index.html', 'text/html; charset=utf-8'),
          '/editor.html': ('index.html', 'text/html; charset=utf-8'),
          '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
          '/styles.css': ('styles.css', 'text/css; charset=utf-8')}
MAX_SOURCE = 100000


def read_report(name):
    path = ROOT / 'results' / name
    if not path.exists():
        return None
    report = json.loads(path.read_text())
    return report if report.get('lock_sha256') == sha256(LOCK.read_bytes()) else None


def metadata(model_ready=True):
    result = {'models': MODEL_IDS, 'defaults': ['ast', 'word-6'], 'model_ready': model_ready,
              'projects': [{k: p[k] for k in ('repository', 'url', 'topic', 'split', 'license')}
                           for p in load_lock()['projects']]}
    identifiers, editor = read_report('evaluation.json'), read_report('editor_evaluation.json')
    if identifiers:
        result['identifier_cases'] = identifiers['models'][0]['cases']
        result['identifier_results'] = {row['model']: {k: row[k] for k in ('accuracy', 'top3_accuracy', 'mean_edit_distance')}
                                        for row in identifiers['models']}
    if editor:
        result['defaults'] = editor['editor_defaults']
        result['editor_cases'] = editor['models'][0]['cases']
        result['editor_results'] = {row['model']: {k: row[k] for k in (
            'next_token_accuracy', 'next_token_top3', 'typed_completion_accuracy')} for row in editor['models']}
    return result


def parse_completion(data):
    source, cursor = data.get('source'), data.get('cursor', None)
    if not isinstance(source, str) or len(source) > MAX_SOURCE:
        raise ValueError(f'Source must be text, at most {MAX_SOURCE} characters')
    if cursor is None:
        cursor = len(source)
    if not isinstance(cursor, int) or isinstance(cursor, bool) or not 0 <= cursor <= len(source):
        raise ValueError('Cursor must be a position inside the source')
    models = data.get('models')
    if (not isinstance(models, list) or not 1 <= len(models) <= 2 or
            any(not isinstance(m, str) or m not in MODEL_IDS for m in models)):
        raise ValueError('Choose one or two known models')
    length = data.get('max_tokens', 4)
    if not isinstance(length, int) or isinstance(length, bool) or not 1 <= length <= 8:
        raise ValueError('max_tokens must be between 1 and 8')
    return source, cursor, models, length


class Handler(BaseHTTPRequestHandler):
    def respond(self, body, content_type='application/json; charset=utf-8', status=200):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/meta':
            self.respond(metadata(self.server.bundle is not None))
            return
        asset = ASSETS.get(path)
        if not asset:
            self.send_error(404)
            return
        try:
            self.respond((ROOT / asset[0]).read_bytes(), asset[1])
        except FileNotFoundError:
            self.send_error(503, 'Missing app asset')

    def do_POST(self):
        if urlsplit(self.path).path != '/complete':
            self.send_error(404)
            return
        origin = self.headers.get('Origin')
        if origin and origin != f'http://127.0.0.1:{self.server.server_address[1]}':
            self.respond({'error': 'Open the editor at its local server address'}, status=403)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 500000:
                raise ValueError('Request size must be between 1 and 500000 bytes')
            if self.headers.get_content_type() != 'application/json':
                raise ValueError('Expected application/json')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError('Expected a JSON object')
            source, cursor, models, max_tokens = parse_completion(data)
        except (ValueError, TypeError, UnicodeDecodeError) as error:
            self.respond({'error': str(error)}, status=400)
            return
        if self.server.bundle is None:
            self.respond({'error': 'The models are not trained yet. Run python -m copilot.dataset and '
                                   'python -m copilot.train, then restart the editor.'}, status=503)
            return
        # The Tree-sitter parser is shared; serialize inference in the threaded server.
        with self.server.inference_lock:
            results = complete(self.server.bundle, models, source, cursor, max_tokens=max_tokens)
        self.respond({'cursor': cursor, 'results': results})

    def log_message(self, *args):
        pass


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--port', type=int, default=8765)
    cli.add_argument('--open', action='store_true')
    args = cli.parse_args()
    if not 0 <= args.port <= 65535:
        cli.error('Port must be between 0 and 65535')
    try:
        bundle = load_models()
    except (FileNotFoundError, ValueError) as error:
        bundle = None
        print(f'Suggestions are unavailable: {error}\n'
              'Run python -m copilot.dataset and python -m copilot.train, then restart.', flush=True)
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    except OSError as error:
        cli.exit(1, f'Could not start editor: {error}. Try --port 8766.\n')
    server.bundle, server.inference_lock = bundle, threading.Lock()
    url = f'http://127.0.0.1:{server.server_address[1]}/'
    print(f'Mini-Copilot editor: {url}\nKeep this terminal open. Ctrl+C stops it.', flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
