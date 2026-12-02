"""Validate image-based selection observations against their textual anchors."""
import re
from collections import Counter

from .evidence_text import EvidenceStructure, same_image
from .validation_result import IssueKind
from .text_presentation import marker_only

_OPTION_SEPARATOR = r'[\s,，/·ㆍ:：;()（）\[\]□☐☑☒■✓✔√●○]'

def compact(text):
    return re.sub(r'\s+', '', text).casefold() if isinstance(text, str) else ''


def text_anchor(source):
    text = compact(source.text)
    return source.kind != 'selection_mark' and bool(text) and not marker_only(text)


class SelectionValidator:
    def __init__(self, evidence, observations, image_pages):
        self.evidence = evidence
        self.structure = EvidenceStructure(evidence)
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
        ids = set(ids)
        sources = [self.evidence[ref] for ref in item['evidence_ids']
                   if self.structure.covers(ids, ref) and text_anchor(self.evidence[ref])]
        target = compact(item['target_text'])
        if item['role'] == 'list_marker' and any(
                compact(self.evidence[ref].text) == target and self.structure.ordinal_row_ids(ref) & ids
                for ref in item['evidence_ids']):
            return True
        if item['role'] in {'emphasis', 'list_marker'} and any(
                compact(source.text).lstrip('□☐☑☒■▣▪▫✓✔√●○') in target
                for source in sources if compact(source.text).lstrip('□☐☑☒■▣▪▫✓✔√●○')):
            # One highlight can cover several independently cited lines.
            return True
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

    def decoration_ids(self, raw):
        if not self.enabled or self.check(raw, quote=raw.get('text')) is not None:
            return set()
        return set().union(*(self.structure.project([ref], raw.get('evidence_ids', []))
                             for key in raw.get('selection_ids', []) if self.items[key]['role'] == 'list_marker'
                             for ref in self.items[key]['evidence_ids']))

    def text_citation_ids(self, raw):
        if not self.enabled or self.check(raw, quote=raw.get('text')) is not None:
            return set()
        marked = set().union(*(self.structure.project([ref], raw.get('evidence_ids', []))
                              for key in raw.get('selection_ids', []) for ref in self.items[key]['evidence_ids']
                              if text_anchor(self.evidence[ref])))
        return {ref for ref in marked if text_anchor(self.evidence[ref])}

    def marker_citation_ids(self, raw):
        if not self.enabled or self.check(raw, quote=raw.get('text')) is not None:
            return set()
        return {ref for key in raw.get('selection_ids', []) for ref in self.items[key]['evidence_ids']
                if ref in raw.get('evidence_ids', []) and marker_only(self.evidence[ref].text)}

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

    def label_text(self, evidence_id):
        """Reuse a source's verified list marker without inferring a choice."""
        source = self.evidence[evidence_id]
        related = [(key, item) for key, item in self.items.items()
                   if isinstance(item.get('evidence_ids'), list)
                   and self.structure.equivalent_ids(evidence_id).intersection(item['evidence_ids'])]
        if any(key in self.invalid or item['role'] in {'choice', 'unclear'} for key, item in related):
            return source.text
        ids = [key for key, item in related if item['role'] == 'list_marker'
               and self.target_supported(item, [evidence_id])]
        return self.comparison_text({'evidence_ids': [evidence_id], 'selection_ids': ids}, source.text)

    def instruction_source(self, raw, evidence_id, text):
        """Project an exhaustive option list without discarding surrounding prose."""
        targets = self._option_targets(raw, evidence_id, text)
        return '\n'.join(targets) if targets else text

    def instruction_quote(self, raw):
        """Use the same proven option-list representation for source and quote."""
        text = self.comparison_text(raw, (raw.get('text') or '').strip())
        symbols = {compact(self.evidence[ref].text) for ref in self.marker_citation_ids(raw)}
        text = '\n'.join(line for line in text.splitlines() if compact(line) not in symbols)
        for ref in raw.get('body_evidence_ids') or []:
            if ref not in self.evidence:
                continue
            targets = self._option_targets(raw, ref, self.evidence[ref].text)
            if not targets:
                continue
            patterns = [r'[ \t]*'.join(re.escape(char) for char in target if not char.isspace())
                        for target in targets]
            pattern = r'(?m)^' + _OPTION_SEPARATOR + '*' + (_OPTION_SEPARATOR + '*').join(patterns) + _OPTION_SEPARATOR + '*$'
            # Only a complete quoted option row can be normalized. Any added
            # condition, omitted target, changed value or order keeps the mismatch.
            text = re.sub(pattern, lambda _: '\n'.join(targets), text)
        return text

    def _option_targets(self, raw, evidence_id, text):
        if not self.enabled or self.check(raw, quote=raw.get('text')) is not None:
            return []
        choices = [(key, item) for key, item in self.items.items()
                   if key not in self.invalid and key not in self.conflicts and item['role'] == 'choice'
                   and self.structure.equivalent_ids(evidence_id).intersection(item['evidence_ids'])]
        if len(choices) < 2 or len({item['group_id'] for _, item in choices}) != 1:
            return []
        source = compact(re.sub(r':(?:un)?selected:', '', text))
        spans = []
        for key, item in choices:
            target = compact(item['target_text'])
            if not target or source.count(target) != 1:
                return []
            start = source.index(target)
            spans.append((start, start + len(target), key, item))
        spans.sort()
        if any(left[1] > right[0] for left, right in zip(spans, spans[1:])):
            return []
        remainder, cursor = '', 0
        for start, end, _, _ in spans:
            remainder += source[cursor:start]
            cursor = end
        remainder += source[cursor:]
        if not re.fullmatch(_OPTION_SEPARATOR + '*', remainder):
            return []
        targets = [item['target_text'] for _, _, key, item in spans
                   if key in raw['selection_ids'] and item['state'] == 'selected']
        return targets
