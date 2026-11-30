"""Match low-confidence OCR tokens to the quoted part of their source line."""
import re
import unicodedata

from .text_presentation import comparison_text, decoration_word, instruction_heading_span, word_in_spans


def _norm(text):
    return re.sub(r'\s+', '', text).casefold()


def word_range(source, word):
    text = source.get('text', '')
    spans, tokens = source.get('spans') or [], word.get('spans') or []
    # Ambiguous UTF-16/grapheme offsets keep the original warning.
    if (len(spans) != 1 or len(tokens) != 1 or unicodedata.normalize('NFC', text) != text
            or any(ord(c) > 0xffff or unicodedata.category(c) in {'Mn', 'Mc', 'Me', 'Cf'} for c in text)):
        return None
    start, length = spans[0].get('offset'), spans[0].get('length')
    offset, count = tokens[0].get('offset'), tokens[0].get('length')
    if (any(type(n) is not int for n in (start, length, offset, count))
            or start < 0 or length != len(text) or count <= 0):
        return None
    left, right = offset - start, offset - start + count
    if not 0 <= left < right <= len(text) or _norm(text[left:right]) != _norm(word['text']):
        return None
    return [left, right]


def affects_quote(item, index, word, quote):
    ranges = item.low_confidence_ranges
    span = ranges[index] if index < len(ranges) else None
    if (not isinstance(span, list) or len(span) != 2 or any(type(n) is not int for n in span)
            or not 0 <= span[0] < span[1] <= len(item.text)
            or _norm(item.text[span[0]:span[1]]) != _norm(word)):
        return True
    chars, positions = [], []
    for pos, char in enumerate(item.text):
        if not char.isspace():
            folded = char.casefold()
            chars.append(folded)
            positions.extend([pos] * len(folded))
    text, needle = ''.join(chars), _norm(quote)
    if not needle:
        return True
    offsets = [m.start() for m in re.finditer('(?=' + re.escape(needle) + ')', text)]
    if not offsets:
        return True
    return any(positions[pos] < span[1] and span[0] < positions[pos + len(needle) - 1] + 1
               for pos in offsets)


def presentation_token(item, word, *, visual=False, index=None, labels=True):
    """Formatting and redundant labels cannot change an instruction's action."""
    if item.handwritten or item.input_needs_review:
        return False
    token = _norm(word)
    span = (item.low_confidence_ranges[index]
            if index is not None and index < len(item.low_confidence_ranges) else None)
    if decoration_word(item.text, word, span=span, visual=visual):
        return True
    if not labels:
        return False
    heading = instruction_heading_span(item.text)
    if heading and word_in_spans(item.text, word, [heading], span=span):
        return True
    label = comparison_text(item.text, visual=visual).rstrip(':：')
    if label in {'준비사항', '주의사항', '안내사항', '위치', '장소', '가야할곳(위치)', '순서', '번호'}:
        return bool(token and token in label)
    phase = re.fullmatch(r'(진료|검사|수술|퇴원|귀가)(전|후)', label)
    return bool(phase and token and token in phase[1] and phase[2] not in token)
