"""평가시트 시나리오별 건수 집계: 어떤 종류의 문서·일정이 몇 건인지 센다 (채점 아님)."""
from collections import Counter

from .normalize import TruthKind, classify_truth_cell
from .truth import _pick, _read_rows

DOC_COLUMNS = {
    'doc_id': ('문서ID', '문서 ID'),
    'scope': ('범위',),
    'form': ('문서 형태',),
    'handwriting': ('손글씨',),
    'shooting': ('촬영 조건',),
    'completeness': ('완전성',),
    'mask_cause': ('가림 원인',),
    'usage': ('용도',),
    'status': ('확인 상태', '확인상태'),
    'fasting': ('금식·식사 안내',),
    'medication': ('복약 안내',),
}
EVENT_COLUMNS = {
    'doc_id': ('문서ID', '문서 ID'),
    'division': ('구분',),
    'date': ('날짜',),
    'appt': ('예약 시각',),
    'check_in': ('접수 시각',),
    'arrive_by': ('도착 시각',),
}
KNOWN_STATUS = {'확정': '확인됨', '확인': '확인됨', '미확인': '미확인'}
TIME_FIELDS = (('appt', '예약 시각'), ('check_in', '접수 시각'), ('arrive_by', '도착 시각'))
KIND_LABEL = {
    TruthKind.VALUE: '값 있음', TruthKind.ABSENT: '원래 없음(-)', TruthKind.BLANK: '빈칸',
    TruthKind.HIDDEN: '가림', TruthKind.CROPPED: '잘림', TruthKind.UNREADABLE: '판독불가',
}


def _get(row, columns, key) -> str:
    return (_pick(row, columns[key]) or '').strip()


def _label(text: str) -> str:
    return text or '(비어 있음)'


def _status(text: str) -> str:
    return KNOWN_STATUS.get(text, '(비어 있음)' if not text else '기타 문구')


def _has_value(text: str) -> bool:
    kind, _ = classify_truth_cell(text)
    return kind is TruthKind.VALUE


def collect(events_path, docs_path) -> dict:
    docs = [row for row in _read_rows(docs_path) if _get(row, DOC_COLUMNS, 'doc_id')]
    events = [row for row in _read_rows(events_path) if _get(row, EVENT_COLUMNS, 'doc_id')]
    doc_ids = [_get(row, DOC_COLUMNS, 'doc_id') for row in docs]
    per_doc = Counter(_get(row, EVENT_COLUMNS, 'doc_id') for row in events)

    result = {
        'documents': len(docs),
        'events': len(events),
        'documents_with_events': sum(1 for doc_id in doc_ids if per_doc[doc_id]),
        'documents_without_events': [d for d in doc_ids if not per_doc[d]],
        'events_without_document': sorted(set(per_doc) - set(doc_ids)),
        'single': {},
        'cross': {},
        'event_division': Counter(_label(_get(row, EVENT_COLUMNS, 'division')) for row in events),
        'events_per_document': Counter(per_doc[d] for d in doc_ids),
        'time_kinds': {},
        'focus_documents': {},
    }
    for key in ('scope', 'form', 'handwriting', 'shooting', 'completeness', 'mask_cause', 'usage'):
        result['single'][key] = Counter(_label(_get(row, DOC_COLUMNS, key)) for row in docs)
    result['single']['status'] = Counter(_status(_get(row, DOC_COLUMNS, 'status')) for row in docs)
    result['cross']['scope_form'] = Counter(
        (_label(_get(row, DOC_COLUMNS, 'scope')), _label(_get(row, DOC_COLUMNS, 'form'))) for row in docs)
    result['cross']['form_handwriting'] = Counter(
        (_label(_get(row, DOC_COLUMNS, 'form')), _label(_get(row, DOC_COLUMNS, 'handwriting'))) for row in docs)
    result['cross']['form_status'] = Counter(
        (_label(_get(row, DOC_COLUMNS, 'form')), _status(_get(row, DOC_COLUMNS, 'status'))) for row in docs)
    for key, label in TIME_FIELDS:
        result['time_kinds'][label] = Counter(
            KIND_LABEL[classify_truth_cell(_get(row, EVENT_COLUMNS, key))[0]] for row in events)
    date_kinds = Counter(KIND_LABEL[classify_truth_cell(_get(row, EVENT_COLUMNS, 'date'))[0]] for row in events)
    result['time_kinds']['날짜'] = date_kinds
    result['focus_documents'] = {
        '금식·식사 안내가 있는 문서': sum(1 for row in docs if _has_value(_get(row, DOC_COLUMNS, 'fasting'))),
        '복약 안내가 있는 문서': sum(1 for row in docs if _has_value(_get(row, DOC_COLUMNS, 'medication'))),
        '예약 시각이 있는 일정': sum(1 for row in events if _has_value(_get(row, EVENT_COLUMNS, 'appt'))),
        '접수 시각이 있는 일정': sum(1 for row in events if _has_value(_get(row, EVENT_COLUMNS, 'check_in'))),
        '도착 시각이 있는 일정': sum(1 for row in events if _has_value(_get(row, EVENT_COLUMNS, 'arrive_by'))),
    }
    return result


def _table(title: str, counter: Counter, total: int | None = None) -> list[str]:
    total = total if total is not None else sum(counter.values())
    lines = [f'### {title}', '', '| 값 | 건수 | 비율 |', '| --- | ---: | ---: |']
    for key, count in sorted(counter.items(), key=lambda item: (-item[1], str(item[0]))):
        label = ' × '.join(key) if isinstance(key, tuple) else str(key)
        lines.append(f'| {label} | {count} | {count / total:.0%} |' if total else f'| {label} | {count} | - |')
    lines.append('')
    return lines


def markdown(data: dict) -> str:
    docs = data['documents']
    lines = ['# 평가시트 시나리오별 건수', '',
             f"- 문서 {docs}건, 일정 {data['events']}건 (일정이 있는 문서 {data['documents_with_events']}건)",
             f"- 일정이 없는 문서 {len(data['documents_without_events'])}건: "
             + (', '.join(data['documents_without_events']) or '없음'),
             f"- 문서 시트에 없는 문서ID가 일정 시트에 있는 경우: {', '.join(data['events_without_document']) or '없음'}",
             '- 건수는 정답 시트에 적힌 값을 센 것이고 채점 결과가 아니다. 분모가 30 미만인 칸은 비율을 해석하지 않는다.', '']
    names = {'scope': '범위', 'form': '문서 형태', 'handwriting': '손글씨', 'shooting': '촬영 조건',
             'completeness': '완전성', 'mask_cause': '가림 원인', 'usage': '용도', 'status': '확인 상태'}
    for key, title in names.items():
        lines += _table(f'문서: {title}', data['single'][key], docs)
    lines += _table('문서: 범위 × 문서 형태', data['cross']['scope_form'], docs)
    lines += _table('문서: 문서 형태 × 손글씨', data['cross']['form_handwriting'], docs)
    lines += _table('문서: 문서 형태 × 확인 상태', data['cross']['form_status'], docs)
    lines += _table('일정: 구분', data['event_division'], data['events'])
    lines += _table('문서당 일정 수', Counter({f'{k}개': v for k, v in data['events_per_document'].items()}), docs)
    for label, counter in data['time_kinds'].items():
        lines += _table(f'일정: {label} 정답 상태', counter, data['events'])
    lines += ['### 집중 필드가 있는 건수', '', '| 항목 | 건수 |', '| --- | ---: |']
    lines += [f'| {name} | {count} |' for name, count in data['focus_documents'].items()]
    lines.append('')
    return '\n'.join(lines)
