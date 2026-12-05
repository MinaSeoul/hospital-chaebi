"""Keep subordinate aftercare items with their grounded source section."""
from copy import deepcopy

from .preparation_phase import AFTERCARE, FOLLOWUP


def inherit_care_targets(context, output, decisions, quoted, category_of):
    """Share a validated target, never text or dates, within one explicit care section.

    The model identifies section membership. Source, heading, competing targets and
    conflicts are checked here; the normal validator still checks every resulting row.
    """
    result = deepcopy(output)
    items = {i['instruction_id']: i for i in context['instructions']}
    verdicts = {d.instruction_id: d for d in decisions}
    candidate_keys = {c['key'] for c in context['candidates']}
    groups = {}
    for row in result.get('instructions', []):
        item = items.get(row.get('instruction_id'))
        if not item or row.get('target_basis') != 'document_care' or row.get('care_phase') != 'after':
            continue
        sources = item['sources']
        eid, quote = row.get('phase_evidence_id'), row.get('phase_quote', '')
        category = category_of(row, context, item)
        if (len(sources) != 1 or category not in {'surgery', 'exam', 'admission'}
                or not quoted(context, item, eid, quote) or not AFTERCARE.search(quote)):
            continue
        # An explicit follow-up visit is a different target even on the same sheet.
        if FOLLOWUP.search(f"{item['text']} {item.get('condition') or ''}"):
            continue
        keys = [m.get('key') for m in row.get('matches', [])]
        if len(keys) != len(set(keys)) or set(keys) != candidate_keys:
            continue
        groups.setdefault((sources[0], eid, category), []).append(row)

    for rows in groups.values():
        anchors = [(row, verdicts[row['instruction_id']]) for row in rows
                   if verdicts[row['instruction_id']].status == 'automatic'
                   and len(verdicts[row['instruction_id']].targets) == 1]
        keys = {d.targets[0].key for _, d in anchors}
        # Do not resolve competing surgeries, repeat visits, or explicitly different targets by majority.
        supported = {m['key'] for row in rows for m in row['matches'] if m['relation'] == 'supported'}
        if len(keys) != 1 or not supported.issubset(keys):
            continue
        key = next(iter(keys))
        anchor = anchors[0][0]
        anchor_match = next(m for m in anchor['matches'] if m['key'] == key)
        for row in rows:
            decision = verdicts[row['instruction_id']]
            if decision.reason not in {'no_match', 'unclear_target'} or decision.status == 'unchanged':
                continue
            match = next(m for m in row['matches'] if m['key'] == key)
            if match['relation'] == 'conflict' or any(m['relation'] in {'supported', 'possible'} and m['key'] != key
                                                     for m in row['matches']):
                continue
            match.update(relation='supported', target_quote=anchor_match.get('target_quote', anchor.get('target_quote', '')),
                         evidence_id=anchor_match.get('evidence_id', anchor.get('evidence_id')))
    return result
