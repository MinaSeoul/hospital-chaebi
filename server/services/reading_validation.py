"""OCR uncertainty and custom-extraction scores for cited source text."""
import re
import unicodedata
from dataclasses import dataclass

from .evidence_text import EvidenceStructure, _box, overlapping_text
from .evidence_validation import dates_for_quote
from .reading_materiality import material_reading
from .reading_uncertainty import affects_quote, presentation_token
from .text_presentation import comparison_text
from .validation_result import IssueKind
from .vision import EvidenceItem
from .visual_reading import confirms_quote, disagreement_affects, observation

REVIEW_THRESHOLD = 0.8
_TIME = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
_SPACES = re.compile(r'\s+')
_CUSTOM_FIELD_TARGET = {
    'appointment_date': 'date', 'department': 'department', 'exam_name': 'exam_name',
    'location': 'location', 'appointment_time': 'appointment', 'arrival_time': 'arrive_by',
}

def _norm(text: str | None) -> str:
    return _SPACES.sub('', text or '').casefold()

def _digits(text: str | None) -> str:
    return re.sub(r'\D', '', text or '')

def _hhmm(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if re.fullmatch(r'\d{1}:\d{2}', value):
        value = '0' + value
    if re.fullmatch(r'\d{2}:\d{2}:\d{2}', value):
        value = value[:5]
    return value if _TIME.fullmatch(value) else '__invalid__'


class ReadingValidator:
    def __init__(self, evidence, *, image_pages=()):
        self.evidence = evidence
        self.structure = EvidenceStructure(evidence)
        self.image_pages = frozenset(image_pages or ())

    def assess(self, ids, text, value=None, target=None, *, require_all=False, review_ids=None, decoration_ids=()):
        text = text or value
        confidence = self.confidence(target, value)
        reading_ids = [key for key in (ids if review_ids is None else review_ids)
                       if self.evidence[key].kind != 'selection_mark']
        weak = self.weak_text(ids, text, value, target, require_all=require_all, decoration_ids=decoration_ids)
        independent = any(self.evidence[key].kind != 'custom_field'
                          and not self.evidence[key].input_needs_review
                          and _norm(text) and _norm(text) in _norm(self.evidence[key].text)
                          for key in reading_ids) and not weak
        return ReadingAssessment(
            confidence=confidence,
            incomplete=any(self.evidence[i].input_needs_review for i in reading_ids),
            custom_low=confidence is not None and confidence < REVIEW_THRESHOLD and not independent,
            weak_text=weak,
            disagreement=any(disagreement_affects(item, quote) for item, quote in self.reading_sources(reading_ids, text)),
            uncertain=any((record := observation(item)) and record['status'] == 'uncertain'
                          for item, _ in self.reading_sources(reading_ids, text)),
        )

    def reading_sources(self, ids, quote):
        for key in ids:
            item = self.evidence[key]
            yield item, quote
            for line in self.structure.lines.get(key, []):
                # 큰 표 칸을 인용했어도 실제 사용한 줄의 판독 충돌은 놓치지 않는다.
                if _norm(line.text) and _norm(line.text) in _norm(quote):
                    yield line, line.text

    def _ordinary_image_quote(self, ids, text, *, target=None, category=None,
                              condition=None, require_all=False, decoration_ids=()):
        """An extracted exact image-backed quote may retain a score as diagnostics.

        All semantic and source checks run before this gate. Missing images,
        incomplete/handwritten sources and partial instruction coverage cannot
        use it. Actual rereading uncertainty is handled independently above it.
        """
        if material_reading(text, target=target, category=category, condition=condition):
            return False
        quote = comparison_text(text or '')
        if not quote:
            return False
        sources = [self.evidence[key] for key in ids if self.evidence[key].kind != 'selection_mark']
        # Arrows, choices and mathematical symbols are not ordinary prose.
        # Only the existing position-aware decoration proof may dismiss them.
        for source in sources:
            for index, word in enumerate(source.low_confidence_words):
                if _norm(word) not in _norm(text) or not affects_quote(source, index, word, text):
                    continue
                if any(unicodedata.category(char).startswith('S')
                       and not presentation_token(source, char, labels=False,
                                                  visual=source.short_id in decoration_ids)
                       for char in word):
                    return False
        def eligible(source):
            return (source.kind in {'line', 'table_cell'} and source.page in self.image_pages
                    and not source.handwritten and not source.input_needs_review and _box(source) is not None)
        if not require_all:
            return any(eligible(source) and quote in comparison_text(source.text) for source in sources)
        if not sources or not all(eligible(source) for source in sources):
            return False
        # Duplicate line/cell views are one proof. Every other source must be
        # present in the complete instruction; no condition may be shortened.
        proofs = dict.fromkeys((self.structure.units[source.short_id], comparison_text(source.text))
                               for source in sources)
        return quote == ''.join(text for _, text in proofs)

    def apply_score(self, decision, ids, target, value, text):
        assessment = self.assess(ids, text, value, target)
        assessment.observe(decision, ids)
        if decision.status != 'extracted':
            return None
        if assessment.incomplete:
            decision.require(IssueKind.READING, 'source_incomplete', 'insufficient_evidence', ids)
        elif assessment.disagreement:
            decision.require(IssueKind.READING, 'reading_disagreement', 'conflict', ids)
        elif assessment.uncertain:
            decision.require(IssueKind.READING, 'visual_reading_uncertain', 'illegible', ids)
        elif assessment.custom_low and not self._ordinary_image_quote(ids, text or value, target=target):
            decision.require(IssueKind.READING, 'custom_low_confidence', 'low_confidence', ids)
        elif assessment.weak_text and not self._ordinary_image_quote(ids, text or value, target=target):
            decision.require(IssueKind.READING, 'ocr_low_confidence', 'low_confidence', ids)
        return assessment.confidence

    def apply_text(self, decision, ids, text, *, require_all=False, review_ids=None, decoration_ids=(),
                   category=None, condition=None):
        assessment = self.assess(ids, text, require_all=require_all, review_ids=review_ids, decoration_ids=decoration_ids)
        assessment.observe(decision, ids)
        if assessment.incomplete:
            decision.require(IssueKind.READING, 'source_incomplete', 'insufficient_evidence', ids, preserve_reason=True)
        elif decision.status == 'extracted' and assessment.disagreement:
            decision.require(IssueKind.READING, 'reading_disagreement', 'conflict', ids)
        elif decision.status == 'extracted' and assessment.uncertain:
            decision.require(IssueKind.READING, 'visual_reading_uncertain', 'illegible', ids)
        elif (decision.status == 'extracted' and assessment.weak_text
              and not self._ordinary_image_quote(ids, text, category=category, condition=condition,
                                                require_all=require_all, decoration_ids=decoration_ids)):
            decision.require(IssueKind.READING, 'ocr_low_confidence', 'low_confidence', ids)

    def confidence(self, target: str, value: str | None) -> float | None:
        """같은 필드·같은 값을 커스텀 모델이 뽑았으면 그 실제 점수. 모델이 인용하지 않았어도 찾는다."""
        if value is None:
            return None
        for item in self.evidence.values():
            if item.kind != 'custom_field' or _CUSTOM_FIELD_TARGET.get(item.field_name or '') != target:
                continue
            candidate = item.field_value
            if target in {'appointment', 'arrive_by'}:
                candidate = _hhmm(candidate)
            if item.confidence is not None and _norm(candidate) == _norm(value):
                return item.confidence
        return None

    def weak_text(self, ids: list[str], text: str | None, value: str | None = None,
                  target: str | None = None, *, require_all: bool = False, decoration_ids=()) -> bool:
        """값을 입증하는 원문을 기준으로 단어 경고를 확인한다."""
        haystack = _norm(text)
        if not haystack:
            return False
        textual = [self.evidence[i] for i in ids if self.evidence[i].kind != 'selection_mark']
        value_text = _norm(value)
        reading_text = haystack
        labels = {'hospital': ('병원명', '의료기관명'), 'department': ('진료과', '진료과명'),
                  'exam_name': ('검사명', '검사종류'), 'location': ('장소', '검사장소', '진료장소')}
        if value_text and target in labels and haystack.endswith(value_text):
            prefix = haystack[:-len(value_text)].rstrip(':：')
            if prefix in labels[target]:
                reading_text = value_text

        def weak(item: EvidenceItem) -> bool:
            if confirms_quote(item, reading_text, require_all=require_all):
                return False
            return any((_norm(word) in reading_text or (value_text and _norm(word) in value_text)
                       or (value and re.fullmatch(r'[\d\s년월일시분:./()-]+', word)
                       and _digits(word) and _digits(word) in _digits(value)))
                       and affects_quote(item, index, word, reading_text)
                       for index, word in enumerate(item.low_confidence_words) if _norm(word)
                       and not presentation_token(item, word, index=index, labels=require_all,
                                                  visual=item.short_id in decoration_ids))
        if require_all:
            return any(weak(item) for item in textual)
        supporting = [item for item in textual if haystack in _norm(item.text)]
        if target == 'date' and value:
            supporting = [item for item in supporting if dates_for_quote(item.text, text) == {value}]
        elif target in {'hospital', 'department', 'exam_name', 'location'} and value_text:
            supporting = [item for item in supporting if value_text in _norm(item.text)]
        if supporting:
            # 같은 문구가 선명하게 반복된 경우, 흐린 로고까지 함께 인용해도 값을 지우지 않는다.
            return all(weak(item) or any(weak(other) and overlapping_text(item, other)
                                       for other in textual if other is not item) for item in supporting)
        return any(weak(item) for item in textual)


@dataclass(frozen=True)
class ReadingAssessment:
    confidence: float | None
    incomplete: bool
    custom_low: bool
    weak_text: bool
    disagreement: bool = False
    uncertain: bool = False

    def observe(self, decision, ids):
        for failed, code in ((self.incomplete, 'source_incomplete'),
                             (self.custom_low, 'custom_low_confidence'),
                             (self.weak_text, 'ocr_low_confidence'),
                             (self.disagreement, 'reading_disagreement'),
                             (self.uncertain, 'visual_reading_uncertain')):
            if failed:
                decision.observe(IssueKind.READING, code, ids)
