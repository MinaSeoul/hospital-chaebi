/**
 * ‘꼭 지켜 주세요’ 문장에서 굵게 보여 줄 부분을 고른다. 문장은 안내문 원문 그대로 두고 굵기만 바꾼다.
 * - 언제: ‘검사 당일’, ‘전날’, ‘4시간 전부터’, ‘약 48시간 동안’, ‘밤 9시부터’, ‘08:30까지’
 * - 무엇을: ‘금식’, ‘중단’, ‘복용하지 마십시오’ 같은 금지·중단 표현
 * - 짚어 둘 말: ‘반드시’, ‘지참’
 * 화면마다 종류별로 다르게 보여 줄 수 있게 `kind`를 함께 돌려준다(상세 안내 카드는 금지·중단만 로즈색).
 */
export type EmphasisKind = 'when' | 'what' | 'note';

export interface Segment {
  text: string;
  strong: boolean;
  /** 굵게 할 부분의 종류. 언제(when), 금지·중단(what), 그 밖에 짚어 둘 말(note: ‘반드시’, ‘지참’) */
  kind?: EmphasisKind;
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
  String.raw`금식|금주|금연|금지|중단|중지`,
];
const NOTE = [String.raw`반드시|지참`];
const PATTERN = new RegExp(
  `(?<when>${WHEN.join('|')})|(?<what>${WHAT.join('|')})|(?<note>${NOTE.join('|')})`,
  'g',
);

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
    const kind: EmphasisKind = match.groups?.when ? 'when' : match.groups?.what ? 'what' : 'note';
    out.push({ text: text.slice(from, start + match[0].length), strong: true, kind });
    last = start + match[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last), strong: false });
  return out;
}
