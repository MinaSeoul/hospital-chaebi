"""채점 제외 목록: 정답 자체가 불확실한 칸을 사유와 함께 빼고, 뺀 건수를 결과표에 남긴다.

CSV 열: 문서ID, 일정ID(비우면 문서의 모든 일정), 필드(비우면 모든 필드), 사유(필수)
모든 비교군에 같은 목록을 적용한다. 정답 시트를 고칠 수 없거나 고치기 전에 쓰는 임시 장치이며,
제외한 칸은 excluded_cases.csv에 판정과 함께 남는다.
"""
import csv
from dataclasses import dataclass
from pathlib import Path

from .model import FIELD_ORDER

FIELD_ALIASES = {
    'date': 'date', '날짜': 'date',
    'appt': 'appt', '예약 시각': 'appt', '예약시각': 'appt',
    'appt_end': 'appt_end', '예약 끝 시각': 'appt_end',
    'check_in': 'check_in', '접수 시각': 'check_in', '접수시각': 'check_in',
    'arrive_by': 'arrive_by', '도착 시각': 'arrive_by', '도착시각': 'arrive_by',
    'name': 'name', '일정명': 'name',
    'fasting': 'fasting', '금식': 'fasting', '금식·식사': 'fasting', '금식·식사 안내': 'fasting',
    'medication': 'medication', '복약': 'medication', '복약 안내': 'medication',
}
ALLOWED_FIELDS = set(FIELD_ORDER) | {'appt_end', 'fasting', 'medication'}  # 예약 끝 시각은 시각 범위 정답이 있을 때만 생기는 칸
HEADERS = {
    'doc_id': ('문서ID', '문서 ID', 'doc_id'),
    'event_id': ('일정ID', '일정 ID', 'event_id'),
    'field': ('필드', 'field'),
    'reason': ('사유', 'reason'),
}


EXTRA_COLUMNS = '\0extra'  # 헤더보다 열이 많은 행의 남는 값을 담는 키


class ExclusionError(ValueError):
    pass


@dataclass(frozen=True)
class Exclusion:
    doc_id: str
    event_id: str   # '' = 문서의 모든 일정
    field: str      # '' = 모든 필드
    reason: str

    def matches(self, case) -> bool:
        return (case.doc_id == self.doc_id
                and self.event_id in ('', case.truth_event_id)
                and self.field in ('', case.field))


def _pick(row: dict, names: tuple[str, ...]) -> str:
    for name in names:
        if name in row:
            return (row[name] or '').strip()
    return ''


def load_exclusions(path: Path) -> list[Exclusion]:
    with open(path, encoding='utf-8-sig', newline='') as handle:
        rows = [{(EXTRA_COLUMNS if k is None else (k or '').strip()): v for k, v in row.items()}
                for row in csv.DictReader(handle)]
    result, problems = [], []
    for number, row in enumerate(rows, start=2):
        if EXTRA_COLUMNS in row:  # 사유 안의 쉼표를 따옴표로 묶지 않으면 뒷부분이 조용히 사라진다
            problems.append(f'{number}행: 열이 헤더보다 많습니다. 사유에 쉼표가 있으면 사유를 큰따옴표(")로 묶으세요.')
            continue
        doc_id, event_id = _pick(row, HEADERS['doc_id']), _pick(row, HEADERS['event_id'])
        raw_field, reason = _pick(row, HEADERS['field']), _pick(row, HEADERS['reason'])
        if not doc_id and not raw_field and not reason:
            continue
        if not doc_id:
            problems.append(f'{number}행: 문서ID가 없습니다.')
        if not reason:
            problems.append(f'{number}행: 사유가 없습니다. 제외할 때는 이유를 적어야 합니다.')
        field = FIELD_ALIASES.get(raw_field, None) if raw_field else ''
        if field is None or (field and field not in ALLOWED_FIELDS):
            problems.append(f'{number}행: 알 수 없는 필드 "{raw_field}"')
        result.append(Exclusion(doc_id, event_id, field or '', reason))
    if problems:
        raise ExclusionError('\n'.join(problems))
    return result


def apply_exclusions(results: dict, exclusions: list[Exclusion]) -> tuple[list[dict], list[Exclusion]]:
    """results: {비교군: [DocResult]}. 제외한 칸을 각 DocResult.cases에서 빼고, 뺀 기록과 적용되지 않은 항목을 돌려준다."""
    removed: list[dict] = []
    used: set[Exclusion] = set()
    for variant, docs in results.items():
        for doc in docs:
            kept = []
            for case in doc.cases:
                hit = next((e for e in exclusions if e.matches(case)), None)
                if hit is None:
                    kept.append(case)
                    continue
                used.add(hit)
                removed.append({
                    'variant': variant, 'doc_id': case.doc_id, 'truth_event_id': case.truth_event_id,
                    'field': case.field, 'outcome_before': case.outcome, 'reason': hit.reason})
            doc.cases = kept
            kept_instructions = []
            for case in doc.instruction_cases:
                hit = next((e for e in exclusions if e.matches(case)), None)
                if hit is None:
                    kept_instructions.append(case)
                    continue
                used.add(hit)
                removed.append({
                    'variant': variant, 'doc_id': case.doc_id, 'truth_event_id': '', 'field': case.field,
                    'outcome_before': case.outcome, 'reason': hit.reason})
            doc.instruction_cases = kept_instructions
    return removed, [e for e in exclusions if e not in used]
