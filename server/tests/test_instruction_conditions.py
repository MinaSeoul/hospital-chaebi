import unittest

from server.services.instruction_validation import InstructionQuote, validate_instruction_quotes


def checked(text, source, condition=None):
    return validate_instruction_quotes([InstructionQuote(text, ((0, source),), condition, None)])[0]


class InstructionConditionTests(unittest.TestCase):
    def test_disjoint_conditions_must_remain_in_original_order(self):
        text = '이 검사만 받으면 금식은 필요 없습니다. 다른 검사가 있으면 해당 안내를 확인하세요.'
        self.assertEqual(checked(text, text, '이 검사만 받으면 / 다른 검사가 있으면'), text)
        for condition in ['다른 검사가 있으면 / 이 검사만 받으면',
                          '이 검사만 받지 않으면 / 다른 검사가 있으면',
                          '이 검사만 받으면 / ', '이 검사만 받으면 / 없는 조건']:
            self.assertIsNone(checked(text, text, condition))

    def test_body_cannot_omit_exception_negation_or_quantity(self):
        source = '이 검사만 받으면 금식은 필요 없습니다. 다른 검사가 있으면 해당 안내를 확인하세요.'
        self.assertIsNone(checked('이 검사만 받으면 금식은 필요 없습니다.', source, '이 검사만 받으면'))
        self.assertIsNone(checked(source.replace('필요 없습니다', '필요합니다'), source))
        self.assertIsNone(checked('검사 4시간 전부터 금식', '검사 6시간 전부터 금식'))

    def test_explicit_administrative_heading_can_be_separated(self):
        for title in ['▶ 검사 안내 ', '▶ 가셔야 할 곳 ']:
            self.assertEqual(checked('수납창구는 2층입니다.', title+'수납창구는 2층입니다.'), '수납창구는 2층입니다.')

    def test_medical_condition_or_unmarked_prefix_cannot_be_removed(self):
        for title in ['▶ 위내시경 대상자 ', '▶ 금식하지 않는 경우 ', '검사 안내 ', '▶ 검사 안내 금식 필요. ']:
            self.assertIsNone(checked('수납창구는 2층입니다.', title+'수납창구는 2층입니다.'))
