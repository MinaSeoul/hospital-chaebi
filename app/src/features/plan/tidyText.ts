/**
 * 줄 맨 앞에 붙은 목록·장식 기호. 문장의 뜻을 바꾸지 않으므로 화면·읽어주기·공유 문구에서는 뺀다.
 * ✓✔√는 인쇄된 체크 목록, ☞⊙는 손가락 기호와 그 OCR 오독, ←→➔↳는 목록 화살표다.
 * 줄 가운데 기호(예: '응급실 → 원무과')는 순서를 뜻할 수 있어 남긴다.
 * 원문 근거(사진·원문 줄)와 저장 데이터에는 적용하지 않는다.
 */
const MARKS = '■□●○◆◇▶▷►★☆※•·✓✔√☞⊙←→➔↳';
const MARK_RUN = `(?:[${MARKS}]|[-*](?=\\s))+`;
const LEADING_MARKS = new RegExp(`^(?:\\s|${MARK_RUN})+`);
const MARK_AFTER_BREAK = new RegExp(`\\s*\\n\\s*${MARK_RUN}\\s*`, 'g');
const MARK_AT_LINE_START = new RegExp(`^[ \\t]*${MARK_RUN}[ \\t]*`, 'gm');

/** 줄바꿈은 그대로 두고 각 줄 맨 앞의 목록·장식 기호만 뺀다. */
export function stripListMarks(text: string): string {
  return text.replace(MARK_AT_LINE_START, '').trim();
}

export function tidyText(text: string): string {
  return text
    .replace(LEADING_MARKS, '')
    .replace(MARK_AFTER_BREAK, ' ')
    .replace(/([가-힣])\s*\n\s*([가-힣])/g, '$1$2')
    .replace(/\s*\n\s*/g, ' ')
    .replace(/[ \t]{2,}/g, ' ')
    .trim();
}
