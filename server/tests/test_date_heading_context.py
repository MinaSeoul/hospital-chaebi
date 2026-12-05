"""A guide printed under its visit's date line keeps its content when only that date needs review."""
from dataclasses import replace
import unittest

from server.services.plan_builder import build_plan
from server.services.vision import VisionResult
from server.tests.test_instruction_stages import fixture
from server.tests.test_plans import model_output
from server.tests.test_temporal_source_context import make


def surgery(heading='☆ 수술일 /2월 8일'):
    sources, events, raw = fixture()
    event = events[0]
    event.update(kind='other', basis=None, basis_evidence_ids=[])
    sources['D'] = replace(sources['D'], text=heading, low_confidence_words=[])
    event['fields'] = {'date': dict(value=None, raw_text=heading.split(' ', 2)[-1], evidence_ids=['D'],
                                    status='needs_review', review_reason='incomplete',
                                    candidates=[], selection_ids=[])}
    event['times'] = []
    sources['B'] = replace(sources['B'], text='✔ 마스크 반드시 착용해주세요')
    raw.update(text=sources['B'].text, category='caution', applies_to=['mri'],
               context_evidence_ids=['D'], evidence_ids=['B', 'D'], selection_ids=[])
    return sources, event, raw


class DateHeadingContextTests(unittest.TestCase):
    def test_unsettled_visit_date_stays_on_the_event_only(self):
        for heading in ['☆ 수술일 /2월 8일', '☆ 수술일 12월 8일', '검사일: 12/8', '12월 8일 (월)']:
            plan = make(*surgery(heading))
            guide, date = plan['instructions'][0], plan['events'][0]['fields']['date']
            self.assertFalse(guide['needs_review'], heading)
            self.assertEqual(guide['applies_to'], ['a1'], heading)
            self.assertTrue(date['needs_review'], heading)
            self.assertIsNone(date['value'], heading)

    def test_prose_print_dates_and_settled_or_disputed_dates_keep_the_warning(self):
        for heading in ['☆ 금식시간: 오전 8시', '출력일: 12/8', '수술일 12월 8일 물도 드시면 안 됩니다']:
            self.assertTrue(make(*surgery(heading))['instructions'][0]['needs_review'], heading)
        for change in ['value', 'conflict', 'candidates', 'handwritten', 'partial_page']:
            sources, event, raw = surgery()
            date = event['fields']['date']
            if change == 'value': date.update(value='2026-12-09', status='extracted', review_reason=None)
            if change == 'conflict': date['review_reason'] = 'conflict'
            if change == 'candidates': date['candidates'] = [
                dict(value='2026-12-08', raw_text='12월 8일', evidence_ids=['D']),
                dict(value='2026-02-08', raw_text='2월 8일', evidence_ids=['D'])]
            if change == 'handwritten': sources['D'] = replace(sources['D'], handwritten=True)
            if change == 'partial_page': sources['D'].input_needs_review = True
            self.assertTrue(make(sources, event, raw)['instructions'][0]['needs_review'], change)

    def test_other_visits_date_line_is_not_borrowed(self):
        sources, event, raw = surgery()
        other = fixture()[1][1]
        other['fields']['date'] = dict(event['fields']['date'], evidence_ids=['C'])
        raw['applies_to'] = ['ct']
        result = VisionResult('doc', model_output(events=[event, other], instructions=[raw], contacts=[],
                                                  selections=[]), sources, image_pages=[1])
        guide = build_plan('plan', [result], [1], [['page']]).model_dump(mode='json')['instructions'][0]
        self.assertTrue(guide['needs_review'])


if __name__ == '__main__':
    unittest.main()
