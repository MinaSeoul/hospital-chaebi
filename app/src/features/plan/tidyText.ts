const MARKS = '■□●○◆◇▶▷►★☆※•·';

// 안내문의 꾸밈용 기호(별·하트·마름모·네모·동그라미·체크·손가락·이모지 등)는 문장 어디에 있든 지운다.
// 숫자·글자·괄호·단위(℃ 등)·물결(~)·가운뎃점(·)은 남기고, ❶ 같은 동그라미 숫자와 ♀ ♂ 도 남긴다.
const DECORATION_CLASS = '\\u203B\\u2022\\u2023\\u25E6\\u2043\\u25A0-\\u25FF\\u2600-\\u263F\\u2641\\u2643-\\u2775\\u2794-\\u27BF\\u2B00-\\u2BFF\\u{1F300}-\\u{1FAFF}\\uFE0F\\u200D';
const DECORATIONS = new RegExp(`[${DECORATION_CLASS}]+`, 'gu');
const LEADING_MARKS = new RegExp(`^(?:[\\s${MARKS}${DECORATION_CLASS}]|[-*](?=\\s))+`, 'u');
const MARK_AFTER_BREAK = new RegExp(`\\s*\\n\\s*(?:[${MARKS}${DECORATION_CLASS}]|[-*](?=\\s))+\\s*`, 'gu');
// 별표(*)는 목록·강조 표시로 붙은 것(앞이나 뒤에 홀로 붙은 것)만 지운다. ‘010-8921-****’ 같은 가림 표시는 남긴다.
const LEADING_STARS = /(^|\s)[*＊]+(?=[\s가-힣A-Za-z(\[])/g;
const TRAILING_STARS = /(?<=[가-힣A-Za-z)\].])[*＊]+(?=\s|$)/g;

/** 줄바꿈은 그대로 두고 꾸밈 기호와 별표만 지운다. (공유 문구처럼 줄바꿈을 따로 다루는 곳에서 쓴다) */
export function stripDecorations(text: string): string {
  return text.replace(DECORATIONS, ' ').replace(LEADING_STARS, '$1').replace(TRAILING_STARS, '');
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
