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

    def test_five_exercises_and_welcome_are_available_without_models(self):
        headers, body = request('GET', '/missions', model_ready=False)
        self.assertIn(b'200', headers)
        missions = json.loads(body)['missions']
        self.assertEqual(len(missions), 5)
        self.assertTrue(all('tests' not in mission for mission in missions))
        headers, body = request('GET', '/', model_ready=False)
        self.assertIn(b'200', headers)
        headers, body = request('GET', '/meta', model_ready=False)
        self.assertFalse(json.loads(body)['model_ready'])

    def test_two_models_receive_same_prefix(self):
        with patch('editor.complete', side_effect=lambda bundle, model, source: {'model': model}) as predict, \
                patch('editor.complete_game') as game_predict:
            headers, body = request('POST', '/complete', {'source': 'team.', 'models': ['word-3', 'ast']})
        self.assertIn(b'200 OK', headers)
        self.assertEqual([c.args[2] for c in predict.call_args_list], ['team.', 'team.'])
        self.assertEqual(len(json.loads(body)['results']), 2)
        self.assertNotIn('game_results', json.loads(body))
        game_predict.assert_not_called()

    def test_mission_suggestions_use_only_text_before_blank(self):
        code = 'def team_total(scores):\n    total = 0\n    ___ score in scores:\n        total += score\n    return total'
        with patch('editor.complete', side_effect=lambda bundle, model, source: {'model': model, 'predictions': ['self']}) as predict, \
                patch('editor.complete_game', side_effect=lambda bundle, model, mission_id, source:
                      {'model': model, 'predictions': ['for']}) as game_predict:
            headers, body = request('POST', '/suggest',
                                    {'mission_id': 'team-total', 'code': code, 'models': ['word-6', 'ast']})
        self.assertIn(b'200 OK', headers)
        self.assertEqual([c.args[2] for c in predict.call_args_list], [code.split('___')[0]] * 2)
        self.assertEqual([c.args[3] for c in game_predict.call_args_list], [code] * 2)
        result = json.loads(body)
        self.assertEqual(result['placeholder'], '___')
        self.assertEqual([row['predictions'] for row in result['results']], [['self']] * 2)
        self.assertEqual([row['predictions'] for row in result['game_results']], [['for']] * 2)

    def test_real_mission_checks_do_not_require_models(self):
        headers, body = request('POST', '/check',
                                {'mission_id': 'team-total',
                                 'code': 'def team_total(scores):\n    total = 0\n    for score in scores:\n        total += score\n    return total'},
                                model_ready=False)
        self.assertIn(b'200 OK', headers)
        result = json.loads(body)
        self.assertTrue(result['passed'])
        self.assertEqual(result['passed_count'], 5)

    def test_suggestions_explain_when_models_are_missing(self):
        headers, body = request('POST', '/suggest',
                                {'mission_id': 'team-total', 'code': '___ ', 'models': ['word-6', 'ast']},
                                model_ready=False)
        self.assertIn(b'503', headers)
        self.assertIn('not trained', json.loads(body)['error'])

    def test_malformed_mission_requests(self):
        for path, data in [('/suggest', {'mission_id': 'team-total', 'code': 'no blank', 'models': ['ast', 'word-1']}),
                           ('/check', {'mission_id': 'unknown', 'code': 'return 0'}),
                           ('/check', {'mission_id': 'team-total', 'code': 2}),
                           ('/suggest', {'mission_id': 'team-total', 'code': '___ ', 'models': ['unknown', 'ast']})]:
            self.assertIn(b'400', request('POST', path, data)[0])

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
