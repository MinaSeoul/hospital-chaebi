"""정답 읽기: 평가시트 ②일정별 시트, ①문서별 시트(CSV 내보내기)."""
import csv
from pathlib import Path

from .model import TruthDoc, TruthEvent, TruthProblem, TruthValue
from .normalize import (
    TruthKind, classify_truth_cell, norm_date, norm_text, norm_time, split_time_range,
)

EVENT_HEADERS = {
    'doc_id': ('문서ID', '문서 ID', 'doc_id'),
    'event_id': ('일정ID', '일정 ID', 'event_id'),
    'division': ('구분',),
    'name': ('일정명',),
    'date': ('날짜', '정답 날짜'),
    'appt': ('예약 시각', '정답 시각'),
    'check_in': ('접수 시각',),
    'arrive_by': ('도착 시각',),
    'relative_note': ('상대 시간 안내', '상대시간 안내'),
}
DOC_HEADERS = {
    'doc_id': ('문서ID', '문서 ID', 'doc_id'),
    'scope': ('범위',),
    'usage': ('용도',),
    'confirm_status': ('확인 상태', '확인상태'),
    'fasting': ('금식·식사 안내', '금식 안내'),
    'medication': ('복약 안내',),
}


def _read_rows(path: Path) -> list[dict]:
    with open(path, encoding='utf-8-sig', newline='') as handle:
        return [{(key or '').strip(): value for key, value in row.items()} for row in csv.DictReader(handle)]


def _pick(row: dict, names: tuple[str, ...]) -> str | None:
    for name in names:
        if name in row:
            return row[name]
    return None


def _text(cell) -> TruthValue:
    kind, raw = classify_truth_cell(cell)
    return TruthValue(kind, raw, norm_text(raw) if kind is TruthKind.VALUE else None)


def _date(cell, problems, doc_id, event_id) -> TruthValue:
    kind, raw = classify_truth_cell(cell)
    if kind is not TruthKind.VALUE:
        return TruthValue(kind, None, None)
    norm = norm_date(raw)
    if norm is None:
        problems.append(TruthProblem(doc_id, event_id, '날짜', raw, '날짜는 YYYY-MM-DD 형식이어야 합니다.'))
    return TruthValue(kind, raw, norm)


def _time(cell, column, problems, doc_id, event_id, allow_range=False):
    """시각 칸 → (시작 또는 단일 시각, 끝 시각 또는 None)."""
    kind, raw = classify_truth_cell(cell)
    if kind is not TruthKind.VALUE:
        return TruthValue(kind, None, None), None
    start_raw, end_raw = split_time_range(raw)
    start = norm_time(start_raw)
    end = norm_time(end_raw) if end_raw is not None else None
    bad_range = end_raw is not None and (end is None or not allow_range or (start is not None and end <= start))
    if start is None or bad_range:
        problems.append(TruthProblem(
            doc_id, event_id, column, raw, '시각은 HH:MM(예약 시각은 HH:MM~HH:MM) 형식이어야 합니다.'))
    end_value = TruthValue(TruthKind.VALUE, end_raw, end) if end_raw is not None else None
    return TruthValue(kind, start_raw, start), end_value


def load_events(path: Path) -> tuple[dict[str, list[TruthEvent]], list[TruthProblem]]:
    """② 일정별 시트 → 문서ID별 정답 일정. 형식이 틀린 칸은 문제 목록으로 모은다(채점 전에 고쳐야 한다)."""
    events: dict[str, list[TruthEvent]] = {}
    problems: list[TruthProblem] = []
    for row in _read_rows(Path(path)):
        doc_id = (_pick(row, EVENT_HEADERS['doc_id']) or '').strip()
        if not doc_id:
            continue
        event_id = (_pick(row, EVENT_HEADERS['event_id']) or '').strip() or str(len(events.get(doc_id, [])) + 1)
        appt, appt_end = _time(
            _pick(row, EVENT_HEADERS['appt']), '예약 시각', problems, doc_id, event_id, allow_range=True)
        check_in, _ = _time(_pick(row, EVENT_HEADERS['check_in']), '접수 시각', problems, doc_id, event_id)
        arrive_by, _ = _time(_pick(row, EVENT_HEADERS['arrive_by']), '도착 시각', problems, doc_id, event_id)
        events.setdefault(doc_id, []).append(TruthEvent(
            doc_id=doc_id,
            event_id=event_id,
            division=(_pick(row, EVENT_HEADERS['division']) or '').strip(),
            name=_text(_pick(row, EVENT_HEADERS['name'])),
            date=_date(_pick(row, EVENT_HEADERS['date']), problems, doc_id, event_id),
            appt=appt,
            appt_end=appt_end if appt_end is not None else TruthValue(TruthKind.BLANK),
            check_in=check_in,
            arrive_by=arrive_by,
            relative_note=(_pick(row, EVENT_HEADERS['relative_note']) or '').strip(),
        ))
    return events, problems


def _optional_text(cell) -> str | None:
    """열이 없으면 None(채점 안 함), 있으면 앞뒤 공백을 뺀 글."""
    return None if cell is None else str(cell).strip()


def load_docs(path: Path) -> dict[str, TruthDoc]:
    """① 문서별 시트에서 범위·용도·확인 상태만 읽는다."""
    docs: dict[str, TruthDoc] = {}
    for row in _read_rows(Path(path)):
        doc_id = (_pick(row, DOC_HEADERS['doc_id']) or '').strip()
        if not doc_id:
            continue
        docs[doc_id] = TruthDoc(
            doc_id=doc_id,
            scope=(_pick(row, DOC_HEADERS['scope']) or '').strip(),
            usage=(_pick(row, DOC_HEADERS['usage']) or '').strip(),
            confirm_status=(_pick(row, DOC_HEADERS['confirm_status']) or '').strip(),
            fasting_text=_optional_text(_pick(row, DOC_HEADERS['fasting'])),
            medication_text=_optional_text(_pick(row, DOC_HEADERS['medication'])),
        )
    return docs


def build_truth(events_path: Path, docs_path: Path | None = None) -> tuple[dict[str, TruthDoc], list[TruthProblem]]:
    events, problems = load_events(events_path)
    docs = load_docs(docs_path) if docs_path else {}
    for doc_id, doc_events in events.items():
        docs.setdefault(doc_id, TruthDoc(doc_id=doc_id)).events = doc_events
    return docs, problems
