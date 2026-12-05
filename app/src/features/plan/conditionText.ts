import { stripListMarks, tidyText } from './tidyText';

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

// ‘…가입자로’, ‘…하고’처럼 문장이 이어지다 잘린 조각은 조건이 아니라 본문의 앞부분이라 칩으로 따로 떼지 않는다.
const DANGLING_END = /(?:으?로|이?며|하고|이고|해서|하여|이라|인데|지만|거나)$/;

// 줄바꿈을 공백으로 바꾸기 전에 각 줄 앞의 목록 기호를 먼저 뺀다. 순서가 바뀌면 둘째 줄의 기호가 문장 가운데에 남는다.
const oneLine = (s: string) => stripListMarks(s).replace(/\n+/g, ' ');

export function instructionPresentation(text: string, condition: string | null | undefined) {
  if (!condition || DANGLING_END.test(base(oneLine(condition)))) return { text: tidyText(text), condition: null };
  const clean = tidyText(oneLine(text)), label = base(oneLine(condition));
  const stripped = withoutLeadingCondition(clean, label);
  if (stripped !== clean) return { text: stripped, condition: label };
  // 본문에 흩어진 조건·시각을 칩으로 다시 나열하지 않는다. 원문은 그대로 남긴다.
  const compact = (s: string) => s.replace(/\s+/g, '');
  if (condition.split(/\n/).every(part => !part.trim() || compact(clean).includes(compact(part)))) {
    return { text: clean, condition: null };
  }
  return { text: clean, condition: label };
}
