"""Retain the baseline's socket-free HTTP regression approach."""
import io
import json
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from editor import Handler, ROOT


class Connection:
    def __init__(self, request):
        self.request = io.BytesIO(request)
        self.response = bytearray()

    def makefile(self, *args):
        return self.request

    def sendall(self, data):
        self.response.extend(data)


def request(method, path, data=None, extra_headers='', model_ready=True):
    body = json.dumps(data).encode() if data is not None else b''
    head = f'{method} {path} HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n{extra_headers}\r\n'
    connection = Connection(head.encode() + body)
    server = SimpleNamespace(bundle={} if model_ready else None,
                             inference_lock=threading.Lock(), server_address=('127.0.0.1', 8765))
    Handler(connection, ('127.0.0.1', 1), server)
    return bytes(connection.response).split(b'\r\n\r\n', 1)


class EditorTests(unittest.TestCase):
    def test_allowlisted_assets_and_metadata(self):
        headers, body = request('GET', '/editor.html?demo=1')
        self.assertIn(b'200 OK', headers)
        self.assertEqual(body, (ROOT / 'index.html').read_bytes())
        headers, body = request('GET', '/meta')
        self.assertEqual(len(json.loads(body)['projects']), 10)

    def test_artifacts_are_not_served(self):
        headers, _ = request('GET', '/artifacts/models.pkl.gz')
        self.assertIn(b'404', headers)

    def test_page_and_metadata_work_without_models(self):
        headers, _ = request('GET', '/', model_ready=False)
        self.assertIn(b'200', headers)
        headers, body = request('GET', '/meta', model_ready=False)
        self.assertFalse(json.loads(body)['model_ready'])
        for path in ('/missions', '/assets/codequest-logo.png'):
            self.assertIn(b'404', request('GET', path)[0])

    def test_two_models_receive_same_source_and_cursor(self):
        with patch('editor.complete', return_value=[{'model': 'word-3'}, {'model': 'ast'}]) as predict:
            headers, body = request('POST', '/complete', {'source': 'team.score', 'cursor': 5,
                                                          'models': ['word-3', 'ast'], 'max_tokens': 2})
        self.assertIn(b'200 OK', headers)
        bundle, models, source, cursor = predict.call_args.args
        self.assertEqual((models, source, cursor, predict.call_args.kwargs), (['word-3', 'ast'], 'team.score', 5, {'max_tokens': 2}))
        self.assertEqual(json.loads(body)['cursor'], 5)
        self.assertEqual(len(json.loads(body)['results']), 2)

    def test_cursor_defaults_to_end(self):
        with patch('editor.complete', return_value=[]) as predict:
            request('POST', '/complete', {'source': 'ret', 'models': ['ast']})
        self.assertEqual(predict.call_args.args[3], 3)

    def test_completion_explains_when_models_are_missing(self):
        headers, body = request('POST', '/complete', {'source': 'ret', 'models': ['ast']}, model_ready=False)
        self.assertIn(b'503', headers)
        self.assertIn('not trained', json.loads(body)['error'])

    def test_old_exercise_routes_are_gone(self):
        for path in ('/suggest', '/check'):
            self.assertIn(b'404', request('POST', path, {'source': '', 'models': ['ast']})[0])

    def test_malformed_requests(self):
        for data in [[], {'source': 42, 'models': ['ast', 'word-1']},
                     {'source': '', 'models': ['unknown', 'ast']},
                     {'source': '', 'models': []},
                     {'source': '', 'models': ['ast', 'word-1', 'word-2']},
                     {'source': '', 'models': [{}, 'ast']},
                     {'source': 'abc', 'cursor': 4, 'models': ['ast']},
                     {'source': 'abc', 'cursor': -1, 'models': ['ast']},
                     {'source': 'abc', 'cursor': True, 'models': ['ast']},
                     {'source': 'abc', 'models': ['ast'], 'max_tokens': 0},
                     {'source': 'abc', 'models': ['ast'], 'max_tokens': 9}]:
            self.assertIn(b'400', request('POST', '/complete', data)[0])

    def test_foreign_origin_rejected(self):
        headers, _ = request('POST', '/complete', {'source': '', 'models': ['ast', 'word-1']},
                             'Origin: https://example.com\r\n')
        self.assertIn(b'403', headers)


if __name__ == '__main__':
    unittest.main()
