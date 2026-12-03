"""Validate instruction text and preserve its cited context."""
import re
from dataclasses import dataclass

from .text_presentation import comparison_text, strip_instruction_heading


_NEUTRAL_LABELS = frozenset({
    '준비물', '준비사항', '주의사항', '안내사항',
    '예약된검사',
})
_LABELS = _NEUTRAL_LABELS | frozenset({
    '식이', '목욕', '활동범위', '외래예약', '퇴원수속절차',
    '진료후가실곳',
    '진료전', '진료후', '귀가후',
    '진료전해야할일', '오늘진료후가실곳', '진료예약', '다음검사일정안내',
})
_ADMIN_LABEL = re.compile(r'^\s*▶\s*(?:가셔야\s*할\s*곳|검사\s*안내)\s+')
_DEPENDENT_START = re.compile(
    r'^(?:\d+[.)])?(?:단[,，]|다만|단지|그러나|하지만|그런데|이경우|그경우|그외|'
    r'이때|그때|이를|이것|그것|이에|따라서|그러므로|또한|그리고|또는|혹은|예외|제외)'
)


def _compact(text: str) -> str:
    return re.sub(r'\s+', '', text).casefold()


def _heading(text: str) -> str:
    text = re.sub(r'^[*□■○●※•▶◆★]+', '', _compact(text)).rstrip(':：')
    for left, right in [('〈', '〉'), ('<', '>'), ('[', ']'), ('(', ')')]:
        if text.startswith(left) and text.endswith(right):
            return text[1:-1]
    return text


def neutral_instruction_heading(text: str) -> bool:
    """A nonsemantic label may accompany an independently grounded body/target.

    Phase, action-category and patient-condition headings still belong to the
    instruction's meaning. A selectable glyph is never a neutral text label.
    """
    return (not re.search(r':(?:un)?selected:|[□☐☑☒■▣✓✔√●○]', text)
            and _heading(text) in _NEUTRAL_LABELS)


def _section_heading(text: str, condition: str) -> bool:
    if _heading(text) in _LABELS:
        return True
    if re.fullmatch(r'(?:진료|귀가|검사|수술|퇴원)(?:전|후)(?:준비|주의|안내)사항', _heading(text)):
        return True
    numbered = re.match(r'^\s*\d+\.\s+', text)
    decorated = re.match(r'^\s*[※◆■★]\s+', text)
    if not numbered and not decorated:
        return False
    title = re.sub(r'^(?:\d+\.|[※◆■★])\s*', '', text.strip())
    if len(title) > 70 or re.search(r'하세요|하십시오|합니다|금지|중단|해야', title):
        return False
    # Preserve a complete title and its explicit condition, never a shortened target.
    tail = re.search(r'\(([^()]+)\)\s*$', title)
    if tail and re.search(r'경우|대상|환자|한해', tail[1]):
        if _compact(tail[1]) != condition:
            return False
        title = title[:tail.start()].strip()
    elif re.search(r'경우|대상자|환자는|분은', title):
        return False
    return bool(re.search(r'(?:안내|주의사항|절차|계획)$', title)
                or numbered and re.fullmatch(r'[가-힣\s]+(?:과|센터)', title))


def standalone_aftercare(text: str) -> bool:
    """An explicit aftercare heading does not require a future appointment."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        return False
    heading = _heading(lines[0])
    if re.search(r'예약|다음|방문|접수|수납|준비', heading):
        return False
    return bool(re.fullmatch(r'.{0,30}(?:귀가|퇴원|검사|수술|주입)후.{0,20}(?:안내|주의사항)', heading))


@dataclass(frozen=True)
class InstructionQuote:
    text: str
    sources: tuple[tuple[int, str], ...]
    condition: str | None
    scope: tuple[str, ...] | None
    allow_split: bool = True
    headers: frozenset[int] = frozenset()
    decorations: frozenset[int] = frozenset()
    literal_sources: frozenset[int] = frozenset()
    body_sources: frozenset[int] = frozenset()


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
    condition = _compact(quote.condition or '')
    leading = set()
    for key, text in sources:
        if not _section_heading(text, condition):
            break
        leading.add(key)
    # Table roles determine the header even when model citations are out of order.
    header_ids = quote.headers | leading
    sources = tuple(pair for pair in sources if pair[0] in header_ids) + tuple(
        pair for pair in sources if pair[0] not in header_ids)
    count = 0
    while count < len(sources):
        if sources[count][0] in quote.headers or _section_heading(sources[count][1], condition):
            count += 1
            continue
        # A condition heading must match in full; preserve it instead of dropping it.
        match = next((end for end in range(count + 1, len(sources) + 1)
                      if condition and not any(key in quote.body_sources for key, _ in sources[count:end])
                      and _heading(''.join(text for _, text in sources[count:end])) == condition), None)
        if match is None:
            break
        count = match
    if count == len(sources):
        # A complete body value such as "진료 전" may also look like a heading.
        # Explicit body ownership wins only when the quote preserves it in full.
        if (all(key in quote.body_sources and key not in quote.headers for key, _ in sources)
                and _compact(''.join(text for _, text in sources)) == _compact(quote.text)):
            count = 0
        else:
            return None
    headers = [text for _, text in sources[:count]]
    body_text = quote.text
    for header in headers:
        if _compact(body_text).startswith(_compact(header)):
            pattern = r'^\s*' + r'\s*'.join(re.escape(c) for c in header if not c.isspace())
            body_text = re.sub(pattern, '', body_text, count=1, flags=re.IGNORECASE).lstrip()
    body = _compact(body_text)
    rendered = '\n'.join([*headers, body_text]) if headers else quote.text
    if condition and condition not in _compact(rendered):
        parts = re.split(r'\s+/\s+|[;\r\n]+', quote.condition or '')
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
    # A sender introduction can share the first OCR line with the instruction.
    prefix = re.match(r'^(?:안녕하세요[.!?]?)*(?:[가-힣A-Za-z0-9]+(?:병원|의원|센터|검사실|내시경실)입니다[.!?])',
                      _compact(item.sources[0][1]))
    if prefix and _compact(source_text)[prefix.end():] == item.body:
        return '\n'.join([*item.headings, source_text])
    if item.body == _compact(strip_instruction_heading(source_text)):
        return '\n'.join([*item.headings, source_text])
    without_labels = _compact(''.join(_ADMIN_LABEL.sub('', strip_instruction_heading(text), count=1)
                                     for _, text in item.sources))
    if item.body == without_labels:
        return item.rendered
    # Return the source spelling, so omitted decoration is not lost in the result.
    restored = '\n'.join([*item.headings, source_text])
    visual_lines = {comparison_text(line, visual=True)
                    for key, text in item.sources if key in item.quote.decorations
                    and key not in item.quote.literal_sources for line in text.splitlines()}
    normalized_quote = ''.join(comparison_text(line, visual=comparison_text(line, visual=True) in visual_lines)
                               for line in item.quote.text.splitlines())
    normalized_source = ''.join(_compact(text) if key in item.quote.literal_sources else
                                comparison_text(text, visual=key in item.quote.decorations)
                                for key, text in item.sources)
    normalized_headers = ''.join(comparison_text(text) for text in item.headings)
    if normalized_quote in {normalized_source, normalized_headers + normalized_source}:
        return restored
    # Flowchart arrows may be visible in the image but absent from OCR text.
    steps = re.split(r'\s+→\s+', item.quote.text)
    if len(steps) > 1 and all(step.strip() for step in steps):
        source_steps = re.split(r'\s+→\s+', source_text)
        if _compact(''.join(steps)) == _compact(''.join(source_steps)):
            return '\n'.join([*item.headings, *source_steps])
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


def _covered_group(items: list[_Prepared], *, independent_scopes: bool = False) -> bool:
    if (not independent_scopes and any(item.quote.condition for item in items)
            and not all(item.quote.condition for item in items)):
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


def _groups(prepared, *, same_scope: bool = True):
    remaining = {i for i, item in enumerate(prepared) if item and item.quote.allow_split}
    while remaining:
        group = {remaining.pop()}
        source_ids = {key for i in group for key, _ in prepared[i].sources}
        scope = prepared[next(iter(group))].quote.scope
        while True:
            connected = {i for i in remaining if (not same_scope or prepared[i].quote.scope == scope)
                         and source_ids.intersection(key for key, _ in prepared[i].sources)}
            if not connected:
                break
            group.update(connected)
            remaining.difference_update(connected)
            source_ids.update(key for i in connected for key, _ in prepared[i].sources)
        yield sorted(group)


def _independent_scopes(items: list[_Prepared]) -> bool:
    """Allow a complete conditional sentence to retain its narrower target set."""
    if any(not item.quote.scope or item.headings for item in items):
        return False
    scopes = {item.quote.scope for item in items}
    common = {item.quote.scope for item in items if not item.quote.condition}
    if len(scopes) < 2 or len(common) != 1:
        return False
    common_scope = set(next(iter(common)))
    source = _compact(''.join(text for _, text in _distinct(sorted(
        dict(pair for item in items for pair in item.sources).items()))))
    conditional_start = len(source)
    common_end = 0
    for item in items:
        condition = _compact(item.quote.condition or '')
        start = source.find(item.body)
        if start < 0:
            return False
        if condition and (not set(item.quote.scope) < common_scope
                          or not item.body.startswith(condition)
                          or not re.search(r'(?:경우|때|대상자(?:는|만)?|환자(?:는|만|께서는)|'
                                           r'분(?:은|만|께서는)|고객께서는)$', condition)
                          or _DEPENDENT_START.match(item.body)):
            return False
        if condition:
            conditional_start = min(conditional_start, start)
        else:
            common_end = max(common_end, start + len(item.body))
    return common_end <= conditional_start


def coalesced_instruction_quotes(quotes: list[InstructionQuote]) -> list[tuple[list[int], str]]:
    """Recover a complete shared source when fragments cannot stand on their own."""
    prepared = [_prepare(quote) for quote in quotes]
    resolved = validate_instruction_quotes(quotes)
    result = []
    for group in _groups(prepared):
        if len(group) < 2 or all(resolved[i] is not None for i in group):
            continue
        if any(resolved[i] is not None for i in group) and not all(quotes[i].condition for i in group):
            continue
        # Merge only complete coverage of overlapping source lines, without excluded context.
        if any(item.sources != _distinct(item.quote.sources)
               for item in (prepared[i] for i in group)):
            continue
        sources = _distinct(sorted(dict(pair for i in group for pair in prepared[i].sources).items()))
        source_text = '\n'.join(text for _, text in sources)
        # Restore a shared paragraph in full, including its leading list marker.
        source = _compact(re.sub(r'^\s*[■◆•※]\s*', '', source_text, count=1))
        if not _sentence_boundaries(source):
            continue
        spans = []
        for i in group:
            body = re.sub(r'^[■◆•※]', '', prepared[i].body, count=1)
            own_source = _compact(''.join(text for _, text in prepared[i].sources))
            if not body or source.count(body) != 1 or body not in own_source:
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
    # A shared OCR line may end one sentence and begin another. Keep each
    # sentence's targets; only its text coverage is checked across the group.
    for group in _groups(prepared, same_scope=False):
        items = [prepared[i] for i in group]
        if (_independent_scopes(items)
                and _covered_group(items, independent_scopes=True)):
            for i in group:
                result[i] = prepared[i].rendered
    return result
