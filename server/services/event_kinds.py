"""Event kinds shared by extraction, validation and preparation linking."""
import re

EVENT_KINDS = ['clinic', 'exam', 'surgery', 'next_visit', 'admission', 'other']
# Kinds whose exam_name names the procedure itself (an exam or an operation).
PROCEDURE_KINDS = frozenset({'exam', 'surgery'})

# Categories used to compare a preparation guide with schedules.
CATEGORIES = ('clinic', 'exam', 'surgery', 'admission', 'unknown')
_KIND_CATEGORY = {'clinic': 'clinic', 'next_visit': 'clinic', 'exam': 'exam',
                  'surgery': 'surgery', 'admission': 'admission'}
# Same order as the app's scheduleCategory: earlier rules win ('수술 전 검사' is an exam).
_TITLE_RULES = (
    ('exam', re.compile(r'검사|내시경|초음파|채혈|혈액|소변|엑스레이|X-?ray|CT|MRI|PET|촬영|조영|심전도|골밀도|검진', re.I)),
    ('clinic', re.compile(r'진료|외래|상담|면담|진찰|재진|초진|결과 ?확인')),
    ('admission', re.compile(r'퇴원|입원')),
    ('surgery', re.compile(r'수술|시술|(?:절제|치환|성형|이식|교정|봉합|적출|고정|재건|우회|확장|제거|박리|절개|유합|접합)술')),
)


def schedule_category(title: str | None, kind: str | None = None) -> str:
    """Category of a schedule from its name first, then its extracted kind."""
    for category, pattern in _TITLE_RULES:
        if title and pattern.search(title):
            return category
    if kind in _KIND_CATEGORY:
        return _KIND_CATEGORY[kind]
    if title and re.search(r'(과|클리닉)(\s|$)', title):
        return 'clinic'
    return 'unknown'
