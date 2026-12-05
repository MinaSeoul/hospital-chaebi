"""Offline planning and result handling for controlled plain-language experiments."""
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import subprocess

from server.services import plain_guide as plain

VERSION = 'plain-model-comparison-v1.2'


def digest(value):
    raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False, sort_keys=True).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def git_state(root):
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=root, encoding='utf-8').strip()
    return {'head': git('rev-parse', 'HEAD'), 'dirty': bool(git('status', '--porcelain'))}


def load_cases(path, split, limit, final_test=False):
    cases = [json.loads(line) for line in Path(path).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    if len({c['case_id'] for c in cases}) != len(cases):
        raise ValueError('Duplicate case_id in dataset.')
    chosen = [c for c in cases if c.get('split') == split][:limit]
    if not chosen:
        raise ValueError('No matching cases.')
    for c in chosen:
        if c.get('contains_personal_data') is not False:
            raise ValueError('Each case must explicitly declare contains_personal_data=false.')
        if split == 'test' and (not final_test or c.get('reviewed') is not True or not c.get('reviewer')):
            raise ValueError('TEST requires --final-test and reviewer-confirmed source cases.')
        ids = [i['id'] for i in c['items']]
        if len(set(ids)) != len(ids):
            raise ValueError('Duplicate item id.')
        plain.validate_request(as_items(c))
    return chosen


def as_items(case):
    return [plain.GuideItem(i['id'], i['category'], i['text'], i.get('condition'), tuple(i.get('protected_terms', [])))
            for i in case['items']]


def payload(case):
    return {'items': [{'id': i.id, 'category': i.category, 'text': i.text, 'condition': i.condition,
                       'protected_terms': list(i.protected_terms)} for i in as_items(case)]}


def validate_config(config):
    if not isinstance(config.get('models'), list) or not config['models']:
        raise ValueError('models must be a nonempty list.')
    names = [m['deployment'] for m in config['models']]
    if len(set(names)) != len(names) or any(not isinstance(n, str) or not n.strip() for n in names):
        raise ValueError('Unique nonempty deployment names required.')
    for model in config['models']:
        for field in ['input_usd_per_million', 'cached_input_usd_per_million', 'output_usd_per_million']:
            value = model[field]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError('Invalid rate: '+field)
        if model['cached_input_usd_per_million'] > model['input_usd_per_million']:
            raise ValueError('Cached input rate must not exceed input rate.')
        if not model.get('rate_source'):
            raise ValueError('Record rate source and verification status.')


def upper_allowance(model, input_allowance, output_cap):
    return (input_allowance * model['input_usd_per_million'] + output_cap * model['output_usd_per_million']) / 1_000_000


def estimate_usage_cost(usage, model):
    # Completion tokens already include reported reasoning tokens. Do not add reasoning again.
    if not usage or not isinstance(usage.get('prompt_tokens'), int) or not isinstance(usage.get('completion_tokens'), int):
        return None
    prompt, output = usage['prompt_tokens'], usage['completion_tokens']
    cached = (usage.get('prompt_tokens_details') or {}).get('cached_tokens', 0) or 0
    if min(prompt, output, cached) < 0 or cached > prompt:
        return None
    return ((prompt-cached)*model['input_usd_per_million'] + cached*model['cached_input_usd_per_million']
            + output*model['output_usd_per_million']) / 1_000_000


def make_schedule(cases, models, repetitions, seed):
    rng = random.Random(seed)
    jobs = []
    for repetition in range(1, repetitions+1):
        order = list(cases)
        rng.shuffle(order)
        for case in order:
            candidates = list(models)
            rng.shuffle(candidates)
            jobs.extend({'case_id': case['case_id'], 'deployment': m['deployment'], 'repetition': repetition}
                        for m in candidates)
    return jobs


def assess_output(case, content, finish_reason, refusal=None):
    if finish_reason != 'stop' or refusal:
        return {'status': 'incomplete_response', 'items': []}
    try:
        obj = json.loads(content)
        if not isinstance(obj, dict) or set(obj) != {'items'} or not isinstance(obj['items'], list):
            raise ValueError()
        expected = {i.id: i for i in as_items(case)}
        rows = obj['items']
        if any(not isinstance(r, dict) or set(r) != {'id', 'plain_text'} or not isinstance(r['id'], str)
               or not (r['plain_text'] is None or isinstance(r['plain_text'], str)) for r in rows):
            raise ValueError()
        if len(rows) != len(expected) or {r['id'] for r in rows} != set(expected):
            raise ValueError()
        answers = {r['id']: r['plain_text'] for r in rows}
        items = []
        for item in as_items(case):
            answer = answers[item.id]
            answer = answer.strip() if isinstance(answer, str) and answer.strip() else None
            reason = plain.validate(item, answer) if answer else 'model_declined'
            items.append({'id': item.id, 'raw_plain_text': answer, 'validation_reason': reason,
                          'accepted_plain_text': answer if reason is None else None,
                          'display_text': answer if reason is None else item.text,
                          'uses_original_fallback': reason is not None})
        return {'status': 'completed', 'items': items}
    except (ValueError, TypeError, KeyError):
        return {'status': 'invalid_response', 'items': []}


REVIEW_FIELDS = ['blind_id', 'source_text', 'condition', 'protected_terms', 'candidate_text',
                 'critical_error', 'meaning_preserved', 'readability_1_to_5', 'reviewer', 'notes']


def export_reviews(out, cases, records, seed):
    inputs = {c['case_id']: {i['id']: i for i in c['items']} for c in cases}
    rows, mapping = [], {}
    import uuid
    for r in records:
        for item in r.get('assessment', {}).get('items', []):
            bid = uuid.uuid4().hex[:16]
            source = inputs[r['case_id']][item['id']]
            rows.append({'blind_id':bid, 'source_text':source['text'], 'condition':source.get('condition') or '',
                         'protected_terms':' | '.join(source.get('protected_terms', [])),
                         'candidate_text':item['raw_plain_text'] if item['raw_plain_text'] is not None else '[no explanation returned]'})
            mapping[bid] = {'call_id':r['call_id'], 'deployment':r['deployment'], 'case_id':r['case_id'],
                            'item_id':item['id'], 'has_output':bool(item['raw_plain_text'])}
    random.Random(seed).shuffle(rows)
    # Never overwrite completed human judgments.
    with (Path(out)/'human-review.csv').open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=REVIEW_FIELDS)
        writer.writeheader(); writer.writerows(rows)
    write_json(Path(out)/'review-map.json', mapping)
