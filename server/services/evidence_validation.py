"""Conservative, deterministic normalization of explicitly cited date/time text.

These parsers never infer a year, a day period, or a relative time. Unsupported
wording remains reviewable instead of becoming a confirmed calendar value.
"""
import re
from datetime import date


_FULL_DATE = re.compile(
    r'(?<!\d)(\d{4})\s*(?:년\s*|[-./]\s*)(\d{1,2})\s*'
    r'(?:월\s*|[-./]\s*)(\d{1,2})(?!\d)(?:\s*일)?'
)
_MONTH_DAY = re.compile(r'(\d{1,2})\s*(?:월\s*|[-./]\s*)(\d{1,2})(?:\s*일)?')
_INSTRUCTION_HEADING = re.compile(
    r'^\s*(?:준비\s*물|준비\s*사항|주의\s*사항|안내\s*사항)\s*[:：]\s*'
)


def _compact(text: str) -> str:
    return re.sub(r'\s+', '', text).casefold()


def _date_matches(text: str):
    for match in _FULL_DATE.finditer(text):
        try:
            value = date(*(int(v) for v in match.groups())).isoformat()
        except ValueError:
            continue
        yield match, value


def dates_in(text: str) -> set[str]:
    return {value for _, value in _date_matches(text)}


def dates_for_quote(source: str, quote: str) -> set[str]:
    """Bind a literal quote to complete dates in the SAME textual evidence.

    A month/day quote may omit the year, but the source must explicitly contain
    that complete date. Never borrow a year from another line or another date.
    Multiple years matching the same partial quote remain ambiguous.
    """
    needle = _compact(quote)
    if not needle or needle not in _compact(source):
        return set()
    explicit = dates_in(quote)
    if explicit:
        return explicit
    partial = _MONTH_DAY.fullmatch(quote.strip())
    if not partial:
        return set()
    month_day = tuple(int(v) for v in partial.groups())
    return {value for match, value in _date_matches(source)
            if needle in _compact(match.group())
            and tuple(int(v) for v in match.groups()[1:]) == month_day}


def instruction_supported(sources: list[str], text: str) -> bool:
    """Allow only known generic headings to be omitted, not body fragments.

    All distinct cited text must survive the comparison, including conditions
    on a separate line. No paraphrase, action, negation, number or unit edits.
    """
    distinct = {_compact(source): source for source in sources if _compact(source)}
    if not distinct:
        return False
    lines = list(distinct.values())
    return _compact(text) in {
        _compact(''.join(lines)),
        _compact(''.join(_INSTRUCTION_HEADING.sub('', line, count=1) for line in lines)),
    }


def times_in(text: str) -> set[str]:
    # Parse clocks locally: a relative phrase elsewhere must not erase them.
    # Keep duration units (e.g. 2시간, including OCR whitespace) out of clocks.
    values = set()
    pattern = (r'(?<![\d:])(?:(오전|오후|AM|PM)\s*)?(\d{1,2})\s*'
               r'(?::\s*(\d{2})(?::(\d{2}))?|시(?!\s*간)(?:\s*(\d{1,2})\s*분|\s*(반))?)'
               r'(?![\d:])')
    for match in re.finditer(pattern, text, re.IGNORECASE):
        # Colon notation can also describe a duration. Preserve the old
        # rejection for explicit duration labels/units, but only locally.
        if (re.search(r'(?:(?:소요|대기|금식)\s*시간|소요)\s*[:：]?\s*$', text[:match.start()])
                or re.match(r'\s*(?:시간|분)', text[match.end():])):
            continue
        period, hour, colon_minute, seconds, minute, half = match.groups()
        hour, minute = int(hour), int(colon_minute or minute or (30 if half else 0))
        if hour > 23 or minute > 59 or (seconds and int(seconds) != 0):
            continue
        if period:
            if not 1 <= hour <= 12:
                continue
            hour = hour % 12 + (12 if period.casefold() in {'오후', 'pm'} else 0)
        elif colon_minute is None and 1 <= hour <= 12:
            # A bare "2시" does not establish morning versus afternoon.
            values.add(f'{hour % 12:02d}:{minute:02d}')
            values.add(f'{hour % 12 + 12:02d}:{minute:02d}')
            continue
        values.add(f'{hour:02d}:{minute:02d}')
    return values
