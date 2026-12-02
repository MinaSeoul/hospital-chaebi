import type { Evidence, Instruction } from '../../types/visitPlan';

const TITLE = /^[\s■◆◇●※\d.)-]*(?:병원\s*)?(셔틀버스|마을버스|주차장?|와이파이|wi-?fi)\s*(?:이용\s*)?(?:안내|정보|요금|위치|비밀번호)/i;
const IMPORTANT = /검사|진료|예약|수술|시술|금식|식사|섭취|복용|복약|약물|중단|인슐린|당뇨|혈압|도착|접수|수납|금지|필수|반드시|경우|환자|대상|\d\s*(?:일\s*전|시간\s*전|분\s*전)|\d{1,2}:\d{2}/;

export function referenceTitle(item: Instruction, evidence: readonly Evidence[]): string | null {
  if (item.category !== 'other' || item.condition?.trim() || item.timing || !item.evidence_ids.length) return null;
  const sources = item.evidence_ids.map(id => evidence.find(e => e.id === id));
  if (sources.some(e => !e || e.source !== 'printed')) return null;
  const text = [item.text, ...sources.map(e => e!.text)].join('\n').replace(/https?:\/\/\S+/gi, '');
  if (IMPORTANT.test(text)) return null;
  const title = TITLE.exec(item.text)?.[1];
  if (!title || !sources.some(e => TITLE.exec(e!.text)?.[1]?.toLowerCase() === title.toLowerCase())) return null;
  if (/버스/.test(title)) return `${title} 이용 안내`;
  return /주차/.test(title) ? '주차 안내' : '와이파이 안내';
}

export function needsInstructionAction(item: { referenceTitle?: string | null; review: { needsReview: boolean } }): boolean {
  return item.review.needsReview && !item.referenceTitle;
}

export function isInformationalInstruction(item: Instruction): boolean {
  if (item.category !== 'fasting' || item.needs_review || item.status !== 'extracted'
    || item.review_reason || item.condition?.trim() || item.timing) return false;
  // 한 문장 전체가 금식 불필요를 명시한 경우만 완료 체크에서 제외한다.
  const text = item.text.trim().replace(/\s+/g, ' ').replace(/^(?:[■●•]|\d+[.)])\s*/u, '');
  return /^(?:별도(?:의)?\s*)?금식(?:은|이)?\s*(?:불필요(?:합니다|함)?|필요\s*(?:없습니다|없음|하지\s*않습니다|하지\s*않음))[.!。]?$/u.test(text);
}

export function fastingNotRequired(item: Instruction): boolean {
  if (item.category !== 'fasting' || item.needs_review || item.status !== 'extracted' || item.review_reason) return false;
  const text = item.text.replace(/\s+/g, ' ');
  if (isInformationalInstruction(item)) return true;
  const first = /^(.*?)금식(?:은|이)?\s*(?:불필요합니다|필요\s*(?:없습니다|하지\s*않습니다))[.!。]\s*(.*)$/u.exec(text);
  if (!first || /금식|공복|먹지|섭취|금지|\d+\s*시간/.test(first[1])) return false;
  // 면제 조건과 다른 검사 안내를 확인하라는 문장은 남기되 금식 의무로 강조하지 않는다.
  return !first[2] || (/안내.*확인해\s*주세요[.!。]?$/u.test(first[2]) && !/금식|공복|섭취|먹지|금지|\d/.test(first[2]));
}

export function isChecklistTask(item: { referenceTitle?: string | null; informational?: boolean }): boolean {
  return !item.referenceTitle && !item.informational;
}
