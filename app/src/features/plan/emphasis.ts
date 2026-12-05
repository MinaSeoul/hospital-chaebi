/**
 * ‘꼭 지켜 주세요’ 문장에서 굵게 보여 줄 부분을 고른다. 문장은 안내문 원문 그대로 두고 굵기만 바꾼다.
 * - 언제: ‘검사 당일’, ‘전날’, ‘4시간 전부터’, ‘약 48시간 동안’, ‘밤 9시부터’, ‘08:30까지’
 * - 무엇을: ‘금식’, ‘중단’, ‘복용하지 마십시오’ 같은 금지·중단 표현과 ‘반드시’, ‘지참’
 */
export interface Segment {
  text: string;
  strong: boolean;
}

const WHEN = [
  String.raw`(?:검사|수술|시술|진료|내원)?\s?(?:전날|당일|전일|다음\s?날)`,
  String.raw`(?:약\s?)?\d+\s?(?:일|시간|분)\s?(?:전|후|동안|이내)(?:부터|까지)?`,
  String.raw`(?:오전|오후|아침|저녁|밤|새벽)\s?\d{1,2}\s?시(?:\s?\d{1,2}\s?분)?(?:\s?(?:부터|까지|이후))?`,
  String.raw`\d{1,2}\s?시(?:\s?\d{1,2}\s?분)?\s?(?:부터|까지|이후)`,
  String.raw`\d{1,2}:\d{2}(?:\s?(?:부터|까지))?`,
];
const WHAT = [
  String.raw`(?:복용|투약|섭취|드시|먹|마시|하)지\s?마(?:십시오|세요|시고)?`,
  String.raw`금식|금주|금연|금지|중단|중지|반드시|지참`,
];
const PATTERN = new RegExp([...WHEN, ...WHAT].join('|'), 'g');

export function emphasize(text: string): Segment[] {
  const out: Segment[] = [];
  let last = 0;
  for (const match of text.matchAll(PATTERN)) {
    const start = match.index ?? 0;
    // ‘하지 마’는 앞 낱말까지 함께 굵게: ‘사용하지 마세요’
    let from = start;
    if (match[0].startsWith('하지')) {
      while (from > last && /[가-힣]/.test(text[from - 1])) from -= 1;
    }
    if (from > last) out.push({ text: text.slice(last, from), strong: false });
    out.push({ text: text.slice(from, start + match[0].length), strong: true });
    last = start + match[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last), strong: false });
  return out;
}

/**
 * AI가 고른 키워드를 원문에서 찾아 굵게 칠한다. 글자는 그대로 이어 붙는다.
 * 긴 키워드를 먼저 찾고 겹치는 곳은 한 번만 칠한다. 띄어쓰기는 한 칸으로 맞춰 비교한다.
 */
export function emphasizeKeywords(text: string, keywords: readonly string[]): Segment[] {
  const ranges: [number, number][] = [];
  const words = [...new Set(keywords.map((k) => k.replace(/\s+/g, ' ').trim()).filter(Boolean))]
    .sort((a, b) => b.length - a.length);
  for (const word of words) {
    let from = text.indexOf(word);
    while (from >= 0) {
      const to = from + word.length;
      if (!ranges.some(([s, e]) => from < e && to > s)) ranges.push([from, to]);
      from = text.indexOf(word, to);
    }
  }
  ranges.sort((a, b) => a[0] - b[0]);
  const out: Segment[] = [];
  let last = 0;
  for (const [start, end] of ranges) {
    if (start > last) out.push({ text: text.slice(last, start), strong: false });
    out.push({ text: text.slice(start, end), strong: true });
    last = end;
  }
  if (last < text.length || out.length === 0) out.push({ text: text.slice(last), strong: false });
  return out;
}
