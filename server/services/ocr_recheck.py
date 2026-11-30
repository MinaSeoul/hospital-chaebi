"""Re-read nearby printed lines together, preserving source text and coordinates."""
import asyncio
import math
import re
from io import BytesIO

from azure.core.exceptions import AzureError
from PIL import Image

from .document_intelligence import analyze_read
from .text_presentation import comparison_text


RECHECK_TIMEOUT_SECONDS = 10
RECHECK_BATCH_TIMEOUT_SECONDS = 20
RECHECK_MAX_CALLS = 4
RECHECK_CONCURRENCY = 2
RECHECK_CONFIDENCE = 0.8
RECHECK_VERSION = 'printed-line-2'


def _norm(text):
    return re.sub(r'\s+', '', text or '')


def _box(value):
    if (not isinstance(value, list) or len(value) != 4
            or any(type(n) not in (int, float) or not math.isfinite(n) for n in value)):
        return None
    x1, y1, x2, y2 = value
    return value if 0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1 else None


def _overlap(a, b):
    area = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return area / min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))


def confirmed_word(word):
    record = word.get('recheck') or {}
    score = record.get('confidence')
    threshold = record.get('threshold', RECHECK_CONFIDENCE)
    return (record.get('version') in {'printed-line-1', RECHECK_VERSION} and record.get('status') == 'confirmed'
            and record.get('text') == word.get('text') and record.get('bbox') == word.get('bbox')
            and type(score) in (int, float) and type(threshold) in (int, float)
            and RECHECK_CONFIDENCE <= threshold <= score <= 1)


def _priority(group):
    text = group[0]['text']
    return 0 if re.search(r'\d\s*(?:층|호|년|월|일|시|분)|\d:\d|금식|복용|복약|검사명|진료과|장소', text) else 1


def _lines(prepared):
    evidence = {item['id']: item for item in prepared.get('evidence', [])}
    groups = {}
    for word in prepared.get('quality', {}).get('low_confidence_words', []):
        if word.get('recheck') or not _box(word.get('bbox')) or not re.search(r'[가-힣A-Za-z0-9]', word.get('text', '')):
            continue
        choices = [evidence[key] for key in word.get('evidence_ids', []) if key in evidence
                   and evidence[key].get('kind') == 'line' and _box(evidence[key].get('bbox'))]
        choices = [line for line in choices if len(_norm(line.get('text'))) >= 4
                   and _norm(word.get('text')) in _norm(line.get('text'))
                   and not any(style.get('is_handwritten') for style in line.get('style_hints', []))]
        if choices:
            line = min(choices, key=lambda item: len(item['text']))
            groups.setdefault(line['id'], (line, []))[1].append(word)
    return sorted(groups.values(), key=_priority)


def _union(boxes):
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _regions(prepared):
    regions = []
    for group in sorted(_lines(prepared), key=lambda g: (g[0]['bbox'][1], g[0]['bbox'][0])):
        box = group[0]['bbox']
        for region in reversed(regions):
            boxes = [line['bbox'] for line, _ in region]
            combined = _union([*boxes, box])
            height = min(b[3] - b[1] for b in [*boxes, box])
            previous = boxes[-1]
            overlap_x = max(0, min(previous[2], box[2]) - max(previous[0], box[0]))
            same_column = overlap_x >= .5 * min(previous[2] - previous[0], box[2] - box[0])
            gap_y = max(0, box[1] - previous[3], previous[1] - box[3])
            # Limit vertical growth so a long paragraph does not shrink small text.
            if same_column and gap_y <= 1.5 * height and combined[3] - combined[1] <= 8 * height:
                region.append(group)
                break
        else:
            regions.append([group])
    return sorted(regions, key=lambda region: min(_priority(group) for group in region))


def _crop(image, box, *, line_height=None):
    width, height = image.size
    pad_y = max(12, (line_height or box[3] - box[1]) * height * .7)
    rect = (max(0, math.floor(box[0] * width - 24)), max(0, math.floor(box[1] * height - pad_y)),
            min(width, math.ceil(box[2] * width + 24)), min(height, math.ceil(box[3] * height + pad_y)))
    cropped = image.crop(rect).convert('RGB')
    # Small text benefits from a larger input; colour and annotations remain unchanged.
    reference_height = (line_height or box[3] - box[1]) * height
    reference_height += 2 * max(12, reference_height * .7)
    factor = min(4, max(1, 224 / reference_height), 4096 / cropped.width, 4096 / cropped.height)
    cropped = cropped.resize((round(cropped.width * factor), round(cropped.height * factor)), Image.Resampling.LANCZOS)
    output = BytesIO()
    cropped.save(output, format='PNG')
    return output.getvalue(), rect


def _line_text(text):
    text = comparison_text(text or '')
    # Label separators may be added by OCR; time separators must match exactly.
    return re.sub(r'(?<!\d)[:：]|[:：](?!\d)', '', text)


def _mapped_box(entry, width, height, rect, size):
    polygon = entry.get('polygon') or []
    if len(polygon) != 8 or any(type(n) not in (int, float) or not math.isfinite(n) for n in polygon):
        return None
    mapped = [
        (rect[0] + min(polygon[::2]) / width * (rect[2] - rect[0])) / size[0],
        (rect[1] + min(polygon[1::2]) / height * (rect[3] - rect[1])) / size[1],
        (rect[0] + max(polygon[::2]) / width * (rect[2] - rect[0])) / size[0],
        (rect[1] + max(polygon[1::2]) / height * (rect[3] - rect[1])) / size[1],
    ]
    return _box(mapped)


def _matching_lines(raw, page, line, rect, size):
    expected = _line_text(line['text'])
    entries = page.get('lines', [])
    exact = [entry for entry in entries if _line_text(entry.get('content')) == expected
             and not _handwritten_line(raw, entry)]
    if exact:
        return exact
    # Read may split a wide Layout line into columns, interleaved with another row.
    source = line['bbox']
    row = []
    for entry in entries:
        box = _mapped_box(entry, page['width'], page['height'], rect, size)
        if not box:
            continue
        center = (box[1] + box[3]) / 2
        height = min(box[3] - box[1], source[3] - source[1])
        overlap = min(box[3], source[3]) - max(box[1], source[1])
        if (source[1] <= center <= source[3] and overlap >= height * .6
                and min(box[2], source[2]) > max(box[0], source[0])):
            row.append((box, entry))
    row.sort(key=lambda pair: pair[0][0])
    if len(row) < 2 or any(_handwritten_line(raw, entry) for _, entry in row):
        return []
    # Compare the entire row, including numbers, conditions and negation.
    return [entry for _, entry in row] if _line_text(''.join(entry['content'] for _, entry in row)) == expected else []


def _confirmed(raw, line, words, rect, size, threshold=RECHECK_CONFIDENCE):
    pages = raw.get('pages') or []
    if len(pages) != 1 or pages[0].get('unit') != 'pixel':
        return []
    page = pages[0]
    width, height = page.get('width', 0), page.get('height', 0)
    if width <= 0 or height <= 0:
        return []
    # A changed number, negation or other character leaves the original warning intact.
    lines = _matching_lines(raw, page, line, rect, size)
    if not lines:
        return []
    found = []
    for word in words:
        matches = []
        for entry in page.get('words', []):
            span = entry.get('span') or {}
            if not any(any(s['offset'] <= span.get('offset', -1)
                           and span.get('offset', -1) + span.get('length', 0) <= s['offset'] + s['length']
                           for s in candidate.get('spans', [])) for candidate in lines):
                continue
            mapped = _mapped_box(entry, width, height, rect, size)
            if mapped and _overlap(mapped, word['bbox']) >= .6:
                matches.append(entry)
        scores = [entry.get('confidence') for entry in matches]
        if (matches and _norm(word['text']) in _norm(''.join(e.get('content', '') for e in matches))
                and all(type(score) in (int, float) and threshold <= score <= 1 for score in scores)):
            found.append((word, min(scores)))
    return found


def _handwritten_line(raw, line):
    """A handwritten neighbour must not block an unrelated printed line."""
    for style in raw.get('styles', []):
        if not style.get('isHandwritten'):
            continue
        left, right = style.get('spans') or [], line.get('spans') or []
        if not left or not right:
            return True
        if any(type(span.get('offset')) is not int or type(span.get('length')) is not int
               or span['offset'] < 0 or span['length'] <= 0 for span in [*left, *right]):
            return True
        if any(a['offset'] < b['offset'] + b['length'] and b['offset'] < a['offset'] + a['length']
               for a in left for b in right):
            return True
    return False


async def recheck_words(data, prepared, *, limit=RECHECK_MAX_CALLS):
    await recheck_pages([(data, prepared)], limit=limit)


async def recheck_pages(inputs, *, limit=RECHECK_MAX_CALLS):
    """Primary OCR must finish first. The optional pass shares one request budget."""
    jobs, summaries = [], []
    for page_index, (data, prepared) in enumerate(inputs):
        if not prepared or prepared.get('processing_status') != 'succeeded':
            continue
        regions = _regions(prepared)
        if not regions:
            continue
        summary = {'eligible_lines': sum(len(r) for r in regions), 'regions': len(regions),
                   'attempted_regions': 0, 'confirmed_words': 0, 'deferred_regions': len(regions),
                   'unavailable_regions': 0}
        prepared['quality']['recheck_summary'] = summary
        summaries.append((prepared, summary))
        for index, region in enumerate(regions):
            jobs.append((min(_priority(g) for g in region), index, page_index, data, prepared, region, summary))
    # Each page gets its highest-priority region before a second region of that priority.
    jobs.sort(key=lambda job: job[:3])
    selected = jobs[:max(0, min(limit, RECHECK_MAX_CALLS))]
    for index, job in enumerate(jobs):
        for _, words in job[5]:
            for word in words:
                word['recheck'] = {'version': RECHECK_VERSION, 'status': 'deferred',
                                   'reason': 'time_budget' if index < len(selected) else 'call_budget'}
    semaphore = asyncio.Semaphore(RECHECK_CONCURRENCY)
    service_unavailable = asyncio.Event()

    async def read_region(job):
        _, _, _, data, prepared, region, summary = job
        async with semaphore:
            words = [word for _, items in region for word in items]
            if service_unavailable.is_set():
                for word in words:
                    word['recheck']['reason'] = 'service_unavailable'
                return
            threshold = max(RECHECK_CONFIDENCE, prepared['quality'].get('review_threshold', RECHECK_CONFIDENCE))
            record = {'version': RECHECK_VERSION, 'status': 'unresolved', 'model': 'prebuilt-read', 'threshold': threshold}
            for word in words:
                word['recheck'] = dict(record)
            summary['deferred_regions'] -= 1
            try:
                boxes = [line['bbox'] for line, _ in region]
                with Image.open(BytesIO(data)) as image:
                    size = image.size
                    payload, rect = _crop(image, _union(boxes), line_height=min(b[3] - b[1] for b in boxes))
                summary['attempted_regions'] += 1
                async with asyncio.timeout(RECHECK_TIMEOUT_SECONDS):
                    raw = await analyze_read(payload)
                for line, items in region:
                    for word, score in _confirmed(raw, line, items, rect, size, threshold):
                        word['recheck'].update(status='confirmed', text=word['text'], bbox=word['bbox'], confidence=score)
            except (AzureError, TimeoutError, ValueError, OSError, TypeError, KeyError) as error:
                if isinstance(error, (AzureError, TimeoutError)):
                    service_unavailable.set()
                summary['unavailable_regions'] += 1
                for word in words:
                    word['recheck']['status'] = 'unavailable'
            except asyncio.CancelledError:
                summary['unavailable_regions'] += 1
                for word in words:
                    word['recheck']['status'] = 'unavailable'
                raise

    try:
        async with asyncio.timeout(RECHECK_BATCH_TIMEOUT_SECONDS):
            async with asyncio.TaskGroup() as group:
                for job in selected:
                    group.create_task(read_region(job))
    except TimeoutError:
        pass
    finally:
        for prepared, summary in summaries:
            words = prepared['quality']['low_confidence_words']
            summary['confirmed_words'] = sum(confirmed_word(word) for word in words)
            warnings = prepared.get('warnings') or []
            if warnings and all(item.get('code') == 'low_word_confidence' for item in warnings):
                prepared['quality']['needs_review'] = any(not confirmed_word(word) for word in words)
