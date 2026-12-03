"""Identify reading facts whose uncertainty can change a patient's action."""
import re

from .plain_guide import (
    _ACTION_WORDS, _EXCEPTION, _INTAKE, _MEDICINE_PATTERN, _NEGATION,
    _NUMBER, _PERIODS, _TERM, _UNITS, _has_word,
)


_VALUE_TARGETS = frozenset({
    'date', 'time', 'appointment', 'check_in', 'arrive_by', 'unknown',
    'hospital', 'exam_name', 'location',
})
_MEDICAL_ACTIONS = ('복용', '투약', '투여', '주사', '금식', '섭취', '식사', '운전', '동반')
_CONDITION = re.compile(r'경우|대상|환자|한해|한하여|이면|라면|때(?:는|에)|분(?:은|만|께서는)|아니|아닌')
_PHASE = re.compile(r'(?:검사|진료|수술|시술|퇴원|복용)\s*(?:전|후)')
_KOREAN_AMOUNT = re.compile(
    r'(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:'
    + '|'.join(re.escape(unit) for unit in sorted((*_UNITS, '장'), key=len, reverse=True)) + r')')


def material_reading(text, *, target=None, category=None, condition=None):
    """Use semantic roles first, then the existing shared safety vocabulary.

    This classifies a score warning only. It does not establish that two
    different readings have the same meaning or resolve an observed conflict.
    """
    if target in _VALUE_TARGETS or category in {'fasting', 'medication'} or condition:
        return True
    text = text or ''
    if any(pattern.search(text) for pattern in (
            _NUMBER, _MEDICINE_PATTERN, _NEGATION, _EXCEPTION, _TERM,
            _CONDITION, _PHASE, _KOREAN_AMOUNT)):
        return True
    return (any(word in text for word in (*_PERIODS, *_ACTION_WORDS, *_MEDICAL_ACTIONS))
            or any(_has_word(word, text) for word in _INTAKE))
