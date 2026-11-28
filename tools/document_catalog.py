"""문서 대장 생성, OCR·Vision 실행, 저장된 목록 검색."""
import argparse
import asyncio
import base64
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
import time
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
from PIL import Image
from tools.catalog_schema import DocumentDescription, SYSTEM_PROMPT

DEFAULT_SOURCE = ROOT / 'data/device-batch/drive-20261123/upload-ready/02_자동가림결과(신)_업로드용'
DEFAULT_OUT = ROOT / 'data/document-catalog/drive-20261123'
DEFAULT_SPLITS = ROOT / 'data/custom-model-prep/reservation-v1/dataset-manifest.csv'
FEATURE_NAMES = {'table': '표', 'handwriting': '손글씨', 'checkboxes': '체크박스', 'circling': '동그라미 표시',
                 'highlight': '형광펜', 'strikethrough': '취소선', 'stamp': '도장', 'qr': 'QR',
                 'barcode': '바코드', 'masks': '가림'}
_LEDGER_LOCK = threading.Lock()
_VISION_LOCK = threading.Lock()
_VISION_NEXT_START = 0.0


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def fingerprint(value):
    return digest(json.dumps(value, sort_keys=True, ensure_ascii=False).encode())


def relative(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def now():
    return datetime.now(timezone.utc).isoformat()


def inventory(source, split_path):
    splits = {r['file']: r for r in csv.DictReader(split_path.open(encoding='utf-8-sig'))}
    overrides = {}
    for metadata in (source.parent / '수동가림_교체용').rglob('*.json'):
        info = read(metadata)
        candidates = [p for p in metadata.parent.glob(metadata.stem + '.*') if p.suffix.lower() in {'.png', '.jpg', '.jpeg'}]
        if len(candidates) == 1:
            overrides[info['id']] = (candidates[0], info)
    rows = []
    for image in sorted(source.rglob('*.jpg')):
        original = read(image.with_suffix('.json'))
        identifier = original['id']
        selected, info = overrides.get(identifier, (image, original))
        sha = digest(selected.read_bytes())
        if sha != info['output']['sha256']:
            raise ValueError(f'Image checksum mismatch: {relative(selected)}')
        key = image.relative_to(source).as_posix()
        split = splits.get(key, {})
        with Image.open(selected) as im:
            width, height = im.size
        rows.append({
            'id': identifier, 'file': key, 'folder_hospital': key.split('/')[0],
            'image_path': relative(selected), 'image_sha256': sha,
            'image_size': {'width': width, 'height': height},
            'original_path': info['source']['path'], 'source_drive_id': info['source'].get('drive_file_id'),
            'source_drive_url': info['source'].get('drive_url'), 'source_sha256': info['source'].get('sha256'),
            'source_kind': split.get('source_kind', 'unknown'), 'creator': None,
            'group_id': split.get('group_id'), 'lineage_status': split.get('lineage_review', 'unknown'),
            'split': {'value': split.get('split', 'unassigned'), 'status': split.get('split_status', 'unknown'),
                      'source': relative(split_path)},
            'preprocessing': info['processing'], 'redaction_review': info.get('review_status', 'unreviewed'),
            'manual_replacement': identifier in overrides,
            'source_metadata': relative(selected.with_suffix('.json')),
        })
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Duplicate document IDs')
    return rows


def version_dir(output, item):
    return output / 'documents' / item['id'] / item['image_sha256'][:16]


def ledger(output, entry):
    with _LEDGER_LOCK:
        with (output / 'usage.jsonl').open('a', encoding='utf-8') as file:
            file.write(json.dumps({'at': now(), **entry}, ensure_ascii=False) + '\n')


def wait_for_vision():
    global _VISION_NEXT_START
    while True:
        with _VISION_LOCK:
            delay = _VISION_NEXT_START - time.monotonic()
            if delay <= 0:
                _VISION_NEXT_START = time.monotonic() + 3
                return
        time.sleep(min(delay, 5))


def postpone_vision(seconds):
    global _VISION_NEXT_START
    with _VISION_LOCK:
        _VISION_NEXT_START = max(_VISION_NEXT_START, time.monotonic() + seconds)


def retry_delay(error):
    headers = getattr(getattr(error, 'response', None), 'headers', {})
    for key, multiplier in [('retry-after-ms', .001), ('retry-after', 1)]:
        try:
            return max(15, min(300, float(headers[key]) * multiplier))
        except (KeyError, TypeError, ValueError):
            pass
    return 60


def call_with_throttle_retry(output, item, ocr, client):
    for attempt in range(8):
        wait_for_vision()
        try:
            return call_vision(item, ocr, client)
        except Exception as error:
            if getattr(error, 'status_code', None) != 429 or attempt == 7:
                raise
            delay = retry_delay(error)
            ledger(output, {'id': item['id'], 'stage': 'vision', 'status': 'throttled',
                            'http_status': 429, 'retry_after_seconds': delay})
            postpone_vision(delay)


def evidence_text(ocr):
    refs = {}
    lines = []
    for number, item in enumerate(ocr.get('evidence', []), 1):
        short = f'E{number}'
        refs[short] = item
        lines.append({'id': short, 'kind': item.get('kind'), 'text': item.get('text', ''),
                      'bbox': item.get('bbox'), 'state': item.get('state')})
    return lines, refs


def evidence_payload(ocr):
    lines, _ = evidence_text(ocr)
    expanded = json.dumps(lines, ensure_ascii=False)
    if len(expanded) <= 35000:
        return 'OCR evidence:\n' + expanded, None
    compact = '\n'.join(
        f"{item['id']}|{item['kind']}|{json.dumps(item['text'], ensure_ascii=False)}"
        + (f"|{item['state']}" if item['state'] is not None else '')
        for item in lines
    )
    return 'OCR evidence (ID|kind|JSON text|optional selection state):\n' + compact, 'compact-lines-v1'


def validate_references(description, references):
    issues = []
    for section in ['sections', 'appointments', 'other_time_mentions']:
        for number, value in enumerate(description.get(section, [])):
            for ref in value['evidence_ids']:
                if ref not in references:
                    issues.append(f'{section}[{number}]: unknown evidence {ref}')
    return issues


def load_review(directory, vision_key, image_hash):
    path = directory / 'review.json'
    if not path.exists():
        return {'status': 'not_reviewed', 'notes': []}
    review = read(path)
    if review.get('vision_config_hash') != vision_key or review.get('image_sha256') != image_hash:
        return {'status': 'stale_review', 'notes': ['기존 검수는 다른 이미지 또는 분석 설정에 대한 기록이다.']}
    return review


def call_vision(item, ocr, client):
    from server.services.vision import deployment_name
    lines, refs = evidence_text(ocr)
    payload, _ = evidence_payload(ocr)
    image = ROOT / item['image_path']
    mime = 'image/png' if image.suffix.lower() == '.png' else 'image/jpeg'
    started = time.perf_counter()
    response = client.chat.completions.create(
        model=deployment_name(), max_completion_tokens=6000,
        messages=[{'role': 'system', 'content': SYSTEM_PROMPT}, {'role': 'user', 'content': [
            {'type': 'text', 'text': payload},
            {'type': 'image_url', 'image_url': {
                'url': f'data:{mime};base64,' + base64.b64encode(image.read_bytes()).decode(), 'detail': 'high'}},
        ]}],
        response_format={'type': 'json_schema', 'json_schema': {
            'name': 'document_catalog', 'strict': True, 'schema': DocumentDescription.model_json_schema()}},
    )
    saved = response.model_dump(mode='json')
    saved['elapsed_seconds'] = round(time.perf_counter() - started, 3)
    return saved, refs


def analyze(output, item, client, cached_only=False):
    from server.services.document_intelligence import analyze_layout
    from server.services.layout_ocr import prepare_layout_input
    from server.services.vision import deployment_name
    directory = version_dir(output, item)
    directory.mkdir(parents=True, exist_ok=True)
    ocr_key = fingerprint({'image': item['image_sha256'], 'model': 'prebuilt-layout',
                           'api': '2024-11-30', 'endpoint': digest(os.environ['DI_ENDPOINT'].encode())})
    raw_path = directory / f'layout-{ocr_key[:16]}.json'
    marker = directory / f'layout-{ocr_key[:16]}.pending.json'
    if not raw_path.exists():
        if cached_only:
            raise RuntimeError('Cached Layout response is unavailable')
        if marker.exists():
            raise RuntimeError('Unresolved Layout attempt; inspect pending record before repeating')
        save(marker, {'at': now(), 'id': item['id'], 'status': 'request_started'})
        ledger(output, {'id': item['id'], 'stage': 'layout', 'status': 'started', 'pages_requested': 1})
        started = time.perf_counter()
        raw = asyncio.run(analyze_layout((ROOT / item['image_path']).read_bytes()))
        save(raw_path, raw)
        ledger(output, {'id': item['id'], 'stage': 'layout', 'status': 'completed',
                        'pages': len(raw.get('pages', [])), 'seconds': round(time.perf_counter() - started, 3)})
        marker.unlink()
    raw = read(raw_path)
    ocr = prepare_layout_input(raw, document_id=item['id'], image_ref=item['image_path'])
    save(directory / 'ocr-input.json', ocr)
    (directory / 'ocr.txt').write_text(raw.get('content', ''), encoding='utf-8')
    vision_config = {'ocr': fingerprint(raw), 'image': item['image_sha256'],
                     'schema': DocumentDescription.model_json_schema(), 'prompt': SYSTEM_PROMPT,
                     'deployment': deployment_name(), 'detail': 'high', 'max_completion_tokens': 6000,
                     'endpoint': digest(os.environ['AZURE_OPENAI_ENDPOINT'].encode())}
    _, encoding = evidence_payload(ocr)
    if encoding:
        vision_config['evidence_encoding'] = encoding
    vision_key = fingerprint(vision_config)
    save(directory / f'config-{vision_key[:16]}.json', vision_config)
    response_path = directory / f'vision-{vision_key[:16]}.json'
    marker = directory / f'vision-{vision_key[:16]}.pending.json'
    lines, refs = evidence_text(ocr)
    if not response_path.exists():
        if cached_only:
            raise RuntimeError('Cached Vision response is unavailable')
        if marker.exists():
            raise RuntimeError('Unresolved Vision attempt; inspect pending record before repeating')
        save(marker, {'at': now(), 'id': item['id'], 'status': 'request_started'})
        ledger(output, {'id': item['id'], 'stage': 'vision', 'status': 'started'})
        response, refs = call_with_throttle_retry(output, item, ocr, client)
        save(response_path, response)
        ledger(output, {'id': item['id'], 'stage': 'vision', 'status': 'completed',
                        'usage': response.get('usage'), 'model': response.get('model'),
                        'seconds': response['elapsed_seconds']})
        marker.unlink()
    response = read(response_path)
    choice = response['choices'][0]
    if choice['finish_reason'] != 'stop' or choice['message'].get('refusal'):
        raise ValueError('Incomplete or refused catalog response; raw response retained')
    description = DocumentDescription.model_validate_json(choice['message']['content']).model_dump()
    reference_issues = validate_references(description, refs)
    save(directory / 'evidence-map.json', refs)
    review = load_review(directory, vision_key, item['image_sha256'])
    record = {'schema_version': 'catalog-1.0', 'source': item, 'description': description,
              'generated_at': response.get('created'), 'review': review,
              'reference_issues': reference_issues, 'ground_truth': False,
              'artifacts': {'layout_raw': relative(raw_path), 'ocr_text': relative(directory / 'ocr.txt'),
                            'ocr_input': relative(directory / 'ocr-input.json'),
                            'vision_response': relative(response_path),
                            'evidence_map': relative(directory / 'evidence-map.json')},
              'analysis': {'vision_config_hash': vision_key, 'ocr_config_hash': ocr_key,
                           'model': response.get('model'), 'deployment': deployment_name(),
                           'usage': response.get('usage'), 'status': 'needs_review'}}
    save(directory / 'detail.json', record)
    write_detail(directory, record)
    (directory / 'failure.json').unlink(missing_ok=True)
    return record


def write_detail(directory, record):
    item, d = record['source'], record['description']
    def link(path):
        return quote(os.path.relpath(ROOT / path, directory).replace('\\', '/'), safe='/.-_')
    lines = [f"# {item['file']}", '', f"- ID: `{item['id']}`", f"- 검수: {record['review']['status']}; 정답 라벨 아님",
             f"- 이미지: [열기]({link(item['image_path'])})", f"- OCR 전문: [열기]({link(record['artifacts']['ocr_text'])})",
             f"- 출처 폴더: {item['folder_hospital']}; 문서 표기: {d['hospital_text'] or '확인 불가'}",
             f"- 데이터 배정: {item['split']['value']} ({item['split']['status']})", '', d['summary'], '',
             '## 내용 구성', '']
    lines += [f"- {s['heading']}: {s['description']} ({', '.join(s['evidence_ids']) or '이미지 관찰'})" for s in d['sections']]
    lines += ['', '## 예약 항목', '', f"예약 날짜 상태: {d['date_state']}"]
    for event in d['appointments']:
        lines += [f"- {event['label']}: 날짜 {event['date_text'] or '미상'}, 시각 {event['time_text'] or '미상'}, 장소 {event['location_text'] or '미상'}",
                  f"  - 근거: {', '.join(event['evidence_ids']) or '이미지 관찰'}; 불확실: {'; '.join(event['uncertainties']) or '기록 없음'}"]
    if not d['appointments']:
        lines += ['- 예약 항목 없음']
    lines += ['', '## 그 밖의 시각·준비사항', '']
    lines += [f"- {t['role']}: {t['text']}" for t in d['other_time_mentions']]
    lines += [f'- {t}' for t in d['instruction_topics']]
    lines += ['', '## 시각적 특징과 품질', '', f"판독 상태: {d['quality']['readability']}"]
    for key, value in {**d['features'], **{k: v for k, v in d['quality'].items() if isinstance(v, dict)}}.items():
        lines += [f"- {key}: {value['state']} — {value['description']} ({value['region'] or '위치 없음'})"]
    lines += ['', '## 미확인·활용 후보', '']
    lines += [f'- {v}' for v in d['unresolved']]
    lines += [f"- {v['tag']}: {v['reason']}" for v in d['suggested_uses']]
    lines += ['', '## 검수 기록', ''] + [f'- {v}' for v in record['review']['notes']]
    (directory / 'detail.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def build_index(output, items):
    rows = []
    for item in items:
        directory = version_dir(output, item)
        path = directory / 'detail.json'
        record = read(path) if path.exists() else None
        failure = read(directory / 'failure.json') if (directory / 'failure.json').exists() else None
        d = record['description'] if record else {}
        row = {'id': item['id'], 'file': item['file'], 'source_hospital': item['folder_hospital'],
               'status': 'analyzed' if record else 'failed' if failure else 'not_analyzed', 'group_id': item['group_id'],
               'split': item['split']['value'], 'split_status': item['split']['status'],
               'image_sha256': item['image_sha256'], 'image_path': item['image_path'],
               'title': d.get('title'), 'hospital_text': d.get('hospital_text'),
               'document_types': d.get('document_types', []), 'summary': d.get('summary'),
               'appointment_count': len(d['appointments']) if record else None, 'date_state': d.get('date_state'),
               'features': {k: v['state'] for k, v in d.get('features', {}).items()},
               'visible_features': [FEATURE_NAMES[k] for k, v in d.get('features', {}).items() if v['state'] == 'present'],
               'readability': d.get('quality', {}).get('readability'),
               'quality_flags': {k: v['state'] for k, v in d.get('quality', {}).items() if isinstance(v, dict)},
               'instruction_topics': d.get('instruction_topics', []),
               'tags': [v['tag'] for v in d.get('suggested_uses', [])],
               'unresolved_count': len(d.get('unresolved', [])) if record else None,
               'review_status': record['review']['status'] if record else 'not_reviewed',
               'failure': failure,
               'detail_path': relative(directory / 'detail.md') if record else None}
        rows.append(row)
    (output / 'index.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
    def safe(value):
        return str(value or '').replace('|', '\\|').replace('\n', ' ')
    md = ['# 더미 문서 목록', '', f"등록 {len(rows)}장 / 분석 {sum(r['status'] == 'analyzed' for r in rows)}장. 자동 분석과 정답 라벨은 별도.", '',
          '| 문서 | 분석 | 유형·일정 | 특징 | 요약 |', '| --- | --- | --- | --- | --- |']
    for row in rows:
        title = safe(row['file'])
        if row['detail_path']:
            target = quote(os.path.relpath(ROOT / row['detail_path'], output).replace('\\', '/'), safe='/.-_')
            title = f'[{title}]({target})'
        features = ', '.join(row['visible_features'])
        md.append(f"| {title} | {row['status']} | {safe(', '.join(row['document_types']))} / {row['appointment_count'] if row['appointment_count'] is not None else '미확인'} | {features} | {safe(row['summary'])} |")
    (output / 'catalog.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    return rows


def report_cost(output, items, layout_price=10.0, input_price=2.0, output_price=10.0, exchange_rate=1400.0):
    entries = [json.loads(line) for line in (output / 'usage.jsonl').read_text(encoding='utf-8').splitlines() if line]
    recovery_path = output / 'request-recovery.json'
    if not recovery_path.exists():
        recovery_path = output / 'rate-limit-recovery.json'
    unknown_usage = read(recovery_path)['unknown_usage_requests'] if recovery_path.exists() else 0
    pages = sum(e.get('pages', 0) for e in entries if e['stage'] == 'layout' and e['status'] == 'completed')
    completions = [e for e in entries if e['stage'] == 'vision' and e['status'] == 'completed']
    def token_cost(usage):
        return (usage.get('prompt_tokens', 0) * input_price + usage.get('completion_tokens', 0) * output_price) / 1_000_000
    sample_rows = []
    for item in items:
        detail_path = version_dir(output, item) / 'detail.json'
        if detail_path.exists():
            detail = read(detail_path)
            usage = detail['analysis']['usage']
            sample_rows.append({'id': item['id'], 'file': item['file'],
                                'prompt_tokens': usage['prompt_tokens'], 'completion_tokens': usage['completion_tokens'],
                                'vision_usd': token_cost(usage), 'combined_usd': token_cost(usage) + layout_price / 1000})
    if not sample_rows:
        raise ValueError('No completed sample')
    average = sum(r['combined_usd'] for r in sample_rows) / len(sample_rows)
    spent = pages / 1000 * layout_price + sum(token_cost(e['usage']) for e in completions)
    remaining = len(items) - len(sample_rows)
    result = {
        'basis': 'Estimated charges using measured token/page usage; not an invoice',
        'rates': {'layout_usd_per_1000_pages': layout_price, 'input_usd_per_million_tokens': input_price,
                  'output_usd_per_million_tokens': output_price, 'krw_per_usd': exchange_rate,
                  'status': 'assumed_rates_not_verified_against_subscription', 'tax_included': False,
                  'f0_allowance_applied': False, 'cached_token_discount_applied': False},
        'calls': {'layout_pages_completed': pages, 'vision_completed': len(completions),
                  'failed_pipeline_attempts': sum(e['status'] == 'failed' for e in entries),
                  'interrupted_with_unknown_usage': unknown_usage,
                  'pending_files': len(list((output / 'documents').rglob('*.pending.json')))},
        'actual_usage': {'prompt_tokens': sum(e['usage'].get('prompt_tokens', 0) for e in completions),
                         'completion_tokens': sum(e['usage'].get('completion_tokens', 0) for e in completions)},
        'sample': sample_rows, 'sample_count': len(sample_rows), 'dataset_count': len(items), 'remaining_count': remaining,
        'spent_estimate_usd': spent, 'spent_estimate_krw': spent * exchange_rate,
        'remaining_estimate_usd': remaining * average, 'remaining_estimate_krw': remaining * average * exchange_rate,
        'full_single_pass_estimate_krw': len(items) * average * exchange_rate,
        'completion_total_including_pilot_revisions_krw': (spent + remaining * average) * exchange_rate,
        'remaining_range_by_observed_min_max_krw': [remaining * min(r['combined_usd'] for r in sample_rows) * exchange_rate,
                                                  remaining * max(r['combined_usd'] for r in sample_rows) * exchange_rate],
        'limitations': ['Projection uses the completed documents; it is not a confidence interval',
                       'Document length, retries and model price changes affect the estimate',
                       'Failed or timed-out requests may be billable even without returned usage'],
    }
    save(output / 'cost-estimate.json', result)
    return result


def search_rows(rows, query='', min_appointments=None, feature=None, date_state=None):
    return [r for r in rows
            if query.casefold() in json.dumps(r, ensure_ascii=False).casefold()
            and (min_appointments is None or (r['appointment_count'] is not None and r['appointment_count'] >= min_appointments))
            and (feature is None or r['features'].get(feature) == 'present')
            and (date_state is None or r['date_state'] == date_state)]


def check_selection(items, ids, include_validation=False):
    if len(set(ids)) != len(ids) or not set(ids) <= {i['id'] for i in items}:
        raise ValueError('Invalid or duplicate selection IDs')
    allowed = {'train', 'hold', 'dev'} | ({'validation'} if include_validation else set())
    selected = [i for i in items if i['id'] in ids]
    for item in selected:
        if item.get('source_kind') != 'team_dummy' or item['split']['value'] not in allowed:
            raise ValueError('Only approved dummy inventory splits can be analyzed; final TEST is excluded')
        if digest((ROOT / item['image_path']).read_bytes()) != item['image_sha256']:
            raise ValueError('Image changed; refresh inventory before analysis')
    return selected


def analyze_batch(output, selected, client, items, workers=1, cached_only=False):
    failures = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        pending = {executor.submit(analyze, output, item, client, cached_only): item for item in selected}
        for number, future in enumerate(as_completed(pending), 1):
            item = pending[future]
            try:
                record = future.result()
                print(json.dumps({'done': number, 'total': len(selected), 'id': item['id'], 'file': item['file'],
                                  'prompt_tokens': record['analysis']['usage']['prompt_tokens'],
                                  'completion_tokens': record['analysis']['usage']['completion_tokens'],
                                  'reference_issues': record['reference_issues']}, ensure_ascii=False), flush=True)
            except Exception as exc:
                failure = {'at': now(), 'id': item['id'], 'stage': 'pipeline', 'status': 'failed',
                           'error_type': type(exc).__name__, 'http_status': getattr(exc, 'status_code', None)}
                ledger(output, failure)
                save(version_dir(output, item) / 'failure.json', failure)
                failures.append(failure)
                print(json.dumps(failure), flush=True)
            build_index(output, items)
    save(output / 'last-batch.json', {'finished_at': now(), 'selected_count': len(selected), 'failures': failures})
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['inventory', 'analyze', 'index', 'search', 'cost'])
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--splits', type=Path, default=DEFAULT_SPLITS)
    parser.add_argument('--selection', type=Path)
    parser.add_argument('--cached-only', action='store_true')
    parser.add_argument('--workers', type=int, choices=[1, 2], default=1)
    parser.add_argument('--include-validation', action='store_true', help='목록화에 한해 검증용 더미 포함; 기존 배정 유지')
    parser.add_argument('--query', default='')
    parser.add_argument('--min-appointments', type=int)
    parser.add_argument('--feature', choices=list(FEATURE_NAMES))
    parser.add_argument('--date-state', choices=['present', 'absent', 'blank', 'masked', 'illegible', 'mixed', 'uncertain'])
    parser.add_argument('--price-layout', type=float, default=10.0)
    parser.add_argument('--price-input', type=float, default=2.0)
    parser.add_argument('--price-output', type=float, default=10.0)
    parser.add_argument('--exchange-rate', type=float, default=1400.0)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / 'data'):
        parser.error('Results must be stored under data/')
    output.mkdir(parents=True, exist_ok=True)
    if args.command == 'inventory':
        items = inventory(args.source.resolve(), args.splits.resolve())
        save(output / 'inventory.json', {'version': '1.0', 'created_at': now(), 'items': items})
        build_index(output, items)
        print(f'Inventory: {len(items)} files; no API calls')
        return
    if args.command == 'search':
        rows = [json.loads(line) for line in (output / 'index.jsonl').read_text(encoding='utf-8').splitlines() if line]
        matches = search_rows(rows, args.query, args.min_appointments, args.feature, args.date_state)
        for r in matches:
            print(json.dumps({k: r[k] for k in ['id', 'file', 'status', 'summary', 'detail_path']}, ensure_ascii=False))
        print(f'Matches: {len(matches)} / {len(rows)}')
        return
    items = read(output / 'inventory.json')['items']
    if args.command == 'cost':
        result = report_cost(output, items, args.price_layout, args.price_input, args.price_output, args.exchange_rate)
        print(json.dumps({k: result[k] for k in ['calls', 'actual_usage', 'sample_count', 'remaining_count',
                                                'spent_estimate_krw', 'remaining_estimate_krw',
                                                'completion_total_including_pilot_revisions_krw']}, ensure_ascii=False))
        return
    if args.command == 'analyze':
        if not args.selection:
            parser.error('--selection is required; only listed documents will be sent')
        selection = read(args.selection)
        ids = selection['document_ids']
        try:
            selected = check_selection(items, ids, args.include_validation)
        except ValueError as error:
            parser.error(str(error))
        load_dotenv(ROOT / 'server/.env', encoding='utf-8-sig')
        load_dotenv(ROOT / '.env', encoding='utf-8-sig')
        os.environ['VISION_MAX_RETRIES'] = '0'
        from server.services.vision import create_client
        with create_client() as client:
            failures = analyze_batch(output, selected, client, items, args.workers, args.cached_only)
        if failures:
            raise SystemExit(1)
    build_index(output, items)


if __name__ == '__main__':
    main()
