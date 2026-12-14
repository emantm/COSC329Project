"""Offline integration checks; enabled after downloading/training locally."""
import unittest

from copilot.dataset import CORPUS, audit, read_sources
from copilot.evaluate import make_cases
from copilot.autocomplete import suggest
from copilot.predict import MODEL_IDS, complete
from copilot.train import ARTIFACT, load_models


@unittest.skipUnless(CORPUS.exists() and ARTIFACT.exists(), 'Download and train for integration checks')
class ReproductionTests(unittest.TestCase):
    def test_real_corpus_audit_and_training_membership(self):
        stats = audit()
        self.assertEqual((stats['train']['projects'], stats['test']['projects']), (7, 3))
        bundle = load_models()
        self.assertEqual(len(bundle['training_projects']), 7)
        self.assertFalse(set(bundle['training_projects']) & {r for r, _, _ in read_sources('test')})

    def test_prompts_contain_no_future_source(self):
        sources = {(repo, path): source for repo, path, source in read_sources('test')}
        cases = make_cases(3)
        self.assertEqual(len(cases), 9)
        for case in cases:
            source = sources[case['repository'], case['path']]
            self.assertEqual(case['source'], source[:case['offset']])
            self.assertTrue(source[case['offset']:].startswith(case['target']))

    def test_every_model_completes_fragments(self):
        bundle = load_models()
        for model in MODEL_IDS:
            result = complete(bundle, model, 'def score(team):\n    ret')
            self.assertEqual(result['predictions'], ['return'])

    def test_editor_suggests_code_with_every_trained_model(self):
        bundle = load_models()
        self.assertGreater(bundle['ast'].token_examples, 0)
        for model in MODEL_IDS:
            finished = suggest(bundle, model, 'def score(team):\n    ret')
            self.assertTrue(finished['suggestions'], model)
            # 'ret' is itself a training token, so context-poor letter models may stop there.
            if not model.startswith('letter'):
                self.assertEqual(finished['suggestions'][0]['insert'], 'urn', model)
            following = suggest(bundle, model, 'class Team(')
            self.assertTrue(following['suggestions'], model)


if __name__ == '__main__':
    unittest.main()
