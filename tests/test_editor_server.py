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


def request(method, path, data=None, extra_headers=''):
    body = json.dumps(data).encode() if data is not None else b''
    head = f'{method} {path} HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n{extra_headers}\r\n'
    connection = Connection(head.encode() + body)
    server = SimpleNamespace(bundle={}, inference_lock=threading.Lock(), server_address=('127.0.0.1', 8765))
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

    def test_two_models_receive_same_prefix(self):
        with patch('editor.complete', side_effect=lambda bundle, model, source: {'model': model}) as predict:
            headers, body = request('POST', '/complete', {'source': 'team.', 'models': ['word-3', 'ast']})
        self.assertIn(b'200 OK', headers)
        self.assertEqual([c.args[2] for c in predict.call_args_list], ['team.', 'team.'])
        self.assertEqual(len(json.loads(body)['results']), 2)

    def test_malformed_requests(self):
        for data in [[], {'source': 42, 'models': ['ast', 'word-1']},
                     {'source': '', 'models': ['unknown', 'ast']},
                     {'source': '', 'models': ['ast']},
                     {'source': '', 'models': [{}, 'ast']}]:
            self.assertIn(b'400', request('POST', '/complete', data)[0])

    def test_foreign_origin_rejected(self):
        headers, _ = request('POST', '/complete', {'source': '', 'models': ['ast', 'word-1']},
                             'Origin: https://example.com\r\n')
        self.assertIn(b'403', headers)


if __name__ == '__main__':
    unittest.main()
