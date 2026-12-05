import copy
from dataclasses import replace
import unittest
from unittest.mock import Mock, patch

from server.services.evidence_text import TablePosition
from server.services.interpretation_validation import EvidenceContext, check_event
from server.services.reservation_date import recover_event_date
from server.services import extraction_repair, preparation_matching as matching
from server.tests.test_evidence_text import item
from server.tests.test_plans import field, document, model_output, result
from server.tests.test_preparation_matching import candidate, request, proposal, sample_plan
from server.tests.test_common_preparations import common_plan, common_output


class ReservationDateTests(unittest.TestCase):
    def setUp(self):
        def cell(key, text, row, column, box, header=False):
            return item(key, text, box, kind='table_cell',
                table_position=TablePosition('table', 'columnHeader' if header else None, row, column))
        self.evidence = {
            'old': item('old', '진료일: 2027년 3월 2일', [.1,.1,.8,.15]),
            'nh': cell('nh', '진료과', 0, 0, [.1,.7,.4,.75], True),
            'dh': cell('dh', '진료일시', 0, 1, [.5,.7,.9,.75], True),
            'name': cell('name', '외과', 1, 0, [.1,.75,.4,.8]),
            'date': cell('date', '2027년 3월 17일', 1, 1, [.5,.75,.9,.8]),
        }
        self.event = {'kind': 'next_visit', 'basis': 'reservation', 'basis_evidence_ids': ['nh','dh','name'],
            'fields': {'department': field('외과', '외과', ['name']),
                       'date': field(None, None, [], 'needs_review', 'incomplete')}, 'times': []}

    def test_next_visit_uses_own_date_cell_not_current_visit_header(self):
        checked = check_event(EvidenceContext(self.evidence), self.event, path='events.0')
        self.assertEqual(checked['fields']['date']['value'], '2027-03-17')
        self.assertFalse(checked['fields']['date']['needs_review'])
        self.assertEqual(checked['times'], [])

    def test_other_row_other_table_expiry_and_ambiguous_dates_do_not_fill(self):
        for change in [dict(text=''), dict(text='2027년 3월 17일 또는 2027년 3월 18일'),
                       dict(table_position=TablePosition('other', None, 1, 1)),
                       dict(table_position=TablePosition('table', None, 2, 1)), dict(input_needs_review=True)]:
            evidence = {**self.evidence, 'date': replace(self.evidence['date'], **change)}
            self.assertIsNone(recover_event_date(evidence, self.event)['fields']['date']['value'])
        self.evidence['dh'].text = '결제기한'
        self.assertIsNone(recover_event_date(self.evidence, self.event)['fields']['date']['value'])

    def test_real_date_conflict_is_not_overwritten(self):
        self.event['fields']['date'] = field('2027-03-18', '2027년 3월 18일', ['date'], 'needs_review', 'conflict')
        self.assertEqual(recover_event_date(self.evidence, self.event), self.event)


class AutomaticLinkTests(unittest.TestCase):
    def test_current_document_can_link_aftercare_to_its_past_event(self):
        plan = common_plan()
        context = matching.build_context(plan, request(candidate('old', date='2026-01-01')))
        self.assertNotIn('old', [c['key'] for c in context['candidates']])
        later = request(candidate('old', date='2026-01-01'))
        later.today = __import__('datetime').date(2027, 1, 1)
        context = matching.build_context(plan, later)
        self.assertEqual(len(context['candidates']), 2)

    def test_visit_common_layout_connects_multiple_targets_but_not_unrelated_documents(self):
        plan = common_plan('방문 시 신분증을 가져오세요.')
        context = matching.build_context(plan, request())
        output = common_output(context, relations={'saved': 'unrelated'})
        output['instructions'][0]['scope_basis'] = 'document_layout'
        outcome = matching.validate_matches(plan, context, output)[0]
        self.assertEqual(outcome.status, 'automatic')
        self.assertEqual(len(outcome.targets), 2)
        output['instructions'][0]['matches'][-1]['relation'] = 'supported'
        self.assertNotEqual(matching.validate_matches(plan, context, output)[0].status, 'automatic')

    def test_layout_scope_does_not_make_fasting_or_conditional_guidance_common(self):
        for text, condition in [('금식은 6시간 필요합니다.', None), ('신분증을 가져오세요.', '진정 검사 대상자')]:
            plan = common_plan('방문 시 안내')
            plan.instructions[0].text, plan.instructions[0].condition = text, condition
            context = matching.build_context(plan, request())
            output = common_output(context, relations={'saved': 'unrelated'})
            output['instructions'][0]['scope_basis'] = 'document_layout'
            self.assertNotEqual(matching.validate_matches(plan, context, output)[0].status, 'automatic')

    def test_identified_exam_links_without_date(self):
        plan = sample_plan()
        context = matching.build_context(plan, request(candidate(date=None, confirmed=False, identity_confirmed=True)))
        outcome = matching.validate_matches(plan, context, proposal(context))[0]
        self.assertEqual(outcome.status, 'automatic')
        self.assertIsNone(context['candidates'][0]['date'])

    def test_one_named_visit_uses_single_scope_when_common_scope_is_unproven(self):
        plan = common_plan('검사 후 상담 안내')
        context = matching.build_context(plan, request())
        key = f'd:{plan.document_id}:ct'
        output = common_output(context, relations={c['key']: 'supported' if c['key'] == key else 'unrelated'
                                                   for c in context['candidates']})
        row = output['instructions'][0]
        row['scope_basis'] = 'document_layout'
        context['instructions'][0]['text'] = '검사 후 상담실로 오세요.'
        next(m for m in row['matches'] if m['key'] == key).update(target_quote='CT', evidence_id='ct')
        self.assertEqual(matching.validate_matches(plan, context, output)[0].status, 'automatic')
        for mode in ['different_date', 'duplicate_visit', 'unquoted_target']:
            ctx, out = copy.deepcopy(context), copy.deepcopy(output)
            if mode == 'different_date': ctx['instructions'][0]['text'] += ' 2027년 3월 17일 예약'
            if mode == 'duplicate_visit':
                ctx['candidates'].append(candidate('repeat', exam_name='CT').model_dump(mode='json'))
                out['instructions'][0]['matches'].append({'key':'repeat', 'relation':'unrelated'})
            if mode == 'unquoted_target': ctx['evidence']['ct']['text'] = '다른 안내'
            self.assertNotEqual(matching.validate_matches(plan, ctx, out)[0].status, 'automatic', mode)

    def test_specific_date_condition_still_requires_that_date(self):
        plan = sample_plan()
        plan.instructions[0].text = '2027년 3월 17일 검사 전 안내'
        context = matching.build_context(plan, request(candidate(date=None, confirmed=False, identity_confirmed=True)))
        self.assertEqual(matching.validate_matches(plan, context, proposal(context))[0].reason, 'date_conflict')

    def test_clinic_is_a_candidate_without_an_exam_name(self):
        plan = sample_plan()
        context = matching.build_context(plan, request(candidate(exam_name=None, department='외과',
            title='외과 진료', identity_confirmed=True)))
        context['evidence']['heading']['text'] = '외과 진료 안내'
        self.assertEqual(matching.validate_matches(plan, context, proposal(context, quote='외과 진료 안내'))[0].status, 'automatic')

    def test_other_exam_is_not_a_failed_link(self):
        plan = sample_plan()
        context = matching.build_context(plan, request(candidate(exam_name='위내시경')))
        output = proposal(context, {'saved': 'unrelated'})
        self.assertEqual(matching.validate_matches(plan, context, output)[0].status, 'not_applicable')
        output['instructions'][0]['target_quote'] = '가짜 제목'
        self.assertNotEqual(matching.validate_matches(plan, context, output)[0].status, 'not_applicable')

    def test_initial_automatic_link_does_not_prevent_excluding_an_unrelated_instruction(self):
        plan = sample_plan()
        context = matching.build_context(plan, request(candidate(exam_name='위내시경')))
        context['instructions'][0]['existing_keys'] = ['saved']
        outcome = matching.validate_matches(plan, context, proposal(context, {'saved':'unrelated'}))[0]
        self.assertEqual(outcome.status, 'not_applicable')
        self.assertTrue(outcome.evidence_ids)

    def test_possible_match_is_not_discarded(self):
        context = matching.build_context(sample_plan(), request())
        self.assertEqual(matching.validate_matches(sample_plan(), context, proposal(context, {'saved':'possible'}))[0].status, 'confirm')

    def test_named_matching_exam_is_not_discarded_by_an_unrelated_proposal(self):
        plan = sample_plan()
        context = matching.build_context(plan, request())
        self.assertNotEqual(matching.validate_matches(plan, context,
            proposal(context, {'saved': 'unrelated'}))[0].status, 'not_applicable')

    def test_missing_comparison_is_not_discarded(self):
        context = matching.build_context(sample_plan(), request(candidate(), candidate('second')))
        output = proposal(context, {'saved':'unrelated','second':'unrelated'})
        output['instructions'][0]['matches'].pop()
        self.assertEqual(matching.validate_matches(sample_plan(), context, output)[0].reason, 'incomplete_comparison')

    def test_a_different_department_does_not_make_a_visit_task_irrelevant(self):
        plan = sample_plan()
        context = matching.build_context(plan, request(candidate(exam_name=None, department='외과')))
        context['evidence']['heading']['text'] = '병리과 접수 및 대출'
        outcome = matching.validate_matches(plan, context, proposal(context, {'saved':'unrelated'},
            quote='병리과 접수 및 대출'))[0]
        self.assertNotEqual(outcome.status, 'not_applicable')


class SourceRepairTests(unittest.TestCase):
    def make_result(self):
        raw = model_output()
        raw['events'][0]['fields']['date'] = field(None, None, [], 'needs_review', 'incomplete')
        return result(document(), raw)

    def test_repair_fills_missing_date_with_existing_source_and_preserves_original(self):
        original = self.make_result()
        before = copy.deepcopy(original.output)
        wanted = extraction_repair.targets(original)
        rows = [{'path': r['path'], 'status':'unchanged', 'field':None, 'instruction':None} for r in wanted]
        date_row = next(r for r in rows if r['path'].endswith('.date'))
        date_row.update(status='replacement', field=field('2026-11-25','2026년 11월 25일',['E1']))
        updated, paths = extraction_repair.apply_repairs(original, wanted, {'repairs':rows})
        self.assertEqual(updated.output['events'][0]['fields']['date']['value'], '2026-11-25')
        self.assertIn(date_row['path'], paths)
        self.assertEqual(original.output, before)

    def test_repair_cannot_invent_date_or_source_or_patch_other_fields(self):
        original = self.make_result()
        wanted = extraction_repair.targets(original)
        for value, ids in [('2027-03-17',['E1']), ('2026-11-25',['missing'])]:
            rows = [{'path':r['path'], 'status':'unchanged', 'field':None, 'instruction':None} for r in wanted]
            next(r for r in rows if r['path'].endswith('.date')).update(status='replacement',
                field=field(value, '2026년 11월 25일', ids))
            updated, paths = extraction_repair.apply_repairs(original, wanted, {'repairs':rows})
            self.assertEqual(updated.output, original.output)
            self.assertEqual(paths, [])
        self.assertEqual(extraction_repair.apply_repairs(original, wanted, {'repairs':[]})[1], [])

    def test_explicit_conflicts_are_not_repair_candidates(self):
        original = self.make_result()
        original.output['events'][0]['fields']['date']['review_reason'] = 'conflict'
        self.assertFalse(any(r['path'].endswith('.date') for r in extraction_repair.targets(original)))

    def test_missing_date_cannot_borrow_another_appointment_date(self):
        original = self.make_result()
        original.output['events'].append(copy.deepcopy(original.output['events'][0]))
        original.output['events'][1]['event_id'] = 'a2'
        wanted = extraction_repair.targets(original)
        rows = [{'path':r['path'], 'status':'unchanged', 'field':None, 'instruction':None} for r in wanted]
        rows[0].update(status='replacement', field=field('2026-11-25','2026년 11월 25일',['E1']))
        updated, paths = extraction_repair.apply_repairs(original, wanted, {'repairs':rows})
        self.assertEqual(updated.output, original.output)
        self.assertFalse(paths)

    def test_repair_respects_budget_and_keeps_result_on_provider_failure(self):
        from openai import APIError
        import httpx
        original = replace(self.make_result(), image_pages=[1])
        client = Mock()
        unchanged, summary = extraction_repair.repair_extraction(original, document(), client,
            'test-model', timeout=2)
        self.assertIs(unchanged, original)
        self.assertEqual(summary['status'], 'time_budget')
        client.with_options.assert_not_called()
        client.with_options.return_value.chat.completions.create.side_effect = APIError(
            'temporary failure', request=httpx.Request('POST', 'https://example.invalid'), body=None)
        with patch('server.services.vision.build_messages', return_value=[
                {'content': ''}, {'content': []}]):
            unchanged, summary = extraction_repair.repair_extraction(original, document(), client,
                'test-model', timeout=30)
        self.assertIs(unchanged, original)
        self.assertEqual(summary['status'], 'unavailable')
        client.with_options.assert_called_once_with(timeout=30, max_retries=0)

    def test_malformed_repair_keeps_the_original_result(self):
        from types import SimpleNamespace
        original = replace(self.make_result(), image_pages=[1])
        client = Mock()
        client.with_options.return_value.chat.completions.create.return_value = SimpleNamespace(
            usage=SimpleNamespace(prompt_tokens=20, completion_tokens=2, total_tokens=22),
            choices=[SimpleNamespace(finish_reason='stop', message=SimpleNamespace(content='{broken', refusal=None))])
        with patch('server.services.vision.build_messages', return_value=[
                {'content': ''}, {'content': []}]):
            unchanged, summary = extraction_repair.repair_extraction(original, document(), client,
                'test-model', timeout=10)
        self.assertIs(unchanged, original)
        self.assertEqual(summary['status'], 'invalid_response')
        self.assertEqual(summary['usage']['total_tokens'], 22)
