"""Ground the before/after relationship without inferring medical instructions."""
import re


AFTERCARE = re.compile(r'(?:수술|시술|검사|마취|퇴원|귀가)\s*후|퇴원\s*(?:안내|주의|생활)|회복기')
BEFORE = re.compile(r'(?:수술|시술|검사|마취)\s*전')
FOLLOWUP = re.compile(r'외래(?!\s*(?:수술|시술))|진료|재진|초진|상담|결과\s*확인')


def has_aftercare(items, evidence):
    return any(i.category == 'care' for i in items) or any(AFTERCARE.search(e.text) for e in evidence)


def is_past(target, context):
    return bool(target.get('date') and context.get('today') and target['date'] < context['today'])


def phase_problem(target, row, context, item, quoted):
    """Past appointments require a grounded aftercare phase, never mere proximity."""
    after = row.get('care_phase') == 'after'
    past_saved = is_past(target, context) and target['key'] not in context['event_context']
    if not after:
        return 'aftercare_required' if past_saved else None
    quote, eid = row.get('phase_quote', ''), row.get('phase_evidence_id')
    if not quoted(context, item, eid, quote) or not AFTERCARE.search(quote):
        return 'unproven_aftercare'
    # A general aftercare heading cannot turn an explicit pre-procedure item into aftercare.
    text = f"{item['text']} {item.get('condition') or ''}"
    if BEFORE.search(text) and not AFTERCARE.search(text):
        return 'aftercare_required'
    origin = context['event_context'].get(target['key'], {})
    name = target.get('exam_name') or target.get('title') or ''
    if origin.get('kind') in {'clinic', 'next_visit'} or FOLLOWUP.search(name):
        return 'aftercare_target_mismatch'
    if not target.get('exam_name'):
        return 'aftercare_target_mismatch'
    return None
