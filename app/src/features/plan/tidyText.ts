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

export function tidyText(text: string): string {
  return text
    .replace(LEADING_MARKS, '')
    .replace(MARK_AFTER_BREAK, ' ')
    .replace(/([가-힣])\s*\n\s*([가-힣])/g, '$1$2')
    .replace(/\s*\n\s*/g, ' ')
    .replace(DECORATIONS, ' ')
    .replace(LEADING_STARS, '$1')
    .replace(TRAILING_STARS, '')
    .replace(/[ \t]{2,}/g, ' ')
    .trim();
}
