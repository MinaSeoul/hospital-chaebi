const MARKS = '■□●○◆◇▶▷►★☆※•·';
const LEADING_MARKS = new RegExp(`^(?:[\\s${MARKS}]|[-*](?=\\s))+`);
const MARK_AFTER_BREAK = new RegExp(`\\s*\\n\\s*(?:[${MARKS}]|[-*](?=\\s))+\\s*`, 'g');

export function tidyText(text: string): string {
  return text
    .replace(LEADING_MARKS, '')
    .replace(MARK_AFTER_BREAK, ' ')
    .replace(/([가-힣])\s*\n\s*([가-힣])/g, '$1$2')
    .replace(/\s*\n\s*/g, ' ')
    .replace(/[ \t]{2,}/g, ' ')
    .trim();
}
