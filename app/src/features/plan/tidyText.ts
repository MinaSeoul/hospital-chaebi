/**
 * 안내문의 목록·장식 기호 정리.
 *  - 줄 맨 앞의 기호(■□●○◆◇▶▷►★☆※•·✓✔√☞⊙←→➔↳, 목록용 -·*)는 문장의 뜻을 바꾸지 않으므로 화면·읽어주기·공유 문구에서 뺀다.
 *    ✓✔√는 인쇄된 체크 목록, ☞⊙는 손가락 기호와 그 OCR 오독, ←→➔↳는 목록 화살표다.
 *  - 별·하트·마름모·네모·동그라미·체크·손가락·이모지 같은 꾸밈 기호는 문장 어디에 있든 지운다.
 *  - 줄 가운데의 화살표(예: '응급실 → 원무과')는 순서를 뜻할 수 있어 남긴다.
 *  - 숫자·글자·괄호·단위(℃ 등)·물결(~)·가운뎃점(·)은 남기고, ❶ 같은 동그라미 숫자와 ♀ ♂ 도 남긴다.
 *  - 원문 근거(사진·원문 줄)와 저장 데이터에는 적용하지 않는다.
 */
const MARKS = '■□●○◆◇▶▷►★☆※•·✓✔√☞⊙←→➔↳';
const DECORATION_CLASS = '\\u203B\\u2022\\u2023\\u25E6\\u2043\\u25A0-\\u25FF\\u2600-\\u263F\\u2641\\u2643-\\u2775\\u2794-\\u27BF\\u2B00-\\u2BFF\\u{1F300}-\\u{1FAFF}\\uFE0F\\u200D';
const DECORATIONS = new RegExp(`[${DECORATION_CLASS}]+`, 'gu');
const MARK_RUN = `(?:[${MARKS}${DECORATION_CLASS}]|[-*](?=\\s))+`;
const LEADING_MARKS = new RegExp(`^(?:\\s|${MARK_RUN})+`, 'u');
const MARK_AFTER_BREAK = new RegExp(`\\s*\\n\\s*${MARK_RUN}\\s*`, 'gu');
const MARK_AT_LINE_START = new RegExp(`^[ \\t]*${MARK_RUN}[ \\t]*`, 'gmu');
// 별표(*)는 목록·강조 표시로 붙은 것(앞이나 뒤에 홀로 붙은 것)만 지운다. ‘010-8921-****’ 같은 가림 표시는 남긴다.
const LEADING_STARS = /(^|\s)[*＊]+(?=[\s가-힣A-Za-z(\[])/g;
const TRAILING_STARS = /(?<=[가-힣A-Za-z)\].])[*＊]+(?=\s|$)/g;

/** 줄바꿈은 그대로 두고 꾸밈 기호와 별표만 지운다. (공유 문구처럼 줄바꿈을 따로 다루는 곳에서 쓴다) */
export function stripDecorations(text: string): string {
  return text.replace(DECORATIONS, ' ').replace(LEADING_STARS, '$1').replace(TRAILING_STARS, '');
}

/** 줄바꿈은 그대로 두고 각 줄 맨 앞의 목록·장식 기호를 빼고, 줄 가운데 꾸밈 기호도 지운다. */
export function stripListMarks(text: string): string {
  return stripDecorations(text.replace(MARK_AT_LINE_START, ''))
    .replace(/[ \t]{2,}/g, ' ')
    .replace(/[ \t]+$/gm, '')
    .trim();
}

// 줄 끝 낱말이 조사·어미로 끝나면 낱말이 끝난 것이다(‘금식이라도⏎복용’, ‘심장병 등⏎과거’).
// ‘안내에 따라⏎함께’, ‘회복실을 거쳐⏎병실로’처럼 연결 어미로 끝난 줄도 다음 줄과 띄어 쓴다.
const WORD_END = /(?:[은는이가을를에도와과로고며면서요다등게지만]|하고|라도|따라|거쳐|하여|위해|대해|통해|여서|아서|어서)$/;
const FULL_LINE_MIN = 20;
const FULL_LINE_RATIO = 0.8;

/**
 * 한글과 한글 사이 줄바꿈은 낱말이 줄 끝에서 잘린 것이 분명할 때만 붙이고, 나머지는 한 칸 띄운다.
 * 잘렸다고 보는 경우: 앞 줄이 글 상자 폭을 채웠고(가장 긴 줄의 80% 이상, 20자 이상) 조사·어미로 끝나지 않을 때.
 * 짧은 줄은 제목·목록 항목이라 다음 줄과 다른 낱말이다(‘보호자 출입기준⏎병동’, ‘금식⏎소량의 물은’).
 * 잘못 띄운 ‘경 우’는 읽을 수 있지만 잘못 붙인 ‘출입기준병동’은 뜻이 흐려지므로, 애매하면 띄운다.
 */
function joinKoreanLines(text: string): string {
  const lines = text.split('\n');
  if (lines.length < 2) return text;
  const longest = Math.max(...lines.map(line => line.trim().length));
  const full = Math.max(FULL_LINE_MIN, longest * FULL_LINE_RATIO);
  return lines.reduce((out, line, i) => {
    if (i === 0) return line;
    const prev = lines[i - 1].trim();
    const broken = /[가-힣]$/.test(prev) && /^\s*[가-힣]/.test(line)
      && prev.length >= full && !WORD_END.test(prev);
    return broken ? out.replace(/\s+$/, '') + line.trimStart() : `${out}\n${line}`;
  }, '');
}

export function tidyText(text: string): string {
  return joinKoreanLines(text
    .replace(LEADING_MARKS, '')
    .replace(MARK_AFTER_BREAK, ' '))
    .replace(/\s*\n\s*/g, ' ')
    .replace(DECORATIONS, ' ')
    .replace(LEADING_STARS, '$1')
    .replace(TRAILING_STARS, '')
    .replace(/[ \t]{2,}/g, ' ')
    .trim();
}

// 맨 앞 목록 번호: ‘1. ’, ‘2) ’, ‘(3) ’, ‘① ’. 뒤에 공백이 있어야 하므로 ‘1.5mg’ 같은 숫자는 건드리지 않는다.
const LEADING_NUMBER = /^\s*(?:\d{1,2}[.)]|\(\d{1,2}\)|[①-⑳])\s+/u;

/**
 * 상세 안내 카드는 항목마다 따로 나뉘어 있어, 안내문의 맨 앞 목록 번호(‘1.’, ‘2)’)가 순서가 아니라 잡음이 된다.
 * 화면에 보여 줄 때만 맨 앞 번호를 뗀다. 본문 가운데 숫자와 저장 데이터·원문 근거는 그대로 둔다.
 */
export function stripLeadingNumber(text: string): string {
  const rest = text.replace(LEADING_NUMBER, '');
  return rest.trim() ? rest : text;
}

/**
 * 한 항목 안의 여러 문장을 문장마다 나눈다. 글자는 바꾸지 않고 문장 사이 공백 자리만 나눈다.
 * ‘…다.’, ‘…요.’, ‘…오.’ 뒤에 공백이 올 때만 나누고, 괄호 안이나 ‘3.5’ 같은 숫자 사이 점에서는 나누지 않는다.
 */
export function splitSentences(text: string): string[] {
  const out: string[] = [];
  let depth = 0;
  let start = 0;
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (ch === '(' || ch === '[') depth += 1;
    else if ((ch === ')' || ch === ']') && depth > 0) depth -= 1;
    else if (ch === '.' && depth === 0 && /[다요오]/.test(text[i - 1] ?? '') && /\s/.test(text[i + 1] ?? '')) {
      let next = i + 1;
      while (next < text.length && /\s/.test(text[next])) next += 1;
      if (next >= text.length) break;
      out.push(text.slice(start, i + 1));
      start = next;
      i = next - 1;
    }
  }
  const last = text.slice(start).trim();
  if (last) out.push(last);
  return out.length ? out : [text];
}
