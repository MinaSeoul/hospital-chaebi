from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.evidence_text import TablePosition, cell_line_ids, instruction_sources
from server.services.instruction_validation import InstructionQuote, validate_instruction_quotes
from server.services.plan_builder import _Checker, build_plan
from server.services.vision import VisionResult, render_evidence
from server.tests.test_evidence_text import item, checked_instruction
from server.tests.test_instruction_headings import instruction
from server.tests.test_instruction_roles import LEGACY, event, plan
from server.tests.test_plans import field, model_output


class InstructionStructureTests(unittest.TestCase):
    def test_condition_list_keeps_all_clauses_in_source_order(self):
        text = '서류가 필요한 경우 진료 중 신청하세요. 다시 방문한 경우 비용이 발생합니다.'
        result = instruction([text], text, condition='서류가 필요한 경우; 다시 방문한 경우')
        self.assertFalse(result['needs_review'])
        self.assertEqual(result['text'], text)
        self.assertEqual(result['condition'], '서류가 필요한 경우; 다시 방문한 경우')
        for condition in ['다시 방문한 경우; 서류가 필요한 경우',
                          '서류가 필요하지 않은 경우; 다시 방문한 경우',
                          '서류가 필요한 경우; 다른 경우', '서류가 필요한 경우;']:
            self.assertTrue(instruction([text], text, condition=condition)['needs_review'])

    def test_partial_line_and_cell_keep_the_complete_cell(self):
        sources = {
            'E1': item('E1', '20-21', [.1, .2, .2, .24], handwritten=True),
            'E2': item('E2', '20-21 검사 안내', [.1, .2, .6, .25], kind='table_cell'),
        }
        before = deepcopy(sources)
        self.assertEqual(instruction_sources(sources, list(sources), .8), [('E2', '20-21 검사 안내')])
        self.assertEqual(sources, before)

    def test_cell_cannot_lose_its_exception_or_other_choice(self):
        sources = {
            'E1': item('E1', '물을 마시세요.', [.1, .2, .4, .23]),
            'E2': item('E2', '물을 마시세요. 단, 검사 전에는 금식하세요.', [.09, .19, .8, .3], kind='table_cell'),
        }
        partial = checked_instruction(sources, '물을 마시세요.')['instructions'][0]
        self.assertTrue(partial['needs_review'])
        full = checked_instruction(sources, sources['E2'].text)['instructions'][0]
        self.assertFalse(full['needs_review'])
        sources['E2'] = replace(sources['E2'], text=':unselected: 물을 마시세요. :selected: 금식하세요.')
        self.assertTrue(checked_instruction(sources, '물을 마시세요.')['instructions'][0]['needs_review'])

    def test_numbered_title_restores_the_complete_condition(self):
        title = '1. 검사 계획 및 안내 (대상자인 경우)'
        for condition in [None, '대상자', '대상자가 아닌 경우']:
            self.assertTrue(instruction([title, '예약증을 지참하세요.'], '예약증을 지참하세요.',
                                        condition=condition)['needs_review'])
        actual = instruction([title, '예약증을 지참하세요.'], '예약증을 지참하세요.', condition='대상자인 경우')
        self.assertFalse(actual['needs_review'])
        self.assertEqual(actual['text'], title + '\n예약증을 지참하세요.')

    def test_action_is_not_reclassified_as_a_heading(self):
        for heading in ['※ 약 복용을 중단하세요', '1. 당뇨 환자는 검사 안내', '※ 물을 마시지 마세요.']:
            self.assertTrue(instruction([heading, '예약증을 지참하세요.'], '예약증을 지참하세요.')['needs_review'])

    def test_partial_header_prefix_is_restored_once(self):
        for sources in [((0, '◆ 진료 후 가실 곳'), (1, '1'), (2, '원무수납창구')),
                        ((0, '◆ 진료 후 가실 곳'), (2, '원무수납창구'), (1, '1'))]:
            quote = InstructionQuote('1\n원무수납창구', sources, None, None, headers=frozenset({1}))
            self.assertEqual(validate_instruction_quotes([quote]), ['◆ 진료 후 가실 곳\n1\n원무수납창구'])

    def test_clinic_date_context_does_not_require_an_exam_name(self):
        sources = {'E1': item('E1', '진료일 2026-12-01', [.1, .1, .5, .15]),
                   'E2': item('E2', '예약증을 지참하세요.', [.1, .3, .7, .35])}
        target = event(); target['fields'] = {'date': field('2026-12-01', '2026-12-01', ['E1'])}
        actual = plan(sources=sources, events=[target], context=LEGACY, text=sources['E2'].text)['instructions'][0]
        self.assertFalse(actual['needs_review'])
        target['fields']['date']['value'] = '2026-12-02'
        self.assertTrue(plan(sources=sources, events=[target], context=['E1'], text=sources['E2'].text)['instructions'][0]['needs_review'])

    def aftercare(self, title, *, weak=None, reason='unclear_event_link'):
        body = '불편하면 병원에 문의하세요.'
        sources = {'E1': item('E1', title, [.1, .1, .7, .14]),
                   'E2': item('E2', body, [.1, .2, .7, .24], low_confidence_words=weak or [])}
        raw = dict(text=body, evidence_ids=['E1', 'E2'], condition='불편하면', applies_to=None,
                   category='caution', status='needs_review', review_reason=reason)
        output = model_output(doc_type='preparation_guide', events=[], contacts=[], instructions=[raw])
        return build_plan(plan_id='structure', results=[VisionResult('doc', output, sources)],
                          page_counts=[1], file_ids=[['page']]).instructions[0]

    def test_aftercare_does_not_require_future_appointment(self):
        actual = self.aftercare('검사 후 주의사항')
        self.assertFalse(actual.needs_review)
        self.assertEqual(actual.category, 'care')
        self.assertIsNone(actual.applies_to)
        self.assertEqual(actual.condition, '불편하면')
        for title in ['검사 전 주의사항', '※ 검사 후 다음 예약 안내']:
            self.assertTrue(self.aftercare(title).needs_review)

    def test_aftercare_keeps_uncertainty_and_conflict(self):
        self.assertEqual(self.aftercare('검사 후 주의사항', weak=['불편']).review_reason, 'low_confidence')
        self.assertEqual(self.aftercare('검사 후 주의사항', reason='conflict').review_reason, 'conflict')

    def test_presentation_noise_is_separate_from_meaningful_text(self):
        for text, weak, expected in [
            ('• 예약증을 지참하세요.', '•', False), ('진료후', '진', False), ('진료후', '후', True),
            ('검사전', '검', False), ('검사전', '전', True), ('가야할 곳(위치)', '위', False),
            ('4시간 금식!', '4', True), ('약을 먹지 마세요.', '약', True), ('약을 먹지 마세요.', '지', True),
            ('X-ray(일반할영)', '할', True), ('□ 약을 드세요.', '□', True), ('√ 금식하세요.', '√', True),
        ]:
            source = item('E1', text, [.1, .2, .8, .3], low_confidence_words=[weak])
            checker = _Checker({'E1': source})
            self.assertEqual(checker.weak_text(['E1'], text, require_all=True), expected, (text, weak))
        source = item('E1', '진료후', [.1, .2, .4, .3], handwritten=True, low_confidence_words=['진'])
        self.assertTrue(_Checker({'E1': source}).weak_text(['E1'], source.text, require_all=True))

    def test_model_input_keeps_text_and_exposes_table_geometry(self):
        sources = {'E1': item('E1', '물 금지', [.11, .21, .4, .24]),
                   'E2': item('E2', '물 금지', [.1, .2, .5, .25], kind='table_cell',
                              table_position=TablePosition('t1', 'columnHeader', 0, 2)),
                   'E3': item('E3', '물 금지', [.1, .5, .5, .55])}
        self.assertEqual(cell_line_ids(sources, sources['E2']), ['E1'])
        rendered = render_evidence(sources)
        self.assertIn('행 0, 열 2, 머리글, 포함 줄 E1', rendered)
        self.assertIn('물 금지', rendered)
        sources['E1'] = replace(sources['E1'], page=2)
        self.assertEqual(cell_line_ids(sources, sources['E2']), [])


if __name__ == '__main__':
    unittest.main()
