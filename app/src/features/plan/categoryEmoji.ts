/**
 * 준비 안내 제목 앞에 붙일 휴대폰 기본 이모지를 안내 내용에 맞춰 고른다.
 * 예: 준비물이 신분증이면 🪪, 보호자 동반이면 🧑‍🤝‍🧑. 맞는 말이 없으면 종류별 기본 이모지를 쓴다.
 * 휴대폰 기본 이모지에는 ‘금주’, ‘화장 금지’ 같은 금지 그림이 없으므로, 금지 안내는 이모지 위에
 * 빨간 X를 겹쳐 그린다(`prohibited`). 금식(🍚 + X)이 그 예다.
 * 이모지는 꾸밈이라 안내문 본문·읽어주기·공유 문구에는 넣지 않는다.
 */
export interface InstructionEmoji {
  emoji: string;
  /** 이모지 위에 빨간 X를 겹쳐 ‘하면 안 됨’을 보여 줄지 */
  prohibited: boolean;
}

// 금지·제거를 뜻하는 표현. 이 말이 대상 낱말 바로 뒤(같은 구절)에 올 때만 X를 붙인다.
const PROHIBIT = /마세요|마십시오|마시고|말아|금지|삼가|피해|피하|안\s?됩니다|안\s?돼요|불가|지우고|지워|제거|빼고|빼\s?주|않도록/;
// 같은 구절에 허용 표현이 있으면 X를 붙이지 않는다(‘운전은 가능하나…’).
const ALLOW = /가능|괜찮|허용|드셔도|하셔도|해도/;
const NEAR = 14;

// [대상 낱말, 이모지, 금지 표현이 뒤따르면 X를 붙일지]. 위에서부터 먼저 맞는 것을 쓴다.
const BY_CONTENT: [RegExp, string, boolean][] = [
  [/신분증|주민등록증|운전면허증/, '🪪', false],
  [/건강보험증|보험증|보험\s?카드|카드/, '💳', false],
  [/영상\s?CD|CD|씨디|필름|USB/i, '💿', false],
  [/의뢰서|소견서|진단서|동의서|서류|검사\s?결과지|결과지|기록지|처방전/, '📄', false],
  [/인슐린|주사/, '💉', false],
  [/복용\s?중인\s?약|드시는\s?약|약\s?봉투|약물|처방\s?약|투약|복용|(?<![예절])약(?=[은을이과,.\s]|$)/, '💊', false],
  [/안경|렌즈|보청기/, '👓', false],
  [/틀니|의치/, '🦷', false],
  [/보호자|동반/, '🧑‍🤝‍🧑', false],
  [/흡연|담배|금연/, '🚭', false],
  [/음주|금주|(?<![수기])술/, '🍺', true],
  [/매니큐어|네일|화장(?!실)|메이크업|화장품/, '💄', true],
  [/운전|차량|자가용/, '🚗', true],
  [/반지|귀걸이|목걸이|장신구|귀금속|시계|금속/, '💍', true],
  [/샤워|목욕|사우나|탕욕/, '🛁', true],
  [/임신|수유/, '🤰', false],
  [/알레르기|알러지/, '🤧', false],
  [/출혈|피가|혈액/, '🩸', false],
  [/환자복|옷|복장|슬리퍼|신발/, '👕', false],
  [/수건|칫솔|치약|세면도구|개인\s?위생/, '🧴', false],
  [/휴대폰|핸드폰|충전기/, '📱', false],
  [/현금|진료비|수납|비용|원무/, '💰', false],
  [/마스크/, '😷', false],
  [/생수|물병/, '💧', false],
];

const BY_CATEGORY: Record<string, string> = {
  medication: '💊',
  bring: '🎒',
  caution: '⚠️',
  arrival: '🏥',
  care: '🏠',
};

/** ‘금주’처럼 낱말 자체가 금지이거나, 대상 낱말 바로 뒤 같은 구절에 금지 표현이 있으면 금지로 본다. */
function prohibitedNear(text: string, match: RegExpMatchArray): boolean {
  if (/^금/.test(match[0])) return true;
  const after = text.slice((match.index ?? 0) + match[0].length).split(/[.,·\n]/)[0].slice(0, NEAR);
  return PROHIBIT.test(after) && !ALLOW.test(after);
}

export function instructionEmoji(category: string | null | undefined, text: string): InstructionEmoji {
  const plain = (emoji: string): InstructionEmoji => ({ emoji, prohibited: false });
  if (category === 'fasting') return { emoji: '🍚', prohibited: true };
  // 약에는 X를 붙이지 않는다. ‘임의로 중단하지 마세요’를 ‘약을 먹지 마세요’로 잘못 읽을 수 있다.
  if (category === 'medication') return plain(/인슐린|주사/.test(text) ? '💉' : '💊');
  if (category === 'arrival') return plain(/\d{1,2}:\d{2}|\d{1,2}\s?시|까지/.test(text) ? '⏰' : '🏥');
  for (const [pattern, emoji, canProhibit] of BY_CONTENT) {
    // ‘반지, 목걸이 등 장신구는 빼고’처럼 나열한 경우 마지막 낱말 뒤에 금지 표현이 온다.
    const matches = [...text.matchAll(new RegExp(pattern.source, `${pattern.flags}g`))];
    if (matches.length) {
      return { emoji, prohibited: canProhibit && matches.some((match) => prohibitedNear(text, match)) };
    }
  }
  return plain((category && BY_CATEGORY[category]) || '📌');
}
