from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.instruction_validation import (
    InstructionQuote, coalesced_instruction_quotes, validate_instruction_quotes,
)
from server.services.plan_builder import build_plan
from server.services.vision import VisionResult
from server.tests.test_evidence_text import item
from server.tests.test_instruction_roles import event
from server.tests.test_plans import model_output


FIRST = '진료와 검사가 같은 날이라 시간이 걸립니다.'
CONDITION = '수면검사를 원하시는 경우'
SECOND = CONDITION + ' 보호자와 함께 오셔야 합니다.'


def quotes():
    shared = '걸립니다. ' + CONDITION
    return [
        InstructionQuote(FIRST, ((1, '진료와 검사가 같은 날이라 시간이'), (2, shared)),
                         None, ('a1', 'a2')),
        InstructionQuote(SECOND, ((2, shared), (3, '보호자와 함께 오셔야 합니다.')),
                         CONDITION, ('a2',)),
    ]


class SentenceScopeTests(unittest.TestCase):
    def test_shared_line_does_not_require_merging_targets(self):
        source = quotes()
        before = deepcopy(source)
        self.assertEqual(validate_instruction_quotes(source), [FIRST, SECOND])
        self.assertEqual(coalesced_instruction_quotes(source), [])
        self.assertEqual(source, before)
        self.assertEqual(validate_instruction_quotes(source[::-1]), [SECOND, FIRST])

    def test_unrelated_or_unknown_targets_do_not_share_coverage(self):
        for scope in [None, (), ('a3',), ('a2', 'a3')]:
            source = quotes()
            source[1] = replace(source[1], scope=scope)
            self.assertEqual(validate_instruction_quotes(source), [None, None])

    def test_narrower_sentence_needs_its_own_explicit_leading_condition(self):
        for condition in [None, '보호자와 함께', '수면검사를', '수면검사를 원하지 않는 경우']:
            source = quotes()
            source[1] = replace(source[1], condition=condition)
            self.assertEqual(validate_instruction_quotes(source), [None, None])

    def test_broad_condition_is_not_assumed_to_end_at_a_sentence_boundary(self):
        source = quotes()
        source[0] = replace(source[0], condition='진료와 검사가 같은 날이라')
        self.assertEqual(validate_instruction_quotes(source), [None, None])

    def test_following_unconditional_sentence_may_still_share_previous_condition(self):
        source = ((1, SECOND + ' ' + FIRST),)
        value = [InstructionQuote(SECOND, source, CONDITION, ('a2',)),
                 InstructionQuote(FIRST, source, None, ('a1', 'a2'))]
        self.assertEqual(validate_instruction_quotes(value), [None, None])

    def test_changed_negation_or_missing_condition_cannot_pass(self):
        for text in ['보호자와 함께 오셔야 합니다.',
                     CONDITION + ' 보호자 없이 오셔야 합니다.',
                     CONDITION + ' 보호자와 함께 오지 마세요.']:
            source = quotes()
            source[1] = replace(source[1], text=text)
            self.assertEqual(validate_instruction_quotes(source), [None, None])

    def test_omitted_sentence_and_duplicate_coverage_remain_unresolved(self):
        source = quotes()
        source[1] = replace(source[1], sources=(*source[1].sources, (4, '단, 소아는 제외합니다.')))
        self.assertEqual(validate_instruction_quotes(source), [None, None])
        source = quotes()
        self.assertEqual(validate_instruction_quotes([*source, source[1]]), [None, None, None])

    def test_dependent_sentence_is_not_detached(self):
        for prefix in ['단, ', '다만 ', '그러나 ', '이 경우 ', '그 외 ', '또는 ']:
            second = prefix + SECOND
            source = [InstructionQuote(FIRST, ((1, FIRST + ' ' + second),), None, ('a1', 'a2')),
                      InstructionQuote(second, ((1, FIRST + ' ' + second),), prefix + CONDITION, ('a2',))]
            self.assertEqual(validate_instruction_quotes(source), [None, None])

    def test_ambiguous_model_quote_cannot_supply_coverage(self):
        source = quotes()
        source[1] = replace(source[1], allow_split=False)
        self.assertEqual(validate_instruction_quotes(source), [None, None])

    def test_plan_keeps_text_conditions_targets_and_all_evidence(self):
        source, output = self.plan_input()
        before = deepcopy((source, output))
        result = self.build(source, output)
        self.assertEqual([i.text for i in result.instructions], [FIRST, SECOND])
        self.assertEqual([i.applies_to for i in result.instructions], [['a1', 'a2'], ['a2']])
        self.assertEqual([i.condition for i in result.instructions], [None, CONDITION])
        self.assertTrue(all(not i.needs_review for i in result.instructions))
        self.assertEqual([len(i.evidence_ids) for i in result.instructions], [2, 2])
        self.assertEqual((source, output), before)

    def test_reading_partial_input_and_selection_checks_remain_active(self):
        for change in [dict(low_confidence_words=['보호자']), dict(input_needs_review=True)]:
            source, output = self.plan_input()
            source['E3'] = replace(source['E3'], **change)
            self.assertTrue(self.build(source, output).instructions[1].needs_review)
        for state, score in [('unselected', .99), ('unknown', .99), ('selected', .4)]:
            source, output = self.plan_input()
            source['E4'] = item('E4', '', [.06, .3, .09, .34], kind='selection_mark',
                                state=state, selection_confidence=score)
            output['instructions'][1]['evidence_ids'].append('E4')
            self.assertTrue(self.build(source, output).instructions[1].needs_review)

    @staticmethod
    def plan_input():
        source = {f'E{key}': item(f'E{key}', text, [.1, key / 10, .8, key / 10 + .04])
                  for key, text in dict(pair for quote in quotes() for pair in quote.sources).items()}
        raw = [dict(text=quote.text, category='caution', evidence_ids=[f'E{k}' for k, _ in quote.sources],
                    condition=quote.condition, applies_to=list(quote.scope), context_evidence_ids=[],
                    status='extracted', review_reason=None) for quote in quotes()]
        return source, model_output(events=[event('a1'), event('a2')], instructions=raw, contacts=[])

    @staticmethod
    def build(source, output):
        return build_plan(plan_id='sentences', results=[VisionResult('doc', output, source)],
                          page_counts=[1], file_ids=[['page']])


if __name__ == '__main__':
    unittest.main()
