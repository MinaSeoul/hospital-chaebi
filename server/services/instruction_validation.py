"""Validate instruction text and preserve its cited context."""
import re
from dataclasses import dataclass


_LABELS = frozenset({
    '준비물', '준비사항', '주의사항', '안내사항',
    '식이', '목욕', '활동범위', '외래예약', '퇴원수속절차',
    '진료후가실곳', '예약된검사',
})
_INLINE_LABEL = re.compile(r'^\s*(?:준비\s*물|준비\s*사항|주의\s*사항|안내\s*사항)\s*[:：]\s*')
_ADMIN_LABEL = re.compile(r'^\s*▶\s*(?:가셔야\s*할\s*곳|검사\s*안내)\s+')
_BULLET = re.compile(r'^\s*[◆•‣]\s+')
_DEPENDENT_START = re.compile(
    r'^(?:\d+[.)])?(?:단[,，]|다만|단지|그러나|하지만|그런데|이경우|그경우|그외|'
    r'이때|그때|이를|이것|그것|이에|따라서|그러므로|또한|그리고|또는|혹은|예외|제외)'
)


def _compact(text: str) -> str:
    return re.sub(r'\s+', '', text).casefold()


def _presentation_text(text: str) -> str:
    """Normalize list decoration only; keep choices, numbers and body punctuation."""
    lines = [_BULLET.sub('', line, count=1) for line in text.splitlines()]
    return _compact(re.sub(r'(?<=[다요오])\.$', '', '\n'.join(lines).strip()))


def _heading(text: str) -> str:
    text = re.sub(r'^[*□■○●※•▶]+', '', _compact(text)).rstrip(':：')
    for left, right in [('〈', '〉'), ('<', '>'), ('[', ']'), ('(', ')')]:
        if text.startswith(left) and text.endswith(right):
            return text[1:-1]
    return text


@dataclass(frozen=True)
class InstructionQuote:
    text: str
    sources: tuple[tuple[int, str], ...]
    condition: str | None
    scope: tuple[str, ...] | None
    allow_split: bool = True
    headers: frozenset[int] = frozenset()


@dataclass(frozen=True)
class _Prepared:
    quote: InstructionQuote
    sources: tuple[tuple[int, str], ...]
    body: str
    rendered: str
    headings: tuple[str, ...]


def _distinct(sources):
    seen = set()
    result = []
    for key, text in sources:
        normalized = _compact(text)
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append((key, text))
    return tuple(result)


def _prepare(quote: InstructionQuote) -> _Prepared | None:
    sources = _distinct(quote.sources)
    if not sources or not _compact(quote.text):
        return None
    # Table roles determine the header even when model citations are out of order.
    sources = tuple(pair for pair in sources if pair[0] in quote.headers) + tuple(
        pair for pair in sources if pair[0] not in quote.headers)
    count = 0
    condition = _compact(quote.condition or '')
    while count < len(sources):
        if sources[count][0] in quote.headers or _heading(sources[count][1]) in _LABELS:
            count += 1
            continue
        # A condition heading must match in full; preserve it instead of dropping it.
        match = next((end for end in range(count + 1, len(sources) + 1)
                      if condition and _heading(''.join(text for _, text in sources[count:end])) == condition), None)
        if match is None:
            break
        count = match
    if count == len(sources):
        return None
    headers = [text for _, text in sources[:count]]
    prefix = _compact(''.join(headers))
    body = _compact(quote.text)
    includes_header = bool(prefix and body.startswith(prefix))
    if includes_header:
        body = body[len(prefix):]
    rendered = quote.text if not headers or includes_header else '\n'.join([*headers, quote.text])
    if condition and condition not in _compact(rendered):
        parts = re.split(r'\s+/\s+', quote.condition or '')
        cursor = 0
        if len(parts) < 2 or any(not _compact(part) for part in parts):
            return None
        for part in parts:
            position = _compact(rendered).find(_compact(part), cursor)
            if position < 0:
                return None
            cursor = position + len(_compact(part))
    return _Prepared(quote, sources[count:], body, rendered, tuple(headers))


def _direct(item: _Prepared) -> str | None:
    source_text = '\n'.join(text for _, text in item.sources)
    if item.body == _compact(source_text):
        return item.rendered
    without_labels = _compact(''.join(_ADMIN_LABEL.sub('', _INLINE_LABEL.sub('', text, count=1), count=1)
                                     for _, text in item.sources))
    if item.body == without_labels:
        return item.rendered
    # Return the source spelling, so omitted decoration is not lost in the result.
    restored = '\n'.join([*item.headings, source_text])
    if _presentation_text(item.quote.text) in {_presentation_text(source_text), _presentation_text(restored)}:
        return restored
    return None


def _sentence_boundaries(source: str) -> set[int]:
    boundaries = {0}
    closing = {'(': ')', '[': ']', '{': '}', '〈': '〉'}
    list_markers = {match.end() - 1 for match in re.finditer(r'(?:^|[.!?])\d+\)', source)}
    stack = []
    for index, char in enumerate(source):
        if char in closing:
            stack.append(closing[char])
        elif char in closing.values():
            if not stack and index in list_markers:
                continue
            if not stack or stack.pop() != char:
                return set()
        elif char in '.!?' and not stack and index and source[index - 1] in '다요오':
            end = index + 1
            if not _DEPENDENT_START.match(source[end:]):
                boundaries.add(end)
    return boundaries if not stack else set()


def _numbered_boundaries(text: str) -> set[int]:
    text = text.strip()
    markers = list(re.finditer(r'(?<!\S)(\d+)\)', text))
    if len(markers) < 2 or markers[0].start() != 0:
        return set()
    numbers = [int(marker[1]) for marker in markers]
    if numbers != list(range(numbers[0], numbers[0] + len(numbers))):
        return set()
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        body = _compact(text[marker.end():end])
        if not body or _DEPENDENT_START.match(body) or not _sentence_boundaries(body):
            return set()
    return {len(_compact(text[:marker.start()])) for marker in markers} | {len(_compact(text))}


def _covered_group(items: list[_Prepared]) -> bool:
    if any(item.quote.condition for item in items) and not all(item.quote.condition for item in items):
        return False
    sources = dict(pair for item in items for pair in item.sources)
    source_text = '\n'.join(text for _, text in _distinct(sorted(sources.items())))
    source = _compact(source_text)
    boundaries = _sentence_boundaries(source)
    if len({_compact(item.quote.condition or '') for item in items}) == 1:
        boundaries |= _numbered_boundaries(source_text)
    if len(source) not in boundaries:
        return False
    spans = []
    for item in items:
        own_source = _compact(''.join(text for _, text in item.sources))
        if not item.body or item.body not in own_source or source.count(item.body) != 1:
            return False
        start = source.index(item.body)
        end = start + len(item.body)
        if start not in boundaries or end not in boundaries:
            return False
        spans.append((start, end))
    cursor = 0
    for start, end in sorted(spans):
        if start != cursor:
            return False
        cursor = end
    return cursor == len(source)


def _groups(prepared):
    remaining = {i for i, item in enumerate(prepared) if item and item.quote.allow_split}
    while remaining:
        group = {remaining.pop()}
        source_ids = {key for i in group for key, _ in prepared[i].sources}
        scope = prepared[next(iter(group))].quote.scope
        while True:
            connected = {i for i in remaining if prepared[i].quote.scope == scope
                         and source_ids.intersection(key for key, _ in prepared[i].sources)}
            if not connected:
                break
            group.update(connected)
            remaining.difference_update(connected)
            source_ids.update(key for i in connected for key, _ in prepared[i].sources)
        yield sorted(group)


def coalesced_instruction_quotes(quotes: list[InstructionQuote]) -> list[tuple[list[int], str]]:
    """Recover a complete shared source when fragments cannot stand on their own."""
    prepared = [_prepare(quote) for quote in quotes]
    resolved = validate_instruction_quotes(quotes)
    result = []
    for group in _groups(prepared):
        if len(group) < 2 or any(resolved[i] is not None for i in group):
            continue
        first = prepared[group[0]]
        # All fragments must cite the same complete body, without excluded context.
        if any(item.sources != first.sources or item.sources != _distinct(item.quote.sources)
               for item in (prepared[i] for i in group)):
            continue
        source_text = '\n'.join(text for _, text in first.sources)
        source = _compact(source_text)
        if not _sentence_boundaries(source):
            continue
        spans = []
        for i in group:
            body = prepared[i].body
            if not body or source.count(body) != 1:
                break
            start = source.index(body)
            spans.append((start, start + len(body), i))
        else:
            spans.sort()
            cursor = 0
            for start, end, _ in spans:
                if start != cursor:
                    break
                cursor = end
            else:
                if cursor == len(source):
                    result.append(([i for _, _, i in spans], source_text))
    return result


def validate_instruction_quotes(quotes: list[InstructionQuote]) -> list[str | None]:
    prepared = [_prepare(quote) for quote in quotes]
    result = [_direct(item) if item else None for item in prepared]
    for group in _groups(prepared):
        # Every cited character must be covered once by complete, context-preserving units.
        if len(group) > 1 and _covered_group([prepared[i] for i in group]):
            for i in group:
                result[i] = prepared[i].rendered
    return result
