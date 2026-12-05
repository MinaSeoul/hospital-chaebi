import json
from pathlib import Path
import unittest

from server.tests.test_plans import LINES, document as base_document, field, model_output, plan_from


CARE_LINES = ['가상병원', '퇴원 후 생활 안내', '일반식', '샤워',
              '상처가 젖은 경우 병원으로 문의하세요.', '문의: 02-0000-0000', '퇴원일: 2026년 11월 28일']


def document(document_id='doc_a', lines=LINES, **kwargs):
    doc = base_document(document_id, lines, **kwargs)
    if lines == CARE_LINES:
        evidence = doc.pages[0].ocr_input['evidence']
        for index, mark in enumerate(item for item in evidence if item['kind'] == 'selection_mark'):
            y = evidence[2 + index]['bbox'][1]
            mark['bbox'] = [.05, y, .09, y + .04]
    return doc


def care_output():
    return model_output(doc_type='care_guide', hospital=field('가상병원','가상병원',['E1']), events=[],
        instructions=[{'category':'care','text':CARE_LINES[n-1],'applies_to':None,
                       'condition':'상처가 젖은 경우' if n==5 else None,
                       'evidence_ids':[f'E{n}']+([f'E{n+5}'] if n in (3,4) else []),
                       'status':'extracted','review_reason':None} for n in (3,4,5)],
        contacts=[{'label':'문의','value':'02-0000-0000','evidence_ids':['E6'],
                   'status':'extracted','review_reason':None}])


class CareGuideTests(unittest.TestCase):
    def test_selected_life_guidance_keeps_conditions_and_evidence_without_events(self):
        plan=plan_from((document('care',CARE_LINES,marks=['selected','selected']),care_output()))
        self.assertEqual(plan['document']['doc_type'],'care_guide')
        self.assertEqual(plan['events'],[])
        self.assertEqual([i['text'] for i in plan['instructions']],CARE_LINES[2:5])
        for i in plan['instructions']:
            self.assertEqual(i['category'],'care')
            self.assertIsNone(i['applies_to'])
            self.assertFalse(i['needs_review'])
        self.assertEqual(plan['instructions'][2]['condition'],'상처가 젖은 경우')

    def test_unselected_unknown_or_low_score_selection_stays_reviewable(self):
        for state,score in [('unselected',0.9),('unknown',None),('selected',0.5)]:
            doc=document('care',CARE_LINES,marks=[state,'selected'])
            doc.pages[0].ocr_input['selection_marks'][0]['confidence']=score
            item=plan_from((doc,care_output()))['instructions'][0]
            self.assertTrue(item['needs_review'])
            self.assertEqual(item['review_reason'],'insufficient_evidence')

    def test_care_is_not_attached_to_followup_even_when_model_links_it(self):
        out=model_output()
        out['instructions']=[{'category':'care','text':LINES[4],'applies_to':['a1'],
                              'condition':None,'evidence_ids':['E5'],'status':'extracted','review_reason':None}]
        plan=plan_from((document(),out))
        self.assertEqual(len(plan['events']),1)
        self.assertIsNone(plan['instructions'][0]['applies_to'])
        self.assertFalse(plan['instructions'][0]['needs_review'])

    def test_prompt_treats_the_surgery_date_on_an_aftercare_guide_as_its_target(self):
        from server.services.vision import SYSTEM_PROMPT
        self.assertIn('어느 수술·검사의 안내인지 알려 주는 근거', SYSTEM_PROMPT)
        self.assertIn('생활 안내의 대상 수술·검사를 알려 주는 날짜는 15e', SYSTEM_PROMPT)

    def test_discharge_date_cannot_create_event_for_care_only_document(self):
        out=care_output()
        out['events']=model_output()['events']
        self.assertEqual(plan_from((document('care',CARE_LINES,marks=['selected','selected']),out))['events'],[])

    def test_link_warning_is_removed_but_content_errors_and_conditions_are_not(self):
        for reason in ['unclear_event_link','ambiguous','illegible']:
            out=care_output()
            out['instructions'][0].update(status='needs_review',review_reason=reason)
            item=plan_from((document('care',CARE_LINES,marks=['selected','selected']),out))['instructions'][0]
            self.assertEqual(item['needs_review'],reason!='unclear_event_link')
        out=care_output()
        out['instructions'][2].update(text='병원으로 문의하세요.',condition=None)
        self.assertTrue(plan_from((document('care',CARE_LINES,marks=['selected','selected']),out))['instructions'][2]['needs_review'])

    def test_care_guide_and_same_hospital_appointment_can_coexist(self):
        plan=plan_from((document('care',CARE_LINES,marks=['selected','selected']),care_output()),
                       (document('appointment',[*LINES[:6],'가상병원']),model_output(hospital=field('가상병원','가상병원',['E7']))))
        self.assertEqual(plan['document']['doc_type'],'mixed')
        self.assertEqual(len(plan['events']),1)
        self.assertTrue(all(i['applies_to'] is None for i in plan['instructions'] if i['category']=='care'))

    def test_contract_example_matches_verified_output(self):
        example=json.loads((Path(__file__).resolve().parents[2]/'schema/examples/EX_CARE_GUIDE_001_v1.json').read_text(encoding='utf-8'))
        plan=plan_from((document('care',CARE_LINES,marks=['selected','selected']),care_output()))
        for item in plan['instructions']:
            self.assertEqual(set(item.pop('review_details')), {'content', 'linking'})
        self.assertEqual(example,plan)
