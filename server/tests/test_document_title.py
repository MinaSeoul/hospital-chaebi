"""The AI names each guide so a linked schedule can show ‘갑상선 수술 후 주의사항’ instead of a generic heading."""
import json
import unittest

from server.schemas.visit_plan import VisitPlan
from server.services import vision
from server.services.plan_builder import document_title, plan_title
from server.tests.test_care_guide import CARE_LINES, care_output, document
from server.tests.test_plans import plan_from


class DocumentTitleTests(unittest.TestCase):
    def test_prompt_and_schema_ask_for_a_short_title(self):
        self.assertIn('title', vision.OUTPUT_SCHEMA['properties'])
        self.assertIn('title', vision.OUTPUT_SCHEMA['required'])
        self.assertIn('18. title', vision.SYSTEM_PROMPT)
        self.assertIn('갑상선 수술 후 주의사항', vision.SYSTEM_PROMPT)

    def test_title_is_cleaned_and_rejected_when_unsafe(self):
        self.assertEqual(document_title('  갑상선 수술 후   주의사항 '), '갑상선 수술 후 주의사항')
        for bad in [None, '', 3, '12월 4일 수술 안내', '세브란스병원 갑상선 수술 후 생활 관리와 주의사항 전체']:
            with self.subTest(bad=bad):
                self.assertIsNone(document_title(bad))

    def test_plan_keeps_the_title_only_for_one_kind_of_document(self):
        self.assertEqual(plan_title([('care_guide', None), ('care_guide', '수술 후 생활 안내')], 'care_guide'), '수술 후 생활 안내')
        self.assertIsNone(plan_title([('care_guide', '수술 후 안내')], 'mixed'))

    def test_plan_from_model_output_carries_the_title(self):
        out = care_output()
        out['title'] = '퇴원 후 생활 안내'
        plan = plan_from((document('care', CARE_LINES, marks=['selected', 'selected']), out))
        self.assertEqual(plan['document']['title'], '퇴원 후 생활 안내')
        self.assertEqual(VisitPlan.model_validate_json(json.dumps(plan)).document.title, '퇴원 후 생활 안내')

    def test_older_results_without_a_title_still_load(self):
        plan = plan_from((document('care', CARE_LINES, marks=['selected', 'selected']), care_output()))
        self.assertIsNone(plan['document']['title'])
        del plan['document']['title']
        self.assertIsNone(VisitPlan.model_validate_json(json.dumps(plan)).document.title)


if __name__ == '__main__':
    unittest.main()
