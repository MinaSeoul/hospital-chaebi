import type { EvidenceView } from './viewModel';

const FRAGMENT = /^[가-힣]{1,2}[)\].,]?$/;

function openParens(text: string): number {
  return (text.match(/[(\[]/g)?.length ?? 0) - (text.match(/[)\]]/g)?.length ?? 0);
}

function near(a: EvidenceView, b: EvidenceView): boolean {
  if (a.page !== b.page) return false;
  if (!a.bbox || !b.bbox) return true;
  const height = a.bbox[3] - a.bbox[1];
  const gap = b.bbox[1] - a.bbox[3];
  const overlap = Math.min(a.bbox[2], b.bbox[2]) - Math.max(a.bbox[0], b.bbox[0]);
  return gap > -height && gap < height * 1.5 && overlap > 0;
}

export function evidenceLines(evidence: readonly EvidenceView[]): { key: string; text: string }[] {
  const out: { key: string; text: string; last: EvidenceView }[] = [];
  for (const e of evidence) {
    const text = e.text.replace(/\s+/g, ' ').trim();
    if (!text) continue;
    const prev = out[out.length - 1];
    const joins = prev && near(prev.last, e) && (openParens(prev.text) > 0 || (FRAGMENT.test(text) && /[가-힣]$/.test(prev.text)));
    if (prev && joins) {
      prev.text += /[가-힣]$/.test(prev.text) && /^[가-힣]/.test(text) ? text : ` ${text}`;
      prev.last = e;
      continue;
    }
    out.push({ key: e.id, text, last: e });
  }
  const seen = new Set<string>();
  return out
    .filter((line) => {
      const k = line.text.replace(/\s/g, '');
      if (seen.has(k)) return false;
      seen.add(k);
      return true;
    })
    .map(({ key, text }) => ({ key, text }));
}
