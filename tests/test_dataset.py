import json
from pathlib import Path
import tempfile
import unittest

from copilot.dataset import LOCK, audit, load_lock, sha256, verified_bytes


class DatasetTests(unittest.TestCase):
    def test_exactly_ten_projects_and_seven_three_split(self):
        lock = load_lock()
        projects = lock['projects']
        self.assertEqual(len(projects), 10)
        self.assertEqual(len({p['repository'] for p in projects}), 10)
        self.assertEqual(sum(p['split'] == 'train' for p in projects), 7)
        self.assertEqual(sum(p['split'] == 'test' for p in projects), 3)
        for project in projects:
            self.assertEqual(len(project['revision']), 40)
            self.assertTrue(project['licenses'])
            self.assertTrue(project['files'])
            for file in project['files']:
                self.assertIn(project['revision'], file['url'])

    def test_corrupted_download_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'source.py'
            path.write_bytes(b'altered')
            with self.assertRaisesRegex(ValueError, 'Checksum mismatch'):
                verified_bytes(path, sha256(b'original'))

    def test_unsafe_lock_paths_are_rejected(self):
        lock = load_lock()
        lock['projects'][0]['files'][0]['path'] = '../outside.py'
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'lock.json'
            path.write_text(json.dumps(lock))
            with self.assertRaisesRegex(ValueError, 'Unsafe'):
                load_lock(path)

    def test_audit_rejects_cross_split_duplicate(self):
        raw = b'team_score = 1\n'
        import hashlib
        file = {'path': 'score.py', 'sha256': sha256(raw),
                'git_blob_sha': hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()}
        projects = [{'repository': name, 'split': split, 'licenses': [], 'files': [file]}
                    for name, split in [('one/train', 'train'), ('two/test', 'test')]]
        with tempfile.TemporaryDirectory() as temp:
            corpus = Path(temp)
            for project in projects:
                folder = corpus / project['repository'].replace('/', '__')
                folder.mkdir()
                (folder / 'score.py').write_bytes(raw)
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                audit({'projects': projects}, corpus)


if __name__ == '__main__':
    unittest.main()
