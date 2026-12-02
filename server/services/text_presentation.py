"""Position-aware decoration rules shared by OCR and source comparison."""
import re


_BULLET = re.compile(r'^[ \t]*([◆•‣★☆※♡♥]+)[ \t]*(?=[가-힣A-Za-z0-9])', re.MULTILINE)
_ASTERISK = re.compile(r'^[ \t]*([*＊·ㆍ]+)[ \t]*(?=[가-힣A-Za-z])', re.MULTILINE)
_VISUAL_BULLET = re.compile(r'^[ \t]*([→←↑↓□☐☑☒■▣▪▫✓✔√●○]+)[ \t]+(?=[가-힣A-Za-z])', re.MULTILINE)
_PERIOD = re.compile(r'(?<=[다요오])\.(?=[ \t]*(?:\n|$))')
_INSTRUCTION_HEADING = re.compile(
    r'^[ \t]*[◆•■※* \t]*(?:준비\s*물|준비\s*사항|주의\s*사항|안내\s*사항)[ \t]*(?:[:：]|\*{2,})[ \t]*')


def marker_only(text):
    """A glyph candidate has no words; its purpose still requires visual evidence."""
    return bool(re.fullmatch(r'[◆•‣★☆※♡♥□☐☑☒■▣▪▫✓✔√●○]+|:(?:un)?selected:',
                             re.sub(r'\s+', '', text)))


def instruction_heading_span(text):
    match = _INSTRUCTION_HEADING.match(text)
    return match.span() if match else None


def strip_instruction_heading(text):
    span = instruction_heading_span(text)
    return text[span[1]:] if span else text


def decoration_spans(text: str, *, visual: bool = False) -> list[tuple[int, int]]:
    spans = [match.span(1) for match in _BULLET.finditer(text)]
    spans.extend(match.span(1) for match in _ASTERISK.finditer(text))
    spans.extend(match.span() for match in _PERIOD.finditer(text))
    if visual:
        spans.extend(match.span(1) for match in _VISUAL_BULLET.finditer(text))
    return spans


def comparison_text(text: str, *, visual: bool = False) -> str:
    ignored = {i for start, end in decoration_spans(text, visual=visual) for i in range(start, end)}
    return ''.join(char for i, char in enumerate(text) if i not in ignored and not char.isspace()).casefold()


def quote_in_source(source: str, quote: str) -> bool:
    needle = comparison_text(quote)
    return bool(needle) and needle in comparison_text(source)


def decoration_word(text: str, word: str, *, span=None, visual: bool = False) -> bool:
    """Unknown token offsets are safe only when every occurrence is decoration."""
    return word_in_spans(text, word, decoration_spans(text, visual=visual), span=span)


def word_in_spans(text, word, allowed, *, span=None):
    word = word.strip()
    if not word:
        return False
    ignored = {i for start, end in allowed for i in range(start, end)}
    if (isinstance(span, list) and len(span) == 2 and all(type(n) is int for n in span)
            and 0 <= span[0] < span[1] <= len(text) and text[span[0]:span[1]].strip() == word):
        occurrences = [span]
    else:
        occurrences = [match.span() for match in re.finditer(re.escape(word), text)]
    return bool(occurrences) and all(
        all(i in ignored or text[i].isspace() for i in range(start, end)) for start, end in occurrences)
