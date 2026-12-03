"""Exact nearby source recovery must not resolve substantive uncertainty."""
from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.evidence_text import TablePosition
from server.services.instruction_preparation import repair_citation_roles
from server.services.plan_builder import _Checker
from server.services.visual_reading import VERSION
from server.tests.test_evidence_text import item
from server.tests.test_instruction_citations import BODY, build, fixture


def misplaced():
    sources, raw, events = fixture()
    sources['E3'] = item('E3', '안내사항', [.1, .24, .8, .28])
    raw.update(body_evidence_ids=['E3'], evidence_ids=['E1', 'E3'])
    return sources, raw, events


class CitationRelocationTests(unittest.TestCase):
    def test_adjacent_exact_body_repairs_ids_without_mutating_inputs(self):
        sources, raw, events = misplaced()
        original = deepcopy((sources, raw, events))
        repaired = repair_citation_roles(_Checker(sources), raw, events)
        self.assertEqual(repaired['body_evidence_ids'], ['E2'])
        self.assertEqual(repaired['evidence_ids'], ['E1', 'E2'])
        self.assertEqual(repaired['text'], BODY)
        self.assertEqual((sources, raw, events), original)
        plan = build(sources, raw, events)
        self.assertFalse(plan.instructions[0].needs_review)
        self.assertEqual(plan.instructions[0].text, BODY)
        self.assertEqual({e.text for e in plan.evidence if e.id in plan.instructions[0].evidence_ids},
                         {'MRI', BODY})

    def test_event_title_remains_context_when_it_was_the_only_citation(self):
        sources, raw, events = fixture()
        sources['E2'] = replace(sources['E2'], bbox=[.1, .16, .8, .20])
        raw.update(body_evidence_ids=['E1'], context_evidence_ids=[], evidence_ids=['E1'])
        repaired = repair_citation_roles(_Checker(sources), raw, events)
        self.assertEqual(repaired['context_evidence_ids'], ['E1'])
        self.assertEqual(repaired['body_evidence_ids'], ['E2'])
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)

    def test_same_explicit_table_row_is_recoverable(self):
        sources, raw, events = misplaced()
        for key, column, box in [('E3', 0, [.1,.3,.3,.35]), ('E2', 1, [.3,.3,.8,.35])]:
            sources[key] = replace(sources[key], kind='table_cell', bbox=box,
                                   table_position=TablePosition('t1',None,1,column))
        repaired = repair_citation_roles(_Checker(sources), raw, events)
        self.assertEqual(repaired['body_evidence_ids'], ['E2'])
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)
        for change in [dict(table_position=TablePosition('t1',None,2,1)),
                       dict(table_position=TablePosition('t2',None,1,1)),
                       dict(table_position=None)]:
            changed = {**sources, 'E2':replace(sources['E2'], **change)}
            self.assertEqual(repair_citation_roles(_Checker(changed), raw, events), raw)
        sources['C'] = item('C', '소아만', [.8,.3,.9,.35], kind='table_cell',
                            table_position=TablePosition('t1',None,1,2))
        self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw)
        sources['C'] = replace(sources['C'], text='', input_needs_review=True)
        self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw)
        del sources['C']
        sources['M'] = item('M', '', [.82,.31,.84,.33], kind='selection_mark',
                            state='unselected', selection_confidence=.99)
        self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw)

    def test_other_page_document_column_missing_geometry_or_distance_stays_reviewable(self):
        for change in [dict(page=2), dict(source_id='other:page:line:E2'), dict(bbox=None),
                       dict(bbox=[.81,.3,.99,.34]), dict(bbox=[.4,.3,.8,.34]), dict(bbox=[.1,.5,.8,.54]),
                       dict(bbox=[.1,.18,.8,.22])]:
            sources, raw, events = misplaced()
            sources['E2'] = replace(sources['E2'], **change)
            self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw, change)
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review, change)

    def test_intervening_heading_condition_or_other_prose_blocks_relocation(self):
        for text in ['CT 검사 안내', '소아인 경우', '검사 후 주의사항', '약을 복용하지 마세요.']:
            sources, raw, events = misplaced()
            sources['B'] = item('B', text, [.1,.281,.8,.299])
            self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw, text)

    def test_original_negation_condition_phase_or_other_body_cannot_be_discarded(self):
        for text in ['검사 전에 수납하지 마세요.', '소아인 경우', '검사 후 안내',
                     '물은 금지', '보호자와 오세요.']:
            sources, raw, events = misplaced()
            sources['E3'] = replace(sources['E3'], text=text)
            self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw, text)
        sources, raw, events = misplaced()
        raw.update(condition='소아인 경우', condition_evidence_ids=['C'], evidence_ids=['E1','E3','C'])
        sources['C'] = item('C', '소아인 경우', [.1,.2,.8,.23])
        self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw)

    def test_partial_text_and_duplicate_locations_do_not_supply_a_unique_source(self):
        for text in [BODY + ' 단, 소아는 제외합니다.', BODY.replace('수납하세요','수납하지 마세요'),
                     BODY.replace('전에','후에')]:
            sources, raw, events = misplaced()
            sources['E2'] = replace(sources['E2'], text=text)
            self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw, text)
        sources, raw, events = misplaced()
        sources['B'] = item('B', BODY, [.12,.3,.75,.34])
        self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw)
        sources['B'] = item('B', BODY + ' 소아는 제외', [.09,.29,.81,.35], kind='table_cell')
        self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw)

    def test_partial_or_uncertain_old_label_cannot_hide_its_context(self):
        for change in [dict(input_needs_review=True), dict(handwritten=True),
                       dict(low_confidence_words=['안내'])]:
            sources, raw, events = misplaced()
            sources['E3'] = replace(sources['E3'], **change)
            self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw, change)
        sources, raw, events = misplaced()
        for status, text in [('uncertain', ''), ('clear', '성인 안내사항')]:
            label = sources['E3']
            label.reading_observation = dict(version=VERSION, source_id=label.source_id,
                                            page=label.page, bbox=label.bbox, text=label.text,
                                            status=status, transcript=text)
            self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw)
        sources, raw, events = misplaced()
        sources['E3'] = replace(sources['E3'], bbox=[.1,.3,.3,.35])
        sources['C'] = item('C', '안내사항 소아만', [.09,.29,.31,.36], kind='table_cell',
                            table_position=TablePosition('t1',None,1,0))
        sources['E2'] = replace(sources['E2'], kind='table_cell', bbox=[.32,.3,.8,.35],
                                table_position=TablePosition('t1',None,1,1))
        self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw)

    def test_selection_observations_and_ocr_marks_cannot_be_bypassed(self):
        for state in ['selected', 'unselected', 'unknown']:
            sources, raw, events = misplaced()
            sources['M'] = item('M', '', [.06,.3,.09,.34], kind='selection_mark',
                                state=state, selection_confidence=.99)
            self.assertEqual(repair_citation_roles(_Checker(sources), raw, events), raw, state)
        for state in ['selected', 'unselected', 'unclear']:
            sources, raw, events = misplaced()
            observation = dict(id='S1',role='choice',state=state,target_text=BODY,
                               evidence_ids=['E2'],group_id='g1',cardinality='single')
            checker = _Checker(sources, selections=[observation], image_pages=[1])
            self.assertEqual(repair_citation_roles(checker, raw, events), raw, state)

    def test_relocation_keeps_reading_and_model_uncertainty(self):
        sources, raw, events = misplaced()
        sources['E2'] = replace(sources['E2'], low_confidence_words=['수납'])
        repaired = repair_citation_roles(_Checker(sources), raw, events)
        self.assertEqual(repaired['body_evidence_ids'], ['E2'])
        result = build(sources, raw, events).instructions[0]
        self.assertTrue(result.needs_review)
        self.assertEqual(result.review_reason, 'low_confidence')
        sources['E2'] = replace(sources['E2'], low_confidence_words=[])
        for reason in ['ambiguous', 'illegible', 'conflict']:
            changed = {**raw, 'status':'needs_review', 'review_reason':reason}
            result = build(sources, changed, events).instructions[0]
            self.assertTrue(result.needs_review, reason)

    def test_malformed_roles_are_not_filled_in_by_relocation(self):
        sources, raw, events = misplaced()
        for change in [dict(body_evidence_ids=[]), dict(body_evidence_ids=['missing']),
                       dict(body_evidence_ids=['E3','E3']), dict(selection_evidence_ids=None)]:
            changed = {**raw, **change}
            self.assertEqual(repair_citation_roles(_Checker(sources), changed, events), changed)


if __name__ == '__main__':
    unittest.main()
