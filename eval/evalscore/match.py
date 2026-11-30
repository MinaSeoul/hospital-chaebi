"""정답 일정 ↔ 예측 일정 매칭 (채점 기준 설계 3.1)."""
from dataclasses import dataclass, field

from .model import PredEvent, TruthEvent
from .normalize import TruthKind, is_partial

NAME_EXACT = 4
NAME_PARTIAL = 2
DATE_SAME = 2
APPT_SAME = 2
DIVISION_SAME = 1

_NEXT_VISIT_DIVISION = '다음 예약'
_DP_LIMIT = 12  # 예측 일정이 이보다 많으면 최적 대신 점수순 탐욕으로 매칭


@dataclass
class MatchResult:
    pairs: list[tuple[int, int]] = field(default_factory=list)  # (정답 인덱스, 예측 인덱스)
    unmatched_truth: list[int] = field(default_factory=list)     # 누락 일정
    unmatched_pred: list[int] = field(default_factory=list)      # 과잉 일정
    ambiguous_truth: list[int] = field(default_factory=list)     # 일정명을 못 써서 구별되지 않아 매칭하지 않은 정답


def name_usable(truth: TruthEvent) -> bool:
    return truth.name.kind is TruthKind.VALUE and bool(truth.name.norm)


def pair_score(truth: TruthEvent, pred: PredEvent) -> tuple[int, int]:
    """(점수, 근거 수). 일정명·날짜·예약 시각 중 하나도 맞지 않으면 근거 수가 0이다."""
    score, signals = 0, 0
    if name_usable(truth) and pred.name.norm:
        if pred.name.norm == truth.name.norm:
            score, signals = score + NAME_EXACT, signals + 1
        elif is_partial(pred.name.norm, truth.name.norm):
            score, signals = score + NAME_PARTIAL, signals + 1
    if truth.date.kind is TruthKind.VALUE and pred.date.norm and pred.date.norm == truth.date.norm:
        score, signals = score + DATE_SAME, signals + 1
    if truth.appt.kind is TruthKind.VALUE and pred.appt.norm and pred.appt.norm == truth.appt.norm:
        score, signals = score + APPT_SAME, signals + 1
    if signals:
        next_visit = truth.division == _NEXT_VISIT_DIVISION
        if next_visit == (pred.kind == 'next_visit') and (truth.division or pred.kind):
            score += DIVISION_SAME
    return score, signals


def match_events(truths: list[TruthEvent], preds: list[PredEvent]) -> MatchResult:
    n, m = len(truths), len(preds)
    scores = [[0] * m for _ in range(n)]
    for i, truth in enumerate(truths):
        for j, pred in enumerate(preds):
            score, signals = pair_score(truth, pred)
            scores[i][j] = score if signals else 0

    # 정답의 일정명을 쓸 수 없으면(가림 등) 날짜·시각만으로 구별해야 한다. 같은 점수의 후보가 둘 이상이면 매칭하지 않는다.
    ambiguous: list[int] = []
    for i, truth in enumerate(truths):
        if name_usable(truth) or not any(scores[i]):
            continue
        best = max(scores[i])
        tied = [j for j in range(m) if scores[i][j] == best]
        if len(tied) >= 2:
            for j in tied:
                scores[i][j] = 0
            ambiguous.append(i)

    pairs = _assign(scores, n, m)
    matched_t = {i for i, _ in pairs}
    matched_p = {j for _, j in pairs}
    return MatchResult(
        pairs=sorted(pairs),
        unmatched_truth=[i for i in range(n) if i not in matched_t],
        unmatched_pred=[j for j in range(m) if j not in matched_p],
        ambiguous_truth=ambiguous,
    )


def _assign(scores: list[list[int]], n: int, m: int) -> list[tuple[int, int]]:
    if n == 0 or m == 0:
        return []
    if m <= _DP_LIMIT:
        return _assign_optimal(scores, n, m)
    return _assign_greedy(scores, n, m)


def _assign_optimal(scores, n, m):
    """정답 하나씩 보며 예측 일정 집합(비트마스크)을 상태로 하는 최적 1:1 매칭. 동점이면 앞쪽 일정을 우선한다."""
    from functools import lru_cache

    @lru_cache(maxsize=None)
    def best(i: int, used: int) -> tuple[int, tuple]:
        if i == n:
            return 0, ()
        top_score, top_pairs = best(i + 1, used)  # i번째 정답을 매칭하지 않는 경우
        for j in range(m):
            if used & (1 << j) or scores[i][j] <= 0:
                continue
            sub_score, sub_pairs = best(i + 1, used | (1 << j))
            total = sub_score + scores[i][j]
            if total > top_score:
                top_score, top_pairs = total, ((i, j),) + sub_pairs
        return top_score, top_pairs

    return list(best(0, 0)[1])


def _assign_greedy(scores, n, m):
    cells = sorted(((scores[i][j], i, j) for i in range(n) for j in range(m) if scores[i][j] > 0),
                   key=lambda c: (-c[0], c[1], c[2]))
    used_t, used_p, pairs = set(), set(), []
    for _, i, j in cells:
        if i in used_t or j in used_p:
            continue
        used_t.add(i)
        used_p.add(j)
        pairs.append((i, j))
    return pairs
