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

// 조건 칩은 ‘당뇨약을 드시는 분은’처럼 뒤 행동의 대상·상황을 좁히는 짧은 구절에만 쓴다.
// 아래 모양은 칩이 아니라 본문이므로 떼지 않는다(본문은 그대로 보여 주므로 정보는 줄지 않는다).
// 문장으로 끝난 것: ‘소량의 물은 섭취하셔도 됩니다.’ 같은 예외·허용 안내
const SENTENCE_END = /(?:니다|세요|[어아해애에예돼워져]요|[.!?])$/;
// 문장의 주어인 약 이름(‘그 외 평소 드시던 약은’)과 사정·양보 표현(‘검사실 상황에 따라’, ‘금식이라도’)
const NOT_A_FILTER_END = /(?:(?<!예)약(?:은|는|이|을)?|따라|라도)$/;
// 서로 다른 조건이 한 칸에 합쳐진 것: 줄마다 ‘…고객께서는’, ‘…경우에는’으로 끝남
const FILTER_LINE_END = /(?:경우(?:에는|에|는)?|분(?:은|는|들은|께서는)?|고객께서는|(?:으)?면)$/;
const MAX_CHIP_LENGTH = 40;
const MAX_CHIP_LINES = 2;

function isChipShaped(condition: string, label: string): boolean {
  const lines = stripListMarks(condition).split(/\n/).map(line => line.trim()).filter(Boolean);
  if (lines.length > MAX_CHIP_LINES || label.length > MAX_CHIP_LENGTH || condition.includes(' / ')) return false;
  if (lines.filter(line => FILTER_LINE_END.test(base(line))).length > 1) return false;
  return !SENTENCE_END.test(tidyText(oneLine(condition))) && !NOT_A_FILTER_END.test(label) && !DANGLING_END.test(label);
}

export function instructionPresentation(text: string, condition: string | null | undefined) {
  const label = condition ? base(oneLine(condition)) : '';
  if (!condition || !label || !isChipShaped(condition, label)) return { text: tidyText(text), condition: null };
  const clean = tidyText(oneLine(text));
  const stripped = withoutLeadingCondition(clean, label);
  if (stripped !== clean) return { text: stripped, condition: label };
  // 본문에 흩어진 조건·시각을 칩으로 다시 나열하지 않는다. 원문은 그대로 남긴다.
  // 조건 줄도 본문과 똑같이 목록·꾸밈 기호를 지운 뒤 비교한다(‘☆ 소아환자’와 본문의 ‘소아환자’는 같은 글이다).
  const compact = (s: string) => s.replace(/\s+/g, '');
  if (condition.split(/\n/).every(part => {
    const p = compact(tidyText(oneLine(part)));
    return !p || compact(clean).includes(p);
  })) {
    return { text: clean, condition: null };
  }
  return { text: clean, condition: label };
}

// 문장 맨 앞의 ‘수술 전날 (12월 3일 목요일)’처럼 때와 괄호 속 날짜가 함께 쓰인 앞머리.
const LEADING_WHEN = /^((?:검사|수술|시술|진료|내원|입원)\s?(?:전날|당일|전일|다음\s?날)\s*\([^()]*\d{1,2}\s*월\s*\d{1,2}\s*일[^()]*\))[\s,:·]*/;

/**
 * 문장 앞머리의 때·날짜(‘수술 전날 (12월 3일 목요일)’)를 카드 머리 칩으로 올려 보여 주기 위해 떼어 낸다.
 * 앞머리가 정확히 이 꼴일 때만 떼고, 뗀 조각은 원문 글자 그대로다. 아니면 null.
 * `when + ' ' + rest`는 원문과 같은 글이다(사이 공백·쉼표만 빠진다).
 */
export function leadingWhen(text: string): { when: string; rest: string } | null {
  const match = LEADING_WHEN.exec(text.trimStart());
  if (!match) return null;
  const rest = text.trimStart().slice(match[0].length);
  if (!rest.trim()) return null;
  return { when: match[1], rest };
}
