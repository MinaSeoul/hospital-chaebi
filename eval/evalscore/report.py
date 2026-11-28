"""결과 파일 쓰기: 요약 표(마크다운)와 사례 목록(CSV)."""
import csv
from dataclasses import asdict
from pathlib import Path

from collections import Counter

from .aggregate import GROUPS, Metric, VariantSummary, field_metrics, flag_metrics, instruction_metrics
from .classify import Outcome
from .evaluate import DocResult, FieldCase
from .instructions import CATEGORY_LABEL, InstructionCase
from .model import FIELD_LABEL

SMALL_SAMPLE = 30
ERROR_OUTCOMES = (Outcome.WRONG_CONFIRMED.value, Outcome.HALLUCINATION_CONFIRMED.value)


def fmt(metric: Metric) -> str:
    if metric.den is None:
        return str(metric.num)
    if metric.den == 0:
        return f'{metric.num}/0 (-)'
    mark = '†' if metric.den < SMALL_SAMPLE else ''
    return f'{metric.num}/{metric.den} ({metric.num / metric.den * 100:.1f}%){mark}'


def _metric_table(title: str, summaries: list[VariantSummary], rows_for) -> list[str]:
    lines = [f'## {title}', '', '| 지표 | ' + ' | '.join(s.variant for s in summaries) + ' |',
             '| --- | ' + ' | '.join('---' for _ in summaries) + ' |']
    columns = [rows_for(s) for s in summaries]
    for index, metric in enumerate(columns[0]):
        lines.append(f'| {metric.label} | ' + ' | '.join(fmt(col[index]) for col in columns) + ' |')
    return lines + ['']


def summary_markdown(summaries: list[VariantSummary], meta: dict) -> str:
    lines = ['# 채점 결과', '']
    for key, value in meta.items():
        lines.append(f'- {key}: {value}')
    lines += ['', f'† 분모가 {SMALL_SAMPLE} 미만인 비율은 비율보다 건수를 우선해서 읽는다.', '']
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


def write_outputs(out_dir: Path, summaries: list[VariantSummary], results: dict[str, list[DocResult]], meta: dict) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / 'summary.md').write_text(summary_markdown(summaries, meta), encoding='utf-8')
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
