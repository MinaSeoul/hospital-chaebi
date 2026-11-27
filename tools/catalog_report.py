"""저장된 문서 분석의 처리 결과와 검수 대상을 집계한다."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from urllib.parse import quote

from tools import document_catalog as catalog


def review_reasons(record):
    description = record['description']
    quality = description['quality']
    priority = list(record['reference_issues'])
    if quality['readability'] in {'partly_difficult', 'mostly_unreadable', 'uncertain'}:
        priority.append('판독 상태: ' + quality['readability'])
    for name in ['blur', 'crop']:
        if quality[name]['state'] == 'present':
            priority.append(name + ': ' + quality[name]['description'])
    if description['date_state'] in {'illegible', 'uncertain'}:
        priority.append('예약 날짜 판독: ' + description['date_state'])
    if description['date_state'] == 'present' and not description['appointments']:
        priority.append('날짜 있음 분류와 예약 항목 없음이 일치하지 않음')
    if description['date_state'] == 'absent' and any(event['date_text'] for event in description['appointments']):
        priority.append('날짜 없음 분류와 예약 날짜 값이 일치하지 않음')
    for event in description['appointments']:
        if not event['evidence_ids']:
            priority.append('OCR 근거 없는 예약 후보: ' + event['label'])
    notes = list(description['unresolved'])
    for event in description['appointments']:
        notes.extend(event['label'] + ': ' + text for text in event['uncertainties'])
    notes = list(dict.fromkeys(notes))
    return priority, notes


def build_report(output):
    output = Path(output)
    report_date = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    items = catalog.read(output / 'inventory.json')['items']
    rows = catalog.build_index(output, items)
    cost = catalog.report_cost(output, items)
    entries = [json.loads(line) for line in (output / 'usage.jsonl').read_text(encoding='utf-8').splitlines() if line]
    baseline = catalog.read(output / 'before-full-run.json')
    recovery_path = output / 'request-recovery.json'
    if not recovery_path.exists():
        recovery_path = output / 'rate-limit-recovery.json'
    recovery = catalog.read(recovery_path) if recovery_path.exists() else {'unknown_usage_requests': 0, 'records': []}
    new_entries = entries[baseline['usage_lines']:]
    review = []
    records = []
    failures = []
    for item in items:
        directory = catalog.version_dir(output, item)
        detail = directory / 'detail.json'
        if not detail.exists():
            failures.append({'id': item['id'], 'file': item['file'],
                             'failure': catalog.read(directory / 'failure.json') if (directory / 'failure.json').exists() else None})
            continue
        record = catalog.read(detail)
        records.append(record)
        priority, notes = review_reasons(record)
        if not (directory / 'ocr.txt').read_text(encoding='utf-8').strip():
            priority.append('OCR 텍스트 없음')
        review.append({'id': item['id'], 'file': item['file'], 'detail_path': catalog.relative(directory / 'detail.md'),
                       'priority_reasons': priority, 'unresolved': notes, 'review': record['review'],
                       'date_state': record['description']['date_state'],
                       'appointment_count': len(record['description']['appointments'])})
    completed_ids = {r['source']['id'] for r in records}
    billed_old = [e for e in new_entries if e['id'] in baseline['existing_details'] and e['status'] == 'started']
    if billed_old:
        raise ValueError('Previously analyzed samples were called again; inspect usage ledger')
    summary = {
        'date': report_date, 'dataset_count': len(items), 'completed_count': len(records),
        'reused_count': len(set(baseline['existing_details']) & completed_ids),
        'newly_completed_count': len(completed_ids - set(baseline['existing_details'])),
        'failures': failures,
        'review_counts': {'priority': sum(bool(r['priority_reasons']) for r in review),
                          'with_unresolved': sum(bool(r['unresolved']) for r in review),
                          'spot_checked': sum(r['review']['status'] == 'spot_checked' for r in review)},
        'date_states': dict(Counter(r['description']['date_state'] for r in records)),
        'appointment_counts': dict(Counter(str(len(r['description']['appointments'])) for r in records)),
        'document_types': dict(Counter(t for r in records for t in r['description']['document_types'])),
        'hospitals': dict(Counter(i['folder_hospital'] for i in items)),
        'splits': dict(Counter(i['split']['value'] for i in items)),
        'rate_limit_responses': sum(e['status'] == 'throttled' or (e['status'] == 'failed' and e.get('http_status') == 429) for e in entries),
        'unknown_usage_requests': recovery['unknown_usage_requests'],
        'recovery': recovery,
        'cost': {k: v for k, v in cost.items() if k != 'sample'},
        'new_run_estimate_krw': cost['spent_estimate_krw'] - baseline['cost']['spent_estimate_krw'],
        'index_bytes': (output / 'index.jsonl').stat().st_size,
        'notes': ['Model observations are not gold labels or human approval.',
                  'Priority flags are review candidates, not confirmed recognition errors.',
                  'Frozen pilot prompt; provisional dataset splits unchanged; final TEST excluded.'],
    }
    catalog.save(output / 'review-queue.json', {'criteria_version': '1.0', 'items': review})
    catalog.save(output / 'completion-report.json', summary)

    def link(row):
        target = quote(os.path.relpath(catalog.ROOT / row['detail_path'], output).replace('\\', '/'), safe='/.-_')
        return f"[{row['file']}]({target})"

    queue = ['# 확인이 필요한 문서', '',
             '자동 분석에서 나온 검수 후보다. 오류 확정이나 정답 라벨이 아니다. 개인정보 가림·날짜 공란처럼 문서 자체의 특성도 포함된다.', '',
             '## 우선 확인: 판독·내용 잘림·예약 근거', '']
    for row in review:
        if row['priority_reasons']:
            queue += [f"- {link(row)}: {' / '.join(row['priority_reasons'])}"]
    queue += ['', '## 내용 확인: 미확인 사항과 예약 조건', '']
    for row in review:
        if row['unresolved']:
            queue += [f"- {link(row)}"] + [f'  - {note}' for note in row['unresolved']]
    (output / 'review-queue.md').write_text('\n'.join(queue) + '\n', encoding='utf-8')

    lines = ['# 더미 문서 전체 분석 결과', '', '기준일: ' + report_date, '',
             f"등록 {len(items)}장 / 완료 {len(records)}장 / 미완료 {len(failures)}장. 기존 {summary['reused_count']}장을 재사용하고 {summary['newly_completed_count']}장을 추가 분석했다.", '',
             '- [전체 목록](catalog.md)', '- [확인 대상 목록](review-queue.md)',
             '- [전체 사용량·비용 계산](cost-estimate.json)', '- [시범 분석 당시 기록](pilot-report.md)', '',
             '## 처리 범위', '',
             '11월 23일에 보관한 8개 병원 폴더의 최종 가림 이미지와 수동 가림 교체본을 사용했다. 현재 Drive 내용과 추가 대조하지 않았다.',
             'Layout 원본·OCR 전문·Vision 응답·근거 좌표·문서별 상세 기록을 보존했다. 검색은 저장된 목록만 읽으며 새 API 호출이 없다.',
             '시범 분석에서 정한 프롬프트를 고정했다. 기존 train/validation/hold 잠정 배정은 유지했고 최종 TEST 실제 자료는 포함하지 않았다.', '',
             '긴 표 문서는 요청에 실어 보내는 OCR 좌표 표현을 생략했다. 모든 근거 ID·문자·체크 상태는 유지하며, 좌표는 저장된 원본과 evidence-map.json에 남아 있다.', '',
             '## 오류와 확인 대상', '',
             f"- 처리 미완료: {len(failures)}장. 요청 실패 기록: {cost['calls']['failed_pipeline_attempts']}회. 미해결 요청 표시: {cost['calls']['pending_files']}개.",
             f"- 우선 확인 후보: {summary['review_counts']['priority']}장. 판독 어려움·내용 잘림·예약 근거 부족 등 모델 관찰에 따른 분류다.",
             f"- 미확인 내용이 있는 문서: {summary['review_counts']['with_unresolved']}장. 우선 확인 후보와 겹칠 수 있다.",
             '  - 가려진 개인정보, OCR에 없는 손표시, 작은 로고 등도 포함된다. 모든 문서가 오류라는 뜻은 아니다.',
             f"- 이미지와 주요 내용을 대조한 문서: {summary['review_counts']['spot_checked']}장. 전체 문자의 정확도나 의료적 타당성을 검증한 수치는 아니다.",
             '- 예약이 없거나 날짜가 비어 있는 안내문은 처리 실패가 아니다. 자동 분석은 선정 자료이며 학습 정답과 별개다.', '',
             '## 문서 구성', '', '아래 개수는 자동 추출한 예약·검사 후보 항목 수다. 같은 날 한 번의 채혈에 포함되는 여러 검사 행도 각각 세므로 실제 병원 방문 횟수와 다르다.', '', '| 후보 항목 수 | 문서 수 |', '| --- | ---: |']
    lines += [f'| {count} | {amount} |' for count, amount in sorted(summary['appointment_counts'].items(), key=lambda p: int(p[0]))]
    lines += ['', '예약 날짜 상태: ' + ', '.join(f'{k} {v}장' for k, v in summary['date_states'].items()), '',
              '## 사용량과 추정 비용', '',
              f"- Layout: {cost['calls']['layout_pages_completed']:,}페이지",
              f"- Vision: {cost['calls']['vision_completed']:,}회. 시범 단계의 기준 보완 재분석 5회 포함.",
              f"- 입력: {cost['actual_usage']['prompt_tokens']:,}토큰 / 출력: {cost['actual_usage']['completion_tokens']:,}토큰",
              f"- 이번 추가 작업: 약 {summary['new_run_estimate_krw']:,.0f}원",
              f"- 시범 작업 포함 누적: 약 {cost['spent_estimate_krw']:,.0f}원",
              f"- 기록된 Vision 429 응답: {summary['rate_limit_responses']}회. 제한 응답을 받은 긴 문서는 입력 표현을 줄여 이어서 처리했다.",
              f"- 중단 시 최종 응답을 받지 못한 요청: {summary['unknown_usage_requests']}건. 별도 사용량이 있었다면 위 비용에 포함되지 않았을 수 있다.", '',
              'Layout $10/1,000페이지, Vision 입력 $2·출력 $10/100만 토큰, 1달러=1,400원으로 계산했다. 실제 구독 청구액이 아니며 세금·무료 한도·캐시 할인은 반영하지 않았다. 응답 없이 실패한 요청은 사용량이 확인되지 않을 수 있다.', '',
              '## 재사용', '',
              f"검색 목록(index.jsonl)은 {summary['index_bytes'] / 1024:,.1f} KiB다. 파일·특징·일정 개수로 찾은 뒤 해당 문서의 detail.md와 OCR 전문만 열면 된다.",
              '새로운 시각적 기준이 필요하거나 자동 분석 내용이 의심스러우면 해당 이미지로 확인한다. 전체를 매번 다시 분석할 필요는 없다.',
              '기록 형식만 바꿀 때는 저장된 원본 응답을 재사용할 수 있다. 이미지나 모델 분석 기준을 바꾸어 새 추론이 필요하면 해당 문서만 다시 처리한다.']
    (output / 'completion-report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return summary


if __name__ == '__main__':
    result = build_report(catalog.DEFAULT_OUT)
    print(json.dumps({k: result[k] for k in ['dataset_count', 'completed_count', 'reused_count',
                                             'newly_completed_count', 'review_counts', 'new_run_estimate_krw']}, ensure_ascii=False))
