"""Conservative, deterministic normalization of explicitly cited date/time text.

Unsupported or ambiguous wording remains reviewable. A stated day period may
apply to both ends of one ascending range, but never to a separate sentence.
"""
import re
from datetime import date


_FULL_DATE = re.compile(
    r'(?<!\d)(\d{4})\s*(?:년\s*|[-./]\s*)(\d{1,2})\s*'
    r'(?:월\s*|[-./]\s*)(\d{1,2})(?!\d)(?:\s*일)?'
)
_MONTH_DAY = re.compile(r'(\d{1,2})\s*(?:월\s*|[-./]\s*)(\d{1,2})(?:\s*일)?')
_RANGE_CLOCK = (r'(?:(오전|오후|AM|PM)\s*)?(\d{1,2})\s*'
                r'(?::\s*(\d{2})|시(?:\s*(\d{1,2})\s*분|\s*(반))?)')
_CLOCK_RANGE = re.compile(
    rf'\s*{_RANGE_CLOCK}\s*(?:~|～|–|—|-|부터)\s*{_RANGE_CLOCK}\s*(?:까지)?\s*(?:경)?\s*',
    re.IGNORECASE,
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


def times_in(text: str, *, allow_ambiguous: bool = True) -> set[str]:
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
            if not allow_ambiguous:
                return set()
            values.add(f'{hour % 12:02d}:{minute:02d}')
            values.add(f'{hour % 12 + 12:02d}:{minute:02d}')
            continue
        values.add(f'{hour:02d}:{minute:02d}')
    return values


def is_clock_range(text: str) -> bool:
    return _CLOCK_RANGE.fullmatch(text) is not None


def time_range_supported(text: str, start: str, end: str) -> bool:
    """Match one same-day range without resolving an unstated day period."""
    match = _CLOCK_RANGE.fullmatch(text)
    if not match:
        return False
    left, right = match.groups()[:5], match.groups()[5:]

    def value(parts, shared_period=None):
        period, hour, colon_minute, minute, half = parts
        hour, minute = int(hour), int(colon_minute or minute or (30 if half else 0))
        if hour > 23 or minute > 59:
            return None
        period = period or (shared_period if 1 <= hour <= 12 else None)
        if period:
            if not 1 <= hour <= 12:
                return None
            hour = hour % 12 + (12 if period.casefold() in {'오후', 'pm'} else 0)
        elif colon_minute is None and 1 <= hour <= 12:
            return None
        return f'{hour:02d}:{minute:02d}'

    first, last = value(left), value(right, left[0])
    return first is not None and last is not None and first <= last and (first, last) == (start, end)
