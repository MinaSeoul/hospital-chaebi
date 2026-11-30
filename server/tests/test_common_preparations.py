import copy
import unittest

from server.schemas.visit_plan import VisitPlan
from server.services import preparation_matching as matching
from server.tests.test_preparation_matching import candidate, request, sample_plan, proposal


def common_plan(quote='이 문서의 모든 검사 공통 안내', *, split=False, existing=False):
    data = sample_plan().model_dump(mode='json')
    data['document']['pages'] = [dict(number=1, masked_image_id='source-a_p01'),
                               dict(number=2, masked_image_id='source-b_p01' if split else 'source-a_p02')]
    data['evidence'] = [dict(id='heading', page=1, text=quote, bbox=[.1,.1,.8,.15], source='printed'),
        dict(id='body', page=1, text='신분증을 가져오세요.', bbox=[.1,.2,.8,.25], source='printed'),
        dict(id='ct', page=1, text='CT 2026년 12월 10일', bbox=[.1,.3,.8,.35], source='printed'),
        dict(id='mri', page=2, text='MRI 2026년 12월 11일', bbox=[.1,.3,.8,.35], source='printed')]
    data['events'] = []
    for eid, name, day in [('ct','CT','2026-12-10'), ('mri','MRI','2026-12-11')]:
        meta = dict(confidence=None, status='extracted', needs_review=False, review_reason=None, evidence_ids=[eid])
        data['events'].append(dict(event_id=eid, kind='exam', times=[], fields={
            'exam_name': dict(value=name, **meta), 'date': dict(value=day, **meta)}))
    data['instructions'] = [dict(data['instructions'][0], text='신분증을 가져오세요.', category='bring',
        evidence_ids=['body','heading'], applies_to=['ct'] if existing else None,
        status='extracted', needs_review=False, review_reason=None, review_details=None, condition=None)]
    return VisitPlan.model_validate_json(__import__('json').dumps(data))


def common_output(context, scope='document_common', relations=None):
    out = proposal(context, relations, context['evidence']['heading']['text'])
    for row in out['instructions']:
        row.update(scope=scope, scope_quote=context['evidence']['heading']['text'], scope_evidence_id='heading')
        for match in row['matches']:
            if scope in {'named_set', 'recurring'}:
                c = next(c for c in context['candidates'] if c['key'] == match['key'])
                match.update(target_quote=c['exam_name'], evidence_id='heading')
    return out


class CommonPreparationTests(unittest.TestCase):
    def test_masked_hospital_can_use_same_source_but_not_saved_or_other_sources(self):
        plan = common_plan()
        plan.document.hospital = None
        ctx = matching.build_context(plan, request(candidate('saved', exam_name='CT')))
        out = common_output(ctx, relations={'saved': 'unrelated'})
        self.assertEqual(matching.validate_matches(plan, ctx, out)[0].status, 'automatic')
        self.assertNotEqual(matching.validate_matches(plan, ctx, common_output(ctx))[0].status, 'automatic')
        plan = common_plan(split=True)
        plan.document.hospital = None
        ctx = matching.build_context(plan, request())
        out = common_output(ctx, relations={'saved': 'unrelated'})
        self.assertEqual(matching.validate_matches(plan, ctx, out)[0].reason, 'outside_document_scope')

    def test_document_common_uses_document_provenance_across_pages(self):
        plan = common_plan()
        ctx = matching.build_context(plan, request(candidate('saved', exam_name='CT')))
        output = common_output(ctx, relations={'saved': 'unrelated'})
        result = matching.validate_matches(plan, ctx, output)[0]
        self.assertEqual(result.status, 'automatic')
        self.assertEqual({t.key for t in result.targets}, {f'd:{plan.document_id}:ct', f'd:{plan.document_id}:mri'})
        self.assertIsNone(result.target_key)

    def test_document_common_cannot_spill_to_another_document_or_saved_schedule(self):
        for split, saved in [(True, []), (False, [candidate()])]:
            plan = common_plan(split=split)
            ctx = matching.build_context(plan, request(*saved) if saved else request())
            result = matching.validate_matches(plan, ctx, common_output(ctx))[0]
            self.assertNotEqual(result.status, 'automatic')
            self.assertEqual(result.reason, 'outside_document_scope')

    def test_explicit_bundle_common_connects_both_documents_not_saved(self):
        plan = common_plan('동봉된 모든 검사 예약 공통 안내', split=True)
        ctx = matching.build_context(plan, request())
        out = common_output(ctx, 'bundle_common', {'saved':'unrelated'})
        result = matching.validate_matches(plan, ctx, out)[0]
        self.assertEqual(result.status, 'automatic')
        self.assertEqual(len(result.targets), 2)

    def test_named_common_can_link_saved_different_procedures(self):
        plan = common_plan('CT와 MRI 검사 공통 준비 안내')
        plan.events = []
        ctx = matching.build_context(plan, request(candidate('ct', exam_name='CT'), candidate('mri', exam_name='MRI')))
        result = matching.validate_matches(plan, ctx, common_output(ctx, 'named_set'))[0]
        self.assertEqual({t.key for t in result.targets}, {'ct','mri'})
        self.assertEqual(result.status, 'automatic')

    def test_repeated_exam_requires_explicit_recurring_scope(self):
        for quote, kind, expected in [('MRI 검사 공통 준비 안내','named_set','confirm'),
                                      ('매 MRI 검사마다 공통 준비 안내','recurring','automatic')]:
            plan = common_plan(quote); plan.events = []
            ctx = matching.build_context(plan, request(candidate(), candidate('later', date='2026-12-20')))
            result = matching.validate_matches(plan, ctx, common_output(ctx, kind))[0]
            self.assertEqual(result.status, expected)

    def test_choices_exclusions_and_invented_scope_do_not_become_common(self):
        for quote in ['CT 또는 MRI 중 선택 공통 안내', 'CT 제외 모든 검사 공통 안내', '검사 준비 안내']:
            plan = common_plan(quote)
            ctx = matching.build_context(plan, request())
            result = matching.validate_matches(plan, ctx, common_output(ctx))[0]
            self.assertNotEqual(result.status, 'automatic')

    def test_common_expands_but_does_not_replace_existing_link(self):
        plan = common_plan(existing=True); before = plan.model_dump()
        ctx = matching.build_context(plan, request())
        out = common_output(ctx, relations={'saved':'unrelated'})
        self.assertEqual(len(matching.validate_matches(plan, ctx, out)[0].targets), 2)
        out['instructions'][0]['matches'][0]['relation'] = 'unrelated'
        self.assertEqual(matching.validate_matches(plan, ctx, out)[0].status, 'unchanged')
        self.assertEqual(plan.model_dump(), before)

    def test_same_upload_without_common_proof_remains_ambiguous(self):
        plan = common_plan('MRI 검사 준비 안내')
        ctx = matching.build_context(plan, request())
        self.assertNotEqual(matching.validate_matches(plan, ctx, proposal(ctx))[0].status, 'automatic')

    def test_condition_date_and_reading_warning_preserved(self):
        plan = common_plan()
        plan.instructions[0].condition = '오후 검사 대상'
        plan.instructions[0].needs_review = True
        plan.instructions[0].review_reason = 'low_confidence'
        ctx = matching.build_context(plan, request())
        out = common_output(ctx, relations={'saved':'unrelated'})
        self.assertEqual(matching.validate_matches(plan, ctx, out)[0].reason, 'time_condition')
        self.assertTrue(plan.instructions[0].needs_review)

    def test_omitted_and_possible_candidate_never_silently_truncated(self):
        plan = common_plan()
        ctx = matching.build_context(plan, request())
        out = common_output(ctx, relations={'saved':'possible'})
        self.assertEqual(matching.validate_matches(plan, ctx, out)[0].status, 'confirm')
        out['instructions'][0]['matches'].pop()
        self.assertEqual(matching.validate_matches(plan, ctx, out)[0].reason, 'incomplete_comparison')

    def test_each_target_uses_its_own_date_evidence(self):
        plan = common_plan('CT와 MRI 검사 공통 준비 안내'); plan.events = []
        ctx = matching.build_context(plan, request(candidate('ct', exam_name='CT'), candidate('mri', exam_name='MRI')))
        out = common_output(ctx, 'named_set')
        for match in out['instructions'][0]['matches']:
            match.update(date_quote=ctx['evidence'][match['key']]['text'], date_evidence_id=match['key'])
        self.assertEqual(matching.validate_matches(plan, ctx, out)[0].reason, 'date_conflict')


if __name__ == '__main__':
    unittest.main()
