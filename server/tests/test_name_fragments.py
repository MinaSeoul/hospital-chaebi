import unittest
from dataclasses import replace

from server.services.evidence_text import TablePosition, name_supported
from server.services.interpretation_validation import EvidenceContext, check_field
from server.tests.test_evidence_text import item, wrapped_name
from server.tests.test_plans import field


def exam_sources():
    return {
        'L1':item('L1','프로그램',[.1,.2,.25,.22]),
        'E1':item('E1',': 여성정밀A',[.3,.2,.6,.22]),
        'E2':item('E2','위내시경(진정)',[.3,.23,.6,.25]),
        'L2':item('L2','추가검사',[.1,.29,.25,.31]),
        'E3':item('E3',': 유방초음파',[.3,.29,.6,.31]),
        'E4':item('E4','갑상선초음파',[.3,.32,.6,.34]),
    }


EXAM_IDS=['E1','E2','E3','E4']
EXAM_QUOTE='여성정밀A\n위내시경(진정)\n: 유방초음파\n갑상선초음파'
EXAM_VALUE='여성정밀A, 위내시경(진정), 유방초음파, 갑상선초음파'


class NameFragmentTests(unittest.TestCase):
    def test_complete_labelled_blocks_allow_only_boundary_separators(self):
        sources=exam_sources()
        self.assertTrue(name_supported(sources,EXAM_IDS,EXAM_QUOTE,EXAM_VALUE,target='exam_name'))
        for value in [EXAM_VALUE.replace('(진정)',''),EXAM_VALUE.replace('진정','비진정'),
                      EXAM_VALUE.replace('A','B'),EXAM_VALUE.replace(', 유방초음파',''),
                      '여성정밀A, 유방초음파, 위내시경(진정), 갑상선초음파']:
            self.assertFalse(name_supported(sources,EXAM_IDS,EXAM_QUOTE,value,target='exam_name'),value)
        self.assertFalse(name_supported(sources,EXAM_IDS,EXAM_QUOTE.replace('진정','비진정'),EXAM_VALUE,target='exam_name'))

    def test_unknown_or_repeated_labels_do_not_join_unrelated_fields(self):
        for text in ['복용약','예약일','추가검사']:
            sources=exam_sources()
            sources['L1']=replace(sources['L1'],text=text)
            self.assertFalse(name_supported(sources,EXAM_IDS,EXAM_QUOTE,EXAM_VALUE,target='exam_name'),text)
        sources=exam_sources()
        sources['L1']=replace(sources['L1'],low_confidence_words=['프로그램'])
        self.assertFalse(name_supported(sources,EXAM_IDS,EXAM_QUOTE,EXAM_VALUE,target='exam_name'))

    def test_whole_blocks_and_one_image_are_required(self):
        for changes in [dict(page=2),dict(source_id='other:page:ocr:line:E4'),
                        dict(input_needs_review=True),dict(handwritten=True),dict(bbox=[.7,.32,.9,.34])]:
            sources=exam_sources()
            sources['E4']=replace(sources['E4'],**changes)
            self.assertFalse(name_supported(sources,EXAM_IDS,EXAM_QUOTE,EXAM_VALUE,target='exam_name'),changes)
        sources=exam_sources()
        sources['E5']=item('E5','단, 소아 제외',[.3,.35,.6,.37])
        self.assertFalse(name_supported(sources,EXAM_IDS,EXAM_QUOTE,EXAM_VALUE,target='exam_name'))

    def test_low_reading_score_still_requires_review_after_structural_match(self):
        sources=exam_sources()
        raw=field(EXAM_VALUE,EXAM_QUOTE,EXAM_IDS)
        self.assertFalse(check_field(EvidenceContext(sources),raw,'exam_name')[1]['needs_review'])
        sources['E2']=replace(sources['E2'],low_confidence_words=['진정'])
        self.assertTrue(check_field(EvidenceContext(sources),raw,'exam_name')[1]['needs_review'])

    def test_location_columns_require_same_row_and_location_headers(self):
        sources={
            'H1':item('H1','가실 곳',[.1,.1,.4,.14],kind='table_cell',table_position=TablePosition('t','columnHeader',0,0)),
            'H2':item('H2','위치',[.5,.1,.9,.14],kind='table_cell',table_position=TablePosition('t','columnHeader',0,1)),
            'C1':item('C1','(별관)심전도실',[.1,.2,.4,.24],kind='table_cell',table_position=TablePosition('t',None,1,0)),
            'C2':item('C2','별관1층 심전도접수',[.5,.2,.9,.24],kind='table_cell',table_position=TablePosition('t',None,1,1)),
            'E1':item('E1','(별관)심전도실',[.11,.205,.39,.235]),
            'E2':item('E2','별관1층 심전도접수',[.51,.205,.89,.235]),
        }
        quote='(별관)심전도실\n별관1층 심전도접수'
        value='(별관)심전도실, 별관1층 심전도접수'
        def check(e=sources,q=quote,v=value):return name_supported(e,['E1','E2'],q,v,target='location')
        self.assertTrue(check())
        self.assertFalse(check(v=value.replace('1층','2층')))
        self.assertFalse(check(v='별관1층 심전도접수, (별관)심전도실'))
        self.assertFalse(check(e={**sources,'H1':replace(sources['H1'],text='복용약')}))
        self.assertFalse(check(e={**sources,'C2':replace(sources['C2'],table_position=TablePosition('t',None,2,1))}))

    def test_new_separator_does_not_change_punctuation_inside_a_fragment(self):
        sources=wrapped_name()
        quote='종합검진(남)-B,\n위수면내시경, 복부CT'
        self.assertTrue(name_supported(sources,['E1','E2'],quote,quote.replace('\n',' ')))
        self.assertFalse(name_supported(sources,['E1','E2'],quote,'종합검진(남)B, 위수면내시경, 복부CT'))
