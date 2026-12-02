"""Evaluate all 21 configurations on the same held-out identifier positions."""
import argparse
from collections import defaultdict
import csv
import hashlib
import importlib.metadata
import io
import json
import platform
import time

from .dataset import LOCK, ROOT, audit, load_lock, read_sources, sha256
from .predict import MODEL_IDS, rank
from .tokens import lex
from .train import load_models


def edit_distance(left, right):
    previous = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        current = [i]
        for j, b in enumerate(right, 1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (a != b)))
        previous = current
    return previous[-1]


def make_cases(per_project=100):
    if per_project < 1:
        raise ValueError('Cases per project must be positive')
    groups = defaultdict(list)
    for repo, path, source in read_sources('test'):
        tokens = lex(source)
        values = [t.value for t in tokens]
        for i, token in enumerate(tokens):
            if not token.identifier:
                continue
            identifier = f'{repo}/{path}:{token.offset}'
            groups[repo].append({'id': identifier, 'repository': repo, 'path': path,
                                 'offset': token.offset, 'target': token.value,
                                 '_source': source, '_values': values, '_index': i})
    cases = []
    for repo in sorted(groups):
        ordered = sorted(groups[repo], key=lambda c: sha256(c['id'].encode()))
        for item in ordered[:per_project]:
            source, values, index = item.pop('_source'), item.pop('_values'), item.pop('_index')
            item['source'], item['tokens'] = source[:item['offset']], values[:index]
            cases.append(item)
    return cases


def evaluate(per_project=100):
    bundle = load_models()
    stats = audit()
    cases = make_cases(per_project)
    if not cases:
        raise ValueError('No held-out cases')
    results_dir = ROOT / 'results'
    results_dir.mkdir(exist_ok=True)
    # Record positions and gold targets, without copying complete upstream code.
    public_cases = [{k: v for k, v in case.items() if k not in ('source', 'tokens')} for case in cases]
    cases_json = json.dumps(public_cases, indent=2) + '\n'
    (results_dir / 'cases.json').write_text(cases_json)
    rows, predictions = [], []
    for model_id in MODEL_IDS:
        start = time.perf_counter()
        correct, top3, distance, normalized, covered = 0, 0, 0, 0.0, 0
        projects = defaultdict(lambda: {'count': 0, 'correct': 0, 'edit_distance': 0})
        for case in cases:
            options = rank(bundle, model_id, case['source'], case['tokens'])
            predicted = options[0] if options else ''
            target = case['target']
            exact = int(predicted == target)
            ed = edit_distance(predicted, target)
            correct += exact
            top3 += int(target in options)
            distance += ed
            normalized += ed / max(len(predicted), len(target), 1)
            covered += int(target in bundle['candidates'])
            project = projects[case['repository']]
            project['count'] += 1
            project['correct'] += exact
            project['edit_distance'] += ed
            predictions.append({'case_id': case['id'], 'model': model_id,
                                'target': target, 'predictions': options, 'edit_distance': ed})
        elapsed = time.perf_counter() - start
        count = len(cases)
        row = {'model': model_id, 'n': None if model_id == 'ast' else int(model_id.split('-')[1]),
               'cases': count, 'correct': correct, 'accuracy': correct / count,
               'top3_accuracy': top3 / count, 'mean_edit_distance': distance / count,
               'mean_normalized_edit_distance': normalized / count,
               'candidate_coverage': covered / count,
               'macro_project_accuracy': sum(p['correct'] / p['count'] for p in projects.values()) / len(projects),
               'mean_latency_ms': elapsed * 1000 / count,
               'per_project': dict(projects)}
        rows.append(row)
        print(f'{model_id:10} accuracy={row["accuracy"]:.4f} edit={row["mean_edit_distance"]:.4f}', flush=True)
    ordered = sorted(rows, key=lambda r: (-r['accuracy'], r['mean_edit_distance'], r['model']))
    best = ordered[0]['model']
    other = next(row['model'] for row in ordered if row['model'].split('-')[0] != best.split('-')[0])
    report = {'schema_version': 1, 'lock_sha256': sha256(LOCK.read_bytes()),
              'cases_sha256': sha256(cases_json.encode()),
              'python': platform.python_version(), 'platform': platform.platform(),
              'dependencies': {p: importlib.metadata.version(p) for p in ('tree-sitter', 'tree-sitter-python')},
              'protocol': 'Deterministic SHA256-position sample; prefix-only next Python NAME prediction; '
                          'identifiers and keywords, excluding comments and strings; no partial target revealed',
              'per_project_limit': per_project, 'statistics': stats,
              'candidate_limit': bundle['candidate_limit'],
              'editor_defaults': [best, other],
              'selection_note': 'Editor defaults chosen descriptively from this test comparison. '
                                'These are not independent estimates of performance after selection.',
              'models': rows}
    (results_dir / 'evaluation.json').write_text(json.dumps(report, indent=2) + '\n')
    (results_dir / 'predictions.jsonl').write_text(''.join(json.dumps(p) + '\n' for p in predictions))
    fields = [k for k in rows[0] if k != 'per_project']
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    writer.writerows({k: row[k] for k in fields} for row in rows)
    (results_dir / 'evaluation.csv').write_text(output.getvalue())
    table = ['# Measured held-out completion results', '',
             f'{len(cases)} identifier/keyword prompts across 3 held-out projects. '
             f'Training candidate vocabulary: {len(bundle["candidates"])} identifiers. '
             f'Candidate coverage: {rows[0]["candidate_coverage"]:.1%}.', '',
             'Accuracy is exact top-1 match. Edit distance is character Levenshtein distance '
             'over the entire predicted and expected identifier. Lower distance is better.', '',
             '| Model | n | Correct / cases | Accuracy | Top 3 | Mean edit distance | Mean latency (ms) |',
             '|---|---:|---:|---:|---:|---:|---:|']
    for r in rows:
        table.append(f'| {r["model"]} | {r["n"] or "—"} | {r["correct"]} / {r["cases"]} | '
                     f'{r["accuracy"]:.2%} | {r["top3_accuracy"]:.2%} | '
                     f'{r["mean_edit_distance"]:.3f} | {r["mean_latency_ms"]:.3f} |')
    table += ['', f'Editor defaults: **{best}** and **{other}** (best other family).', '',
              report['selection_note'], '',
              'Every configuration uses the same cases. Out-of-vocabulary targets remain in '
              'the denominator. Timing includes ranking and metric bookkeeping and varies by machine. '
              'See REPORT.md for the protocol and limitations.', '']
    (results_dir / 'RESULTS.md').write_text('\n'.join(table))
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--per-project', type=int, default=100)
    evaluate(cli.parse_args().per_project)
