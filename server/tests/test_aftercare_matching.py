"""Two source documents: postoperative care and a separate follow-up booking."""
import json
import unittest

from server.schemas.visit_plan import VisitPlan
from server.schemas.preparation_links import LinkRequest
from server.services import preparation_matching as matching
from server.tests.test_common_preparations import common_plan
from server.tests.test_preparation_matching import candidate, proposal


def postop_plan():
    data = common_plan(split=True).model_dump(mode='json')
    data['document']['hospital'] = '검증병원'
    data['document']['doc_type'] = 'clinic_appointment'
    lines = [
        ('operation', 1, '백내장 수술 후 안내'),
        ('care', 1, '수술 부위를 손으로 만지지 마세요.'),
        ('care2', 1, '불편한 증상이 있으면 안내문에 적힌 연락처로 문의하세요.'),
        ('followup', 2, '다음 안과 외래 진료 예약: 2026년 12월 12일 10:00'),
        ('bring', 2, '다음 안과 외래 진료 시 예약 안내지를 가져오세요.'),
    ]
    data['evidence'] = [dict(id=key, page=page, text=text, bbox=[.1,.1,.8,.2], source='printed')
                        for key, page, text in lines]
    meta = dict(confidence=None, status='extracted', needs_review=False, review_reason=None, evidence_ids=['followup'])
    data['events'] = [dict(event_id='followup', kind='next_visit', times=[dict(kind='appointment', start='10:00',
        end=None, raw_text='10:00', **meta)], fields={
        'exam_name': dict(value='안과 외래 진료', **meta), 'department': dict(value='안과', **meta),
        'date': dict(value='2026-12-12', **meta)})]
    template = data['instructions'][0]
    data['instructions'] = [dict(template, instruction_id=key, text=text, category=category,
        evidence_ids=[key, heading], applies_to=None, condition=None, review_details=None)
        for key, text, category, heading in [
            ('care', lines[1][2], 'care', 'operation'), ('care2', lines[2][2], 'caution', 'operation'),
            ('bring', lines[4][2], 'bring', 'followup')]]
    return VisitPlan.model_validate_json(json.dumps(data))


def past_surgery(key='past', **changes):
    return candidate(key, **dict(dict(title='백내장 수술', exam_name='백내장 수술', date='2026-12-01'), **changes))


def postop_request(*candidates):
    return LinkRequest(today='2026-12-05', candidates=list(candidates or [past_surgery()]))


def postop_output(context, target='past'):
    out = proposal(context)
    for row in out['instructions']:
        after = row['instruction_id'] != 'bring'
        eid = 'operation' if after else 'followup'
        row.update(target_quote=context['evidence'][eid]['text'], evidence_id=eid, scope='single',
                   scope_quote='', scope_evidence_id=None, scope_basis='explicit',
                   care_phase='after' if after else 'visit',
                   phase_quote=context['evidence']['operation']['text'] if after else '',
                   phase_evidence_id='operation' if after else None)
        for match in row['matches']:
            match['relation'] = 'supported' if match['key'] == (target if after else f"d:{context['plan_id']}:followup") else 'unrelated'
    return out


class AftercareMatchingTests(unittest.TestCase):
    def test_past_surgery_and_new_followup_remain_separate(self):
        plan = postop_plan(); before = plan.model_dump()
        ctx = matching.build_context(plan, postop_request())
        results = matching.validate_matches(plan, ctx, postop_output(ctx))
        self.assertEqual([r.status for r in results], ['automatic'] * 3)
        self.assertEqual([r.target_key for r in results], ['past', 'past', f'd:{plan.document_id}:followup'])
        self.assertEqual(plan.model_dump(), before)

    def test_aftercare_cannot_target_followup_even_when_model_says_supported(self):
        plan = postop_plan(); ctx = matching.build_context(plan, postop_request())
        out = postop_output(ctx, f'd:{plan.document_id}:followup')
        self.assertEqual(matching.validate_matches(plan, ctx, out)[0].reason, 'aftercare_target_mismatch')

    def test_manual_followup_with_surgery_word_is_not_the_surgery(self):
        plan = postop_plan()
        ctx = matching.build_context(plan, postop_request(past_surgery('clinic', title='백내장 수술 후 외래', exam_name='백내장 수술 후 외래', date='2026-12-12')))
        self.assertEqual(matching.validate_matches(plan, ctx, postop_output(ctx, 'clinic'))[0].reason, 'aftercare_target_mismatch')

    def test_old_wrong_followup_link_is_corrected_without_changing_source(self):
        plan = postop_plan(); plan.instructions[0].applies_to = ['followup']
        ctx = matching.build_context(plan, postop_request())
        self.assertEqual(matching.validate_matches(plan, ctx, postop_output(ctx))[0].target_key, 'past')
        self.assertEqual(plan.instructions[0].applies_to, ['followup'])
        out = postop_output(ctx, f'd:{plan.document_id}:followup')
        decision = matching.validate_matches(plan, ctx, out)[0]
        self.assertNotEqual(decision.status, 'unchanged')
        self.assertEqual(decision.reason, 'aftercare_target_mismatch')

    def test_future_visit_and_preparation_cannot_target_past_surgery(self):
        plan = postop_plan(); ctx = matching.build_context(plan, postop_request())
        out = postop_output(ctx)
        row = out['instructions'][2]
        for m in row['matches']: m['relation'] = 'supported' if m['key'] == 'past' else 'unrelated'
        self.assertEqual(matching.validate_matches(plan, ctx, out)[2].reason, 'aftercare_required')
        plan.instructions[0].text = '수술 전 안내문에 적힌 준비물을 챙기세요.'
        ctx = matching.build_context(plan, postop_request())
        self.assertEqual(matching.validate_matches(plan, ctx, postop_output(ctx))[0].reason, 'aftercare_required')

    def test_existing_surgery_and_wrong_outpatient_link_keep_only_surgery(self):
        plan = postop_plan()
        operation = plan.events[0].model_copy(deep=True)
        operation.event_id, operation.kind = 'operation', 'other'
        operation.fields.exam_name.value = '백내장 수술'
        operation.fields.date.value = '2026-12-01'
        plan.events.append(operation)
        plan.instructions[0].applies_to = ['operation', 'followup']
        ctx = matching.build_context(plan, LinkRequest(today='2026-12-05', candidates=[]))
        key = f'd:{plan.document_id}:operation'
        decision = matching.validate_matches(plan, ctx, postop_output(ctx, key))[0]
        self.assertEqual((decision.status, decision.target_key), ('automatic', key))

    def test_aftercare_needs_real_local_phase_evidence(self):
        plan = postop_plan(); ctx = matching.build_context(plan, postop_request())
        for updates in [dict(phase_quote='없는 수술 후 안내'), dict(phase_evidence_id='followup'),
                        dict(phase_quote='백내장', phase_evidence_id='operation'), dict(care_phase='before')]:
            out = postop_output(ctx); out['instructions'][0].update(updates)
            self.assertNotEqual(matching.validate_matches(plan, ctx, out)[0].status, 'automatic')
        out = postop_output(ctx)
        out['instructions'][2].update(care_phase='after', phase_quote='백내장 수술 후 안내', phase_evidence_id='operation')
        self.assertEqual(matching.validate_matches(plan, ctx, out)[2].reason, 'unproven_aftercare')

    def test_repeated_surgeries_need_date_not_nearest(self):
        plan = postop_plan()
        ctx = matching.build_context(plan, postop_request(past_surgery(), past_surgery('older', date='2026-11-01')))
        self.assertEqual(matching.validate_matches(plan, ctx, postop_output(ctx))[0].reason, 'multiple_candidates')
        # A source date identifies the operation, not the following outpatient visit.
        plan.evidence[0].text += ' (수술일 2026년 12월 1일)'
        ctx = matching.build_context(plan, postop_request(past_surgery(), past_surgery('older', date='2026-11-01')))
        self.assertEqual(matching.validate_matches(plan, ctx, postop_output(ctx))[0].target_key, 'past')

    def test_other_hospital_and_excluded_past_surgery_not_compared(self):
        plan = postop_plan()
        req = postop_request(past_surgery(), past_surgery('other', hospital='다른병원'))
        req.excluded_keys = ['past']
        ctx = matching.build_context(plan, req)
        self.assertEqual([c['key'] for c in ctx['candidates']], [f'd:{plan.document_id}:followup'])

    def test_past_record_does_not_make_future_preparation_ambiguous_in_mixed_document(self):
        plan = postop_plan()
        plan.evidence[0].text = 'MRI 검사 전 준비 안내'
        plan.instructions[0].text = '검사 전 안내문을 가져오세요.'
        req = postop_request(past_surgery('old', title='MRI', exam_name='MRI'),
                             past_surgery('new', title='MRI', exam_name='MRI', date='2026-12-10'))
        ctx = matching.build_context(plan, req)
        out = postop_output(ctx, 'new'); out['instructions'][0].update(care_phase='before', phase_quote='', phase_evidence_id=None)
        self.assertEqual(matching.validate_matches(plan, ctx, out)[0].target_key, 'new')


if __name__ == '__main__':
    unittest.main()
