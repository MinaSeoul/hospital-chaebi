"""집계: 비교군별 지표 (채점 기준 설계 6.1)."""
from collections import Counter
from dataclasses import dataclass, field

from .classify import Outcome, VALUE_OUTCOMES
from .evaluate import DocResult

GROUPS = ('집중', '기본', '전체')


@dataclass
class VariantSummary:
    variant: str
    by_group: dict[str, Counter] = field(default_factory=lambda: {g: Counter() for g in GROUPS})
    by_field: dict[str, Counter] = field(default_factory=dict)
    flags: Counter = field(default_factory=Counter)    # partial / kind_confusion / mixed
    events: Counter = field(default_factory=Counter)   # truth / missed / spurious / ambiguous
    docs: Counter = field(default_factory=Counter)     # total / judgement별


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    num: int
    den: int | None = None  # None이면 건수


def summarize(variant: str, results: list[DocResult]) -> VariantSummary:
    summary = VariantSummary(variant=variant)
    for doc in results:
        summary.docs['total'] += 1
        summary.docs[doc.judgement or 'unscoped'] += 1
        summary.events['truth'] += doc.n_truth_events
        summary.events['missed'] += len(doc.missed_events)
        summary.events['spurious'] += len(doc.spurious_events)
        summary.events['ambiguous'] += len(doc.ambiguous_events)
        for case in doc.cases:
            summary.by_group[case.importance][case.outcome] += 1
            summary.by_group['전체'][case.outcome] += 1
            summary.by_field.setdefault(case.field, Counter())[case.outcome] += 1
            if case.partial:
                summary.flags['partial'] += 1
            if case.kind_confusion:
                summary.flags['kind_confusion'] += 1
            if case.mixed:
                summary.flags['mixed'] += 1
    return summary


def field_metrics(c: Counter) -> list[Metric]:
    """결과 건수 → 지표. 모든 비율은 분모를 함께 둔다."""
    def n(outcome: Outcome) -> int:
        return c[outcome.value]

    value_total = sum(c[o.value] for o in VALUE_OUTCOMES)
    confirmed_total = n(Outcome.CORRECT_CONFIRMED) + n(Outcome.WRONG_CONFIRMED) + n(Outcome.HALLUCINATION_CONFIRMED)
    held = n(Outcome.HELD) + n(Outcome.HELD_CANDIDATE)
    return [
        Metric('value_total', '정답이 값인 필드 수', value_total),
        Metric('wrong_confirmed', '틀린 확정 건수', n(Outcome.WRONG_CONFIRMED)),
        Metric('wrong_confirmed_rate', '틀린 확정 비율 (틀린 확정 / 확정 값)', n(Outcome.WRONG_CONFIRMED), confirmed_total),
        Metric('confirmed_precision', '확정 정확도 (정답 확정 / (정답 확정 + 틀린 확정))',
               n(Outcome.CORRECT_CONFIRMED), n(Outcome.CORRECT_CONFIRMED) + n(Outcome.WRONG_CONFIRMED)),
        Metric('completion_rate', '완결률 (정답 확정 / 정답이 값인 필드)', n(Outcome.CORRECT_CONFIRMED), value_total),
        Metric('missed_rate', '누락률', n(Outcome.MISSED), value_total),
        Metric('hallucination_confirmed', '환각 건수 (정답이 없음·가림·잘림·판독불가인데 확정 값)',
               n(Outcome.HALLUCINATION_CONFIRMED)),
        Metric('hallucination_flagged', '환각 (표시됨, 정답이 없음인데 값 + 확인 필요)', n(Outcome.HALLUCINATION_FLAGGED)),
        Metric('flagged_estimate', '표시된 추정 (가림·잘림·판독불가인데 값 + 확인 필요)', n(Outcome.FLAGGED_ESTIMATE)),
        Metric('needless_review_rate', '불필요한 확인 요청 비율 ((정답인데 표시됨 + 보류) / 정답이 값인 필드)',
               n(Outcome.CORRECT_FLAGGED) + held, value_total),
        Metric('candidate_hit_rate', '후보 포함률 (후보에 정답이 있는 보류 / 보류)', n(Outcome.HELD_CANDIDATE), held),
    ]


def flag_metrics(summary: VariantSummary) -> list[Metric]:
    return [
        Metric('kind_confusion', '종류 혼동 건수 (접수·도착·예약 시각을 바꿔 냄)', summary.flags['kind_confusion']),
        Metric('mixed', '섞임 오류 (다른 일정의 값을 가져옴)', summary.flags['mixed']),
        Metric('partial', '부분 일치로 틀린 건수 (정답으로 세지 않음)', summary.flags['partial']),
        Metric('missed_events', '누락 일정', summary.events['missed'], summary.events['truth']),
        Metric('spurious_events', '과잉 일정', summary.events['spurious']),
        Metric('ambiguous_events', '일정명을 못 써서 매칭하지 않은 정답 일정', summary.events['ambiguous']),
        Metric('false_rejection', '예약 문서를 범위밖으로 보낸 문서 수', summary.docs['false_rejection'], summary.docs['total']),
        Metric('wrong_in_scope', '범위밖 문서에서 일정을 만든 문서 수', summary.docs['wrong_in_scope'], summary.docs['total']),
        Metric('no_prediction', '결과가 없는 문서 수', summary.docs['no_prediction'], summary.docs['total']),
    ]
