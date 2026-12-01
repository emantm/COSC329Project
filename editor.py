"""Local completion editor; adapted from the supplied Assignment Copilot server."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from urllib.parse import urlsplit
import webbrowser

from copilot.dataset import ROOT, load_lock
from copilot.predict import MODEL_IDS, complete
from copilot.train import load_models

ASSETS = {'/': ('index.html', 'text/html; charset=utf-8'),
          '/index.html': ('index.html', 'text/html; charset=utf-8'),
          '/editor.html': ('index.html', 'text/html; charset=utf-8')}


def metadata():
    result = {'models': MODEL_IDS, 'defaults': ['word-5', 'ast'],
              'projects': [{k: p[k] for k in ('repository', 'url', 'topic', 'split', 'license')}
                           for p in load_lock()['projects']]}
    path = ROOT / 'results/evaluation.json'
    if path.exists():
        report = json.loads(path.read_text())
        from copilot.dataset import LOCK, sha256
        if report['lock_sha256'] == sha256(LOCK.read_bytes()):
            result['defaults'] = report['editor_defaults']
            result['case_count'] = report['models'][0]['cases']
            result['results'] = [{k: row[k] for k in ('model', 'accuracy', 'mean_edit_distance')}
                                 for row in report['models']]
    return result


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
            self.respond(metadata())
            return
        asset = ASSETS.get(path)
        if not asset:
            self.send_error(404)
            return
        try:
            self.respond((ROOT / asset[0]).read_bytes(), asset[1])
        except FileNotFoundError:
            self.send_error(503, 'Missing index.html')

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
            source, models = data.get('source'), data.get('models')
            if not isinstance(source, str) or len(source) > 100000:
                raise ValueError('Source must be text, at most 100000 characters')
            if not isinstance(models, list) or len(models) != 2 or any(m not in MODEL_IDS for m in models):
                raise ValueError('Choose two known models')
        except (ValueError, TypeError, UnicodeDecodeError) as error:
            self.respond({'error': str(error)}, status=400)
            return
        if self.server.bundle is None:
            self.respond({'error': 'Train the models first: python -m copilot.train'}, status=503)
            return
        # A parser instance is shared; serialize inference in the threaded server.
        with self.server.inference_lock:
            results = [complete(self.server.bundle, model, source) for model in models]
        self.respond({'results': results})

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
        cli.exit(1, f'{error}\nRun python -m copilot.dataset and python -m copilot.train first.\n')
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    except OSError as error:
        cli.exit(1, f'Could not start editor: {error}. Try --port 8766.\n')
    server.bundle, server.inference_lock = bundle, threading.Lock()
    url = f'http://127.0.0.1:{server.server_address[1]}/'
    print(f'Sports Mini-Copilot: {url}\nKeep this terminal open. Ctrl+C stops it.', flush=True)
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
