"""결과 파일 쓰기: 요약 표(마크다운)와 사례 목록(CSV)."""
import csv
from dataclasses import asdict
from pathlib import Path

from collections import Counter

from .aggregate import GROUPS, Metric, VariantSummary, field_metrics, flag_metrics, instruction_metrics, summarize
from .classify import Outcome
from .evaluate import DocResult, FieldCase
from .instructions import CATEGORY_LABEL, InstructionCase
from .model import FIELD_LABEL

SMALL_SAMPLE = 30
ERROR_OUTCOMES = (Outcome.WRONG_CONFIRMED.value, Outcome.HALLUCINATION_CONFIRMED.value)

# 정답 시트의 확인 상태 → 결과표에서 쓰는 이름. 사람이 확인한 정답과 아닌 정답을 나눠 읽기 위한 것이다.
STATUS_LABEL = {
    '확인': '사람이 확인한 정답', '확정': '사람이 확인한 정답',
    '미확인': '사람 확인 전 정답 (AI 판독·AI 검수)', '검토 중': '사람 확인 전 정답 (검토 중)',
    '': '확인 상태가 비어 있는 정답 (사람 확인 여부를 알 수 없음)',
}
STATUS_ORDER = {'확인': 0, '확정': 0, '검토 중': 1, '미확인': 2}
OUTCOME_LABEL = {
    'correct_confirmed': '정답 확정', 'wrong_confirmed': '틀린 확정', 'correct_flagged': '정답인데 확인 필요로 표시',
    'wrong_flagged': '틀린 값 + 확인 필요', 'held_candidate': '보류 (후보에 정답 있음)', 'held': '보류',
    'missed': '누락', 'hallucination_confirmed': '환각 (확정)', 'hallucination_flagged': '환각 (확인 필요로 표시)',
    'correct_none': '없음이 맞음', 'flagged_estimate': '표시된 추정', 'correct_unknowable': '지어내지 않음',
    'complete_confirmed': '안내 보존 (확정)', 'complete_flagged': '안내 보존 (확인 필요)',
    'partial_confirmed': '안내 일부 보존 (확정)', 'partial_flagged': '안내 일부 보존 (확인 필요)',
    'conflict_confirmed': '숫자·시간 충돌 (확정)', 'conflict_flagged': '숫자·시간 충돌 (확인 필요)',
    'extra_confirmed': '정답에 없는 안내 (확정)', 'extra_flagged': '정답에 없는 안내 (확인 필요)',
}
EXTRA_FIELD_LABEL = {'fasting': '금식·식사 안내', 'medication': '복약 안내'}


def fmt(metric: Metric) -> str:
    if metric.den is None:
        return str(metric.num)
    if metric.den == 0:
        return f'{metric.num}/0 (-)'
    mark = '†' if metric.den < SMALL_SAMPLE else ''
    return f'{metric.num}/{metric.den} ({metric.num / metric.den * 100:.1f}%){mark}'


def _metric_table(title: str, summaries: list[VariantSummary], rows_for, level: str = '##') -> list[str]:
    lines = [f'{level} {title}', '', '| 지표 | ' + ' | '.join(s.variant for s in summaries) + ' |',
             '| --- | ' + ' | '.join('---' for _ in summaries) + ' |']
    columns = [rows_for(s) for s in summaries]
    for index, metric in enumerate(columns[0]):
        lines.append(f'| {metric.label} | ' + ' | '.join(fmt(col[index]) for col in columns) + ' |')
    return lines + ['']


def _pick(summary: VariantSummary, group: str, key: str) -> Metric:
    return next(metric for metric in field_metrics(summary.by_group[group]) if metric.key == key)


def headline_lines(summaries: list[VariantSummary]) -> list[str]:
    """맨 위 한눈에 보기: 틀린 확정이 같아도 맞는 값을 다시 확인하게 한 건이 달라질 수 있어 둘을 나란히 둔다."""
    def rows_for(summary: VariantSummary) -> list[Metric]:
        focus = lambda key: _pick(summary, '집중', key)  # noqa: E731
        whole = lambda key: _pick(summary, '전체', key)  # noqa: E731
        return [
            Metric('h1', '틀린 확정 건수 (날짜·예약 시각)', focus('wrong_confirmed').num),
            Metric('h2', '맞는 값을 다시 확인하게 한 건 (날짜·예약 시각: 정답인데 확인 필요로 표시 + 보류)',
                   focus('needless_review_rate').num, focus('needless_review_rate').den),
            Metric('h3', '완결률 (날짜·예약 시각: 확정으로 정답을 낸 비율)', focus('completion_rate').num,
                   focus('completion_rate').den),
            Metric('h4', '틀린 확정 건수 (전체 필드)', whole('wrong_confirmed').num),
            Metric('h5', '환각 건수 (전체 필드, 확정)', whole('hallucination_confirmed').num),
        ]
    lines = _metric_table('한눈에 보기', summaries, rows_for)
    if len(summaries) >= 2:
        wrong = ' · '.join(f'{s.variant} {_pick(s, "집중", "wrong_confirmed").num}건' for s in summaries)
        needless = ' → '.join(f'{s.variant} {_pick(s, "집중", "needless_review_rate").num}건' for s in summaries)
        lines[-1:] = ['', f'날짜·예약 시각에서 틀린 확정은 {wrong}인데, 맞는 값을 다시 확인하게 한 건은 {needless}'
                      f' (비교군 순서대로)이다. 틀린 확정만 보면 차이가 없어도 이 두 숫자를 함께 읽는다.', '']
    return lines


def status_breakdown_lines(results: dict | None) -> list[str]:
    """정답의 확인 상태(사람이 확인 / 사람 확인 전)별로 같은 핵심 지표를 따로 낸다."""
    if not results:
        return []
    names = list(results)
    statuses = {doc.confirm_status for docs in results.values() for doc in docs}
    if not any(statuses):  # 정답 시트(①)가 없거나 확인 상태가 모두 비어 있으면 나눌 수 없다
        return []
    keys = ('value_total', 'wrong_confirmed', 'completion_rate', 'needless_review_rate')
    total = len(results[names[0]])
    lines = ['## 정답 검수 구분별 결과', '',
             '채점한 문서를 정답 시트의 `확인 상태`로 나눠 날짜·예약 시각 지표를 다시 계산했다. '
             '`사람 확인 전 정답`은 AI가 판독했거나 AI로 원본과 대조한 것이라 정답 자체가 틀렸을 수 있다. '
             '묶음의 숫자가 크게 다르면 사람이 확인한 묶음을 우선해서 읽는다. '
             f'확인 상태가 비어 있는 문서도 따로 묶어서 보이므로 묶음별 문서 수를 합하면 채점 문서 {total}건이다.', '']
    for status in sorted(statuses, key=lambda s: (10 if s == '' else STATUS_ORDER.get(s, 9), s)):
        subsets = {name: [doc for doc in docs if doc.confirm_status == status] for name, docs in results.items()}
        summaries = [summarize(name, subsets[name]) for name in names]

        def rows_for(summary: VariantSummary) -> list[Metric]:
            metrics = field_metrics(summary.by_group['집중'])
            return [Metric('docs', '문서 수', summary.docs['total'])] + [m for m in metrics if m.key in keys]
        label = STATUS_LABEL.get(status, status)
        shown = f'`{status}`' if status else '(빈칸)'
        lines += _metric_table(f'{label} — 시트 값 {shown}, 문서 {len(subsets[names[0]])}건', summaries,
                               rows_for, level='###')
    return lines


def exclusion_lines(removed: list[dict] | None) -> list[str]:
    """채점에서 뺀 칸을 사유와 함께 한 표로 보인다. 어느 비교군에 유리한지 알 수 있게 뺀 칸의 원래 판정도 적는다."""
    if not removed:
        return []
    variants = list(dict.fromkeys(row['variant'] for row in removed))
    cells: dict[tuple, dict] = {}
    for row in removed:
        cells.setdefault((row['doc_id'], row['truth_event_id'], row['field'], row['reason']), {})[row['variant']] = (
            row['outcome_before'])
    labels = {**FIELD_LABEL, **EXTRA_FIELD_LABEL}
    lines = ['## 채점에서 뺀 칸과 사유', '',
             f'정답이 불확실해 시트는 고치지 않고 채점에서만 뺀 칸이 {len(cells)}칸 있다. 모든 비교군에서 같은 칸을 뺐고, '
             '뺀 칸이 어느 비교군에 유리했는지 볼 수 있게 원래 판정을 함께 적는다. 전체 목록은 `excluded_cases.csv`.', '',
             '| 문서 | 일정 | 칸 | 사유 | 원래 판정 (' + ' / '.join(variants) + ') |',
             '| --- | --- | --- | --- | --- |']
    for (doc_id, event_id, field, reason), outcomes in sorted(cells.items()):
        before = ' / '.join(OUTCOME_LABEL.get(outcomes.get(v, ''), outcomes.get(v, '-')) for v in variants)
        lines.append(f'| {doc_id} | {event_id or "-"} | {labels.get(field, field)} | {reason} | {before} |')
    return lines + ['']


def summary_markdown(summaries: list[VariantSummary], meta: dict, results: dict | None = None,
                     removed: list[dict] | None = None) -> str:
    lines = ['# 채점 결과', '']
    for key, value in meta.items():
        lines.append(f'- {key}: {value}')
    lines += ['', f'† 분모가 {SMALL_SAMPLE} 미만인 비율은 비율보다 건수를 우선해서 읽는다.', '']
    lines += headline_lines(summaries)
    lines += status_breakdown_lines(results)
    lines += exclusion_lines(removed)
    for group in GROUPS:
        label = {'집중': '집중 필드 (날짜, 예약 시각)', '기본': '기본 필드 (접수·도착 시각, 일정명)', '전체': '전체 필드'}[group]
        lines += _metric_table(label, summaries, lambda s, g=group: field_metrics(s.by_group[g]))
    lines += _metric_table('일정·문서 단위', summaries, flag_metrics)
    for category, label in CATEGORY_LABEL.items():
        if any(category in s.instructions for s in summaries):
            lines += _metric_table(
                f'준비사항 보조 지표: {label} (집중 항목, 요약 정답이라 숫자·조건어 보존만 자동 판정)', summaries,
                lambda s, c=category: instruction_metrics(s.instructions.get(c, Counter())))
    if any(s.instructions for s in summaries):
        lines += ['정답이 원문 요약이라 문장 일치가 아니라 숫자·시간·단위와 조건어의 보존만 본다. 충돌·누락·정답에 없는 확정 안내는 '
                  '`instruction_cases.csv`의 `needs_human_check`가 참인 줄을 원문과 대조한다.', '']
    lines += ['## 필드별 판정 건수', '',
              '| 비교군 | 필드 | 정답 확정 | 틀린 확정 | 값+확인 필요 | 보류 | 누락 | 환각(확정) |',
              '| --- | --- | --- | --- | --- | --- | --- | --- |']
    for summary in summaries:
        for name, counter in summary.by_field.items():
            def n(*outcomes):
                return sum(counter[o.value] for o in outcomes)
            lines.append(
                f'| {summary.variant} | {FIELD_LABEL.get(name, name)} | {n(Outcome.CORRECT_CONFIRMED)} '
                f'| {n(Outcome.WRONG_CONFIRMED)} | {n(Outcome.CORRECT_FLAGGED, Outcome.WRONG_FLAGGED)} '
                f'| {n(Outcome.HELD, Outcome.HELD_CANDIDATE)} | {n(Outcome.MISSED)} '
                f'| {n(Outcome.HALLUCINATION_CONFIRMED)} |')
    return '\n'.join(lines) + '\n'


def _write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    with open(path, 'w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def write_outputs(out_dir: Path, summaries: list[VariantSummary], results: dict[str, list[DocResult]], meta: dict,
                  removed: list[dict] | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / 'summary.md').write_text(summary_markdown(summaries, meta, results, removed), encoding='utf-8')
    columns = list(asdict(FieldCase('', '', '', '', '', '', '', '', '', '', '')).keys())
    all_cases = [asdict(case) for docs in results.values() for doc in docs for case in doc.cases]
    _write_csv(out_dir / 'cases.csv', all_cases, columns)
    errors = [c for c in all_cases if c['outcome'] in ERROR_OUTCOMES or c['kind_confusion'] or c['mixed']]
    _write_csv(out_dir / 'errors.csv', errors, columns)
    event_rows = [
        {'variant': doc.variant, 'doc_id': doc.doc_id, 'scope': doc.scope, 'usage': doc.usage,
         'judgement': doc.judgement, 'pred_doc_type': doc.pred_doc_type,
         'truth_events': doc.n_truth_events, 'pred_events': doc.n_pred_events,
         'missed_events': ' '.join(doc.missed_events), 'spurious_events': ' '.join(doc.spurious_events),
         'ambiguous_events': ' '.join(doc.ambiguous_events)}
        for docs in results.values() for doc in docs]
    _write_csv(out_dir / 'docs.csv', event_rows, list(event_rows[0].keys()) if event_rows else ['variant', 'doc_id'])
    instruction_rows = [asdict(case) for docs in results.values() for doc in docs for case in doc.instruction_cases]
    for row in instruction_rows:
        row.pop('truth_event_id', None)
    if instruction_rows:
        _write_csv(out_dir / 'instruction_cases.csv', instruction_rows, list(instruction_rows[0].keys()))
    return {'cases': len(all_cases), 'errors': len(errors), 'docs': len(event_rows),
            'instruction_cases': len(instruction_rows)}
