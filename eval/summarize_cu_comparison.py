"""Rebuild CU validation output and usage totals without network calls."""
import argparse
import hashlib
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.cu_adapter import adapt
from eval.cu_client import write_json
from eval.evalrun.convert import raw_to_plan
from server.services.plan_builder import build_plan


def reviews(plan):
    rows = []
    for event in plan.get('events', []):
        for name, field in event.get('fields', {}).items():
            if field.get('needs_review'):
                rows.append({'kind': name, 'value': field.get('value'), 'reason': field.get('review_reason')})
        for item in event.get('times', []):
            if item.get('needs_review'):
                rows.append({'kind': item['kind'], 'value': item.get('start'), 'reason': item.get('review_reason')})
    for item in plan.get('instructions', []):
        if item.get('needs_review'):
            rows.append({'kind': 'instruction', 'value': item.get('text'),
                         'reason': item.get('review_reason'), 'details': item.get('review_details')})
    return rows


def brief(plan):
    return {'events': [{'id': e['event_id'], 'kind': e['kind'],
                        'fields': {k: f.get('value') for k, f in e['fields'].items()},
                        'times': [{k: t.get(k) for k in ('kind', 'start', 'end', 'needs_review')}
                                  for t in e['times']]} for e in plan['events']],
            'instructions': [{k: i.get(k) for k in ('text', 'condition', 'applies_to', 'needs_review')}
                             for i in plan['instructions']],
            'reviews': reviews(plan)}


def current_cost(usage):
    # Global Standard short-context list prices; no cache discount, DI S0 reference rate.
    return (usage.get('prompt_tokens', 0) * 2 + usage.get('completion_tokens', 0) * 10) / 1_000_000 + 0.01


def cu_cost(usage):
    tokens = usage.get('tokens', {})
    inp, cached, out = [tokens.get('gpt-5-' + key, 0) for key in ('input', 'cached-input', 'output')]
    base = usage.get('documentPagesStandard', 0) * 0.005 + usage.get('contextualizationTokens', 0) * 0.000001
    # Keep both interpretations until cached-input accounting is reconciled with Azure billing.
    low = (max(0, inp - cached) * 1.25 + cached * 0.125 + out * 10) / 1_000_000 + base
    high = ((inp + cached) * 1.25 + out * 10) / 1_000_000 + base
    return {'usd_low': low, 'usd_conservative': high}


def summarize(current_dir, cu_dir, setup_dir, output, *, current_fallback=None, target_documents=20):
    records = []
    for cu_path in sorted(cu_dir.glob('DUM*/result.json')):
        doc = cu_path.parent.name
        cu = json.loads(cu_path.read_text(encoding='utf-8'))
        current_path = current_dir / doc / 'result.json'
        if not current_path.exists() and current_fallback:
            current_path = current_fallback / doc / 'result.json'
        current = json.loads(current_path.read_text(encoding='utf-8'))
        if cu['identity']['image_sha256'] != current['identity']['image_sha256']:
            raise ValueError(f'{doc}: 비교 이미지가 다릅니다.')
        result, metadata = adapt(cu['response'], doc)
        converted = raw_to_plan(result.output, doc)
        validated = build_plan(f'eval-{doc}', [result], [1], [[f'{doc}_p01']]).model_dump(mode='json', exclude_unset=True)
        write_json(cu_path.parent / 'adapted.json', result.output)
        write_json(cu_path.parent / 'grounding.json', metadata)
        write_json(cu_path.parent / 'B0.json', converted)
        write_json(cu_path.parent / 'B.json', validated)
        current_plan = json.loads((current_path.parent / 'B.json').read_text(encoding='utf-8'))
        current_usage = current['record']['usage']
        cu_usage = cu['response'].get('usage', {})
        records.append({'document_id': doc, 'image_sha256': cu['identity']['image_sha256'],
                        'current_result_path': str(current_path), 'cu_result_path': str(cu_path),
                        'cu_provider': cu['identity']['provider'],
                        'current': {'seconds': current['elapsed_seconds'], 'usage': current_usage,
                                    'usd_conservative': current_cost(current_usage), **brief(current_plan)},
                        'cu': {'seconds': cu['elapsed_seconds'], 'usage': cu_usage,
                               **cu_cost(cu_usage), **brief(validated)}})
    if not records:
        raise ValueError('완료된 비교 결과가 없습니다.')
    totals = {}
    for provider in ('current', 'cu'):
        items = [r[provider] for r in records]
        usage = Counter()
        for item in items:
            source = item['usage'] if provider == 'current' else item['usage'].get('tokens', {})
            usage.update({k: v for k, v in source.items() if isinstance(v, (int, float))})
        totals[provider] = {
            'documents': len(items), 'usage': dict(usage),
            'seconds_mean': statistics.mean(i['seconds'] for i in items),
            'seconds_range': [min(i['seconds'] for i in items), max(i['seconds'] for i in items)],
            'usd_conservative': sum(i['usd_conservative'] for i in items),
            'review_items': sum(len(i['reviews']) for i in items)}
        if provider == 'cu':
            totals[provider]['usd_low'] = sum(i['usd_low'] for i in items)
    setup = [json.loads(p.read_text(encoding='utf-8')) for p in setup_dir.glob('DUM*/result.json')]
    setup_cost = sum(cu_cost(r['response'].get('usage', {}))['usd_conservative'] for r in setup)
    total_high = sum(t['usd_conservative'] for t in totals.values())
    report = {'date': '2026-12-01', 'scope': 'DEV pilot; not a held-out accuracy benchmark',
              'adapter_sha256': hashlib.sha256(Path(__file__).with_name('cu_adapter.py').read_bytes()).hexdigest(),
              'cost_basis': 'USD list-price estimate, not invoice. Global Standard; current cache discount excluded; DI S0. CU high counts all reported input and cached input at full input rate.',
              'totals': totals, 'setup_cu_calls': len(setup), 'setup_usd_conservative': setup_cost,
              'all_runs_usd_conservative': total_high + setup_cost,
              'projection': {'target_documents': target_documents,
                             'remaining_documents': max(0, target_documents - len(records)),
                             'remaining_usd_conservative': total_high / len(records) * max(0, target_documents - len(records)),
                             'target_usd_conservative': total_high / len(records) * target_documents},
              'documents': records}
    write_json(output, report)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--current', type=Path, default=Path('data/cu-comparison/pilot/current'))
    parser.add_argument('--cu', type=Path, default=Path('data/cu-comparison/pilot-native/cu'))
    parser.add_argument('--current-fallback', type=Path, help='동일 이미지의 기존 기준 결과를 재사용할 폴더')
    parser.add_argument('--setup', type=Path, default=Path('data/cu-comparison/pilot/cu'))
    parser.add_argument('--out', type=Path, default=Path('data/cu-comparison/summary.json'))
    parser.add_argument('--target-documents', type=int, default=20)
    args = parser.parse_args()
    if args.target_documents < 1:
        parser.error('--target-documents는 1 이상이어야 합니다.')
    result = summarize(args.current, args.cu, args.setup, args.out,
                       current_fallback=args.current_fallback, target_documents=args.target_documents)
    print(json.dumps({k: v for k, v in result.items() if k != 'documents'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
