"""Validate image-based selection observations against their textual anchors."""
import re
from collections import Counter

from .evidence_text import same_image
from .validation_result import IssueKind


def compact(text):
    return re.sub(r'\s+', '', text).casefold() if isinstance(text, str) else ''


def text_anchor(source):
    text = compact(source.text)
    return (source.kind != 'selection_mark' and bool(text)
            and not re.fullmatch(r'[□☐☑☒■▣▪▫✓✔√●○①-⑳㉑-㉟]+|:(?:un)?selected:', text))


class SelectionValidator:
    def __init__(self, evidence, observations, image_pages):
        self.evidence = evidence
        self.enabled = observations is not None
        self.items = {}
        self.invalid = set()
        self.conflicts = set()
        if not isinstance(observations, list):
            return
        counts = Counter(item.get('id') for item in observations
                         if isinstance(item, dict) and isinstance(item.get('id'), str))
        for item in observations:
            if not isinstance(item, dict) or not isinstance(item.get('id'), str):
                continue
            key = item['id']
            self.items[key] = item
            refs = item.get('evidence_ids')
            valid_refs = (isinstance(refs, list) and bool(refs)
                          and all(isinstance(ref, str) and ref in evidence for ref in refs)
                          and len(set(refs)) == len(refs))
            sources = [evidence[ref] for ref in refs] if valid_refs else []
            text_sources = [source for source in sources if text_anchor(source)]
            quote = compact(item.get('target_text'))
            joined = compact(''.join(source.text for source in text_sources))
            role, state = item.get('role'), item.get('state')
            valid_state = ((role == 'choice' and state in {'selected', 'unselected', 'unclear'})
                           or (role in {'list_marker', 'emphasis'} and state == 'not_applicable')
                           or (role == 'unclear' and state == 'unclear'))
            if (counts[key] != 1 or not valid_state or not text_sources or not quote
                    or not (quote in joined or any(quote in compact(source.text) for source in text_sources))
                    or not all(same_image(text_sources[0], source) for source in sources)
                    or text_sources[0].page not in image_pages
                    or item.get('cardinality') not in {'single', 'multiple', 'none'}
                    or (role == 'choice' and (not isinstance(item.get('group_id'), str)
                                             or not item['group_id'].strip() or item['cardinality'] == 'none'))):
                self.invalid.add(key)
        groups = {}
        for key, item in self.items.items():
            if key in self.invalid or item['role'] != 'choice':
                continue
            groups.setdefault(item['group_id'], []).append(key)
        for keys in groups.values():
            modes = {self.items[key]['cardinality'] for key in keys}
            selected = [key for key in keys if self.items[key]['state'] == 'selected']
            if len(modes) != 1 or ('single' in modes and len(selected) > 1):
                self.conflicts.update(keys)

    def check(self, raw, *, required=False, quote=None):
        """Return one finding; OCR mark confidence never decides a selection."""
        refs = raw.get('selection_ids')
        if not isinstance(refs, list) or any(not isinstance(ref, str) for ref in refs):
            return 'selection_missing'
        if len(set(refs)) != len(refs):
            return 'selection_invalid'
        if not refs:
            quoted = compact(quote)
            related_choice = any(key not in self.invalid and item['role'] == 'choice'
                                 and self.target_supported(item, raw.get('evidence_ids') or [])
                                 and compact(item['target_text']) in quoted
                                 for key, item in self.items.items())
            return 'selection_missing' if required or related_choice else None
        ids = raw.get('evidence_ids') or []
        for key in refs:
            if key not in self.items or key in self.invalid:
                return 'selection_invalid'
            item = self.items[key]
            if not self.target_supported(item, ids):
                return 'selection_wrong_target'
            target = compact(item['target_text'])
            if item['role'] in {'choice', 'unclear'} and quote and target not in compact(quote):
                return 'selection_wrong_target'
            if key in self.conflicts:
                return 'selection_conflict'
            if item['state'] == 'unclear':
                return 'selection_uncertain'
            if item['state'] == 'unselected':
                return 'selection_unselected'
        for candidate in raw.get('candidates') or []:
            if candidate.get('mark') != 'checkbox':
                continue
            if not any(self.items[key]['role'] == 'choice'
                       and compact(self.items[key]['target_text']) in compact(candidate.get('raw_text'))
                       and self.target_supported(self.items[key], candidate.get('evidence_ids') or [])
                       for key in refs):
                return 'selection_wrong_target'
        if required and not any(self.items[key]['role'] == 'choice'
                                and self.items[key]['state'] == 'selected' for key in refs):
            return 'selection_missing'
        return None

    def target_supported(self, item, ids):
        sources = [self.evidence[ref] for ref in item['evidence_ids']
                   if ref in ids and text_anchor(self.evidence[ref])]
        target = compact(item['target_text'])
        return (any(target in compact(source.text) for source in sources)
                or bool(sources) and target in compact(''.join(source.text for source in sources)))

    def apply(self, decision, raw, *, required=False, quote=None):
        code = self.check(raw, required=required, quote=quote)
        if code:
            reason = ('conflict' if code == 'selection_conflict' else
                      'ambiguous' if code == 'selection_uncertain' else 'insufficient_evidence')
            decision.require(IssueKind.INTERPRETATION, code, reason, raw.get('evidence_ids') or [])
        return code

    def selected(self, raw):
        return self.check(raw, required=True, quote=raw.get('raw_text') or raw.get('value')) is None

    def comparison_text(self, raw, text):
        """Separate a validated leading glyph from the words it decorates."""
        if not self.enabled or self.check(raw, quote=raw.get('text')) is not None:
            return text
        for key in raw.get('selection_ids', []):
            first = self.items[key]['target_text'].splitlines()[0].strip()
            if not first:
                continue
            target = r'\s*'.join(re.escape(char) for char in first if not char.isspace())
            text = re.sub(r'(?m)^[ \t]*[□☐☑☒■▣▪▫✓✔√●○]+[ \t]*(?=' + target + ')', '', text)
        return text

    def instruction_source(self, raw, evidence_id, text):
        """Project an exhaustive option list without discarding surrounding prose."""
        if not self.enabled or self.check(raw, quote=raw.get('text')) is not None:
            return text
        choices = [(key, item) for key, item in self.items.items()
                   if key not in self.invalid and key not in self.conflicts and item['role'] == 'choice'
                   and evidence_id in item['evidence_ids']]
        if len(choices) < 2 or len({item['group_id'] for _, item in choices}) != 1:
            return text
        source = compact(re.sub(r':(?:un)?selected:', '', text))
        spans = []
        for key, item in choices:
            target = compact(item['target_text'])
            if not target or source.count(target) != 1:
                return text
            start = source.index(target)
            spans.append((start, start + len(target), key, item))
        spans.sort()
        if any(left[1] > right[0] for left, right in zip(spans, spans[1:])):
            return text
        remainder, cursor = '', 0
        for start, end, _, _ in spans:
            remainder += source[cursor:start]
            cursor = end
        remainder += source[cursor:]
        if not re.fullmatch(r'[\s,，/·ㆍ:：;()（）\[\]□☐☑☒■✓✔√●○]*', remainder):
            return text
        targets = [item['target_text'] for _, _, key, item in spans
                   if key in raw['selection_ids'] and item['state'] == 'selected']
        return '\n'.join(targets) if targets else text
