import { tidyText } from './tidyText';

const TRAILING_PUNCT = /[\s,.:·]+$/;

function base(condition: string): string {
  return tidyText(condition).replace(TRAILING_PUNCT, '');
}

export function conditionLabel(condition: string): string {
  const t = base(condition);
  const out = t
    .replace(/\s*의\s*경우(에는|에|는)?$/, '')
    .replace(/경우(에는|에|는)$/, '경우')
    .replace(/분(께서는|들은|은|는|의 경우)$/, '분')
    .trim();
  return out || t;
}

export function withoutLeadingCondition(text: string, condition: string | null | undefined): string {
  if (!condition) return text;
  const c = base(condition);
  const t = text.trimStart();
  if (!c || !t.startsWith(c)) return text;
  const after = t.slice(c.length);
  if (after && !/^[\s,:·]/.test(after)) return text;
  const rest = after.replace(/^[\s,:·]+/, '');
  return rest || text;
}

export function instructionPresentation(text: string, condition: string | null | undefined) {
  if (!condition) return { text: tidyText(text), condition: null };
  const clean = tidyText(text.replace(/\n+/g, ' ')), label = base(condition.replace(/\n+/g, ' '));
  const stripped = withoutLeadingCondition(clean, label);
  if (stripped !== clean) return { text: stripped, condition: label };
  // 본문에 흩어진 조건·시각을 칩으로 다시 나열하지 않는다. 원문은 그대로 남긴다.
  const compact = (s: string) => s.replace(/\s+/g, '');
  if (condition.split(/\n/).every(part => !part.trim() || compact(clean).includes(compact(part)))) {
    return { text: clean, condition: null };
  }
  return { text: clean, condition: label };
}
