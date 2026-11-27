"""Evidence roles for visit context, selected examinations and estimated clocks."""
import re

from .evidence_text import same_image
from .evidence_validation import dates_in, times_in


_CURRENT_DATE = re.compile(r'^(?:(?:현재|이번|오늘)\s*)?진료\s*(?:일자|일시|일)\s*[:：]?\s*')
_AFTER_VISIT = re.compile(r'(?:오늘\s*진료\s*후|진료\s*후\s*안내|외래\s*(?:진료\s*[·ㆍ/]?\s*)?검사\s*안내)')
_CLOCK = r'(?:(?:오전|오후|AM|PM)\s*)?\d{1,2}\s*(?::\s*\d{2}|시(?!\s*간)(?:\s*\d{1,2}\s*분|\s*반)?)'
_CLOCKS = re.compile(rf'{_CLOCK}(?:\s*(?:~|～|–|—|-|부터)\s*{_CLOCK}\s*(?:까지)?)?', re.I)
_ESTIMATE_BEFORE = re.compile(r'(?<![가-힣])(?:약|대략|대강|예상(?:\s*(?:시각|시간))?)\s*[:：]?\s*$', re.I)
_ESTIMATE_AFTER = re.compile(r'^\s*(?:(?:경|쯤)(?:에)?|정도|전후|예상)(?![가-힣])')


def estimated_clock(text: str, values: set[str]) -> bool:
    for match in _CLOCKS.finditer(text):
        if not (times_in(match.group()) & values):
            continue
        if (_ESTIMATE_BEFORE.search(text[:match.start()])
                or _ESTIMATE_AFTER.match(text[match.end():])):
            return True
    return False


def context_date_sources(evidence, field):
    """A current-visit header in an after-visit document is not a reservation."""
    value = field.get('value')
    sources = [evidence[key] for key in field.get('evidence_ids') or [] if key in evidence]
    if not value or not sources:
        return []
    anchors = [item for item in sources if item.kind != 'selection_mark'
               and _CURRENT_DATE.match(item.text.strip()) and dates_in(item.text) == {value}]
    if not anchors:
        return []
    # A separate explicit reservation date prevents treating the value as context only.
    if any(value in dates_in(item.text) and re.search(r'예약|다음\s*진료|검사\s*일', item.text)
           for item in sources):
        return []
    return [anchor for anchor in anchors if any(
        same_image(anchor, item) and _AFTER_VISIT.search(item.text) for item in evidence.values())]


def context_only_event(evidence, event) -> bool:
    fields = event.get('fields') or {}
    if event.get('kind') != 'clinic' or (fields.get('exam_name') or {}).get('value'):
        return False
    anchors = context_date_sources(evidence, fields.get('date') or {})
    if not anchors:
        return False
    # A distinct appointment clock may establish a real visit even in an after-visit form.
    return all(all(key in {item.short_id for item in anchors} for key in clock.get('evidence_ids') or [])
               for clock in event.get('times') or [])


def selected_exam_supported(evidence, event, threshold):
    ids = event.get('basis_evidence_ids') or []
    field = (event.get('fields') or {}).get('exam_name') or {}
    name_ids = field.get('evidence_ids') or []
    if not ids or any(key not in evidence for key in ids) or not name_ids:
        return False
    marks = [evidence[key] for key in ids if evidence[key].kind == 'selection_mark']
    names = [evidence[key] for key in name_ids if key in evidence and evidence[key].kind != 'selection_mark']
    def adjacent(mark, name):
        if not same_image(mark, name) or not mark.bbox or not name.bbox:
            return False
        left, top, right, bottom = name.bbox
        height = bottom - top
        mx = (mark.bbox[0] + mark.bbox[2]) / 2
        my = (mark.bbox[1] + mark.bbox[3]) / 2
        return height > 0 and left - 3 * height <= mx <= right and top - .3 * height <= my <= bottom + .3 * height

    return bool(marks and names) and all(
        mark.state == 'selected' and mark.selection_confidence is not None
        and threshold <= mark.selection_confidence <= 1
        and any(adjacent(mark, name) for name in names) for mark in marks)
