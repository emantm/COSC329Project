"""Evaluate all 21 configurations on held-out code.

Two protocols share the same held-out projects: the original identifier benchmark
(rank a 256-name vocabulary), and the editor benchmark (predict the next token of
any kind, and finish a name from its first two typed characters).
"""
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
from .autocomplete import Engine, cache_names, code_only, rank_next, suggest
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


def make_token_cases(per_project=100):
    """Every lexical token position (names, keywords, operators, literals) is eligible."""
    if per_project < 1:
        raise ValueError('Cases per project must be positive')
    groups = defaultdict(list)
    for repo, path, source in read_sources('test'):
        tokens = lex(source)
        for i, token in enumerate(tokens):
            if i == 0:
                continue
            identifier = f'{repo}/{path}:{token.offset}'
            groups[repo].append({'id': identifier, 'repository': repo, 'path': path,
                                 'offset': token.offset, 'target': token.value,
                                 'name': token.identifier, '_source': source,
                                 '_values': [t.value for t in tokens[:i]]})
    cases = []
    for repo in sorted(groups):
        ordered = sorted(groups[repo], key=lambda c: sha256(('token:' + c['id']).encode()))
        for item in ordered[:per_project]:
            source = item.pop('_source')
            item['source'], item['tokens'] = source[:item['offset']], item.pop('_values')
            cases.append(item)
    return cases


def evaluate_editor(bundle, per_project=100, results_dir=None):
    """Next-token accuracy over all token kinds, and two-character name completion."""
    cases = make_token_cases(per_project)
    rows = []
    for model_id in MODEL_IDS:
        start = time.perf_counter()
        top1 = top3 = model_top1 = names = names_top1 = names_typed = typed_top1 = 0
        for case in cases:
            engine = Engine(bundle, model_id)
            state = engine.context(case['source'], case['tokens'])
            target = case['target']
            # Model alone, then the editor ranking that also boosts names already in the file.
            model_top1 += int([t for t, _ in engine.next_tokens(state, case['source'], 1)][:1] == [target])
            names_before = cache_names(code_only(case['source'])[0], case['tokens'])
            options = [t for t, _, _, _ in rank_next(engine, state, case['source'], names_before, 3)]
            top1 += int(options[:1] == [target])
            top3 += int(target in options)
            if case['name']:
                names += 1
                names_top1 += int(options[:1] == [target])
                if len(target) > 2:
                    # Type the first two characters, then ask the full editor pipeline.
                    names_typed += 1
                    result = suggest(bundle, model_id, case['source'] + target[:2], k=1, max_tokens=1)
                    first = result['suggestions'][0] if result['suggestions'] else None
                    typed_top1 += int(bool(first) and result['mode'] == 'word' and first['token'] == target)
        count = len(cases)
        rows.append({'model': model_id, 'cases': count, 'model_only_accuracy': model_top1 / count,
                     'next_token_accuracy': top1 / count,
                     'next_token_top3': top3 / count, 'name_cases': names,
                     'name_accuracy': names_top1 / max(names, 1),
                     'typed_cases': names_typed, 'typed_completion_accuracy': typed_top1 / max(names_typed, 1),
                     'mean_latency_ms': (time.perf_counter() - start) * 1000 / count})
        row = rows[-1]
        print(f'{model_id:10} next={row["next_token_accuracy"]:.4f} '
              f'typed={row["typed_completion_accuracy"]:.4f}', flush=True)
    ordered = sorted(rows, key=lambda r: (-r['next_token_accuracy'], -r['typed_completion_accuracy'], r['model']))
    best = ordered[0]['model']
    other = next(r['model'] for r in ordered if r['model'].split('-')[0] != best.split('-')[0])
    public = [{k: v for k, v in case.items() if k not in ('source', 'tokens')} for case in cases]
    cases_json = json.dumps(public, indent=2) + '\n'
    report = {'schema_version': 1, 'lock_sha256': sha256(LOCK.read_bytes()),
              'cases_sha256': sha256(cases_json.encode()), 'per_project_limit': per_project,
              'protocol': 'Deterministic SHA256-position sample over all lexical tokens; prefix-only; '
                          'next-token accuracy over names, keywords, operators, brackets and literal '
                          'placeholders, for the model alone and with the editor cache of names '
                          'already written before the cursor; typed completion gives the first two '
                          'characters of names longer than two characters and runs the full editor pipeline',
              'editor_defaults': [best, other],
              'selection_note': 'Editor defaults chosen descriptively from this test comparison. '
                                'These are not independent estimates of performance after selection.',
              'models': rows}
    if results_dir is not None:
        (results_dir / 'editor_cases.json').write_text(cases_json)
        (results_dir / 'editor_evaluation.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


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
    editor = evaluate_editor(bundle, per_project, results_dir)
    first = editor['models'][0]
    table += ['# Editor autocompletion results', '',
              f'{first["cases"]} held-out positions sampled from every lexical token '
              f'({first["name_cases"]} names/keywords; the rest are operators, brackets and literals). '
              f'Typed completion gives the first two characters of {first["typed_cases"]} names '
              'longer than two characters and checks that the editor finishes the exact word.', '',
              '*Model only* ranks the model\'s own predictions. The other columns use the editor ranking, '
              'which also boosts names already written before the cursor (a cache model).', '',
              '| Model | Next token (model only) | Next token | Next token top 3 | Next name/keyword | Typed completion | Mean latency (ms) |',
              '|---|---:|---:|---:|---:|---:|---:|']
    for r in editor['models']:
        table.append(f'| {r["model"]} | {r["model_only_accuracy"]:.2%} | {r["next_token_accuracy"]:.2%} | {r["next_token_top3"]:.2%} | '
                     f'{r["name_accuracy"]:.2%} | {r["typed_completion_accuracy"]:.2%} | '
                     f'{r["mean_latency_ms"]:.3f} |')
    table += ['', f'Editor defaults: **{editor["editor_defaults"][0]}** and '
                  f'**{editor["editor_defaults"][1]}** (best other family).', '',
              editor['selection_note'], '']
    (results_dir / 'RESULTS.md').write_text('\n'.join(table))
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--per-project', type=int, default=100)
    evaluate(cli.parse_args().per_project)
