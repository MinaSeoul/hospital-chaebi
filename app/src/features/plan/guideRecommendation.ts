import type { PlanView } from './viewModel';

interface ScheduleCandidate {
  key: string;
  planId: string | null;
  hospital: string | null;
  examName?: string | null;
  dateKey: string | null;
  dateNeedsReview?: boolean;
}

const compact = (value: string) => value.replace(/\s+/g, '').toLowerCase();

function headingExam(text: string): string | null {
  const heading = text.split(/\r?\n/)[0].trim().replace(/^[•●※#\d.)\]\s-]+/, '');
  const match = heading.match(/^(.{2,50}?)\s*(?:검사\s*)?(?:전\s*)?(?:준비\s*)?안내(?:문|사항)?$/);
  return match ? compact(match[1]) : null;
}

/** One saved appointment may be suggested; linking still requires confirmation. */
export function recommendGuideSchedule(
  view: PlanView, schedules: readonly ScheduleCandidate[], today: string,
): string | null {
  if (!view.hospital || !view.linkableInstructions.length) return null;
  if (['병원', '의원', '의료원', '미상', 'unknown'].includes(compact(view.hospital))) return null;
  const targets = view.linkableInstructions.map(item => {
    if (item.review.kind !== 'link') return null;
    // A dated guide or an exam-specific condition needs more than a name match.
    if (/\d{1,2}\s*월\s*\d{1,2}\s*일|\d{1,4}\s*[-./]\s*\d{1,2}/.test(item.text)
      || /오전|오후|검사|내시경|시술|촬영|수술/.test(item.condition ?? '')) return null;
    const exam = headingExam(item.text);
    return exam && item.evidence.some(e => headingExam(e.text) === exam) ? exam : null;
  });
  if (targets.some(name => !name) || new Set(targets).size !== 1) return null;
  const matches = schedules.filter(item => item.planId !== view.planId && item.hospital
    && compact(item.hospital) === compact(view.hospital!)
    && item.examName && compact(item.examName) === targets[0]
    && item.dateKey && item.dateKey >= today && item.dateNeedsReview === false);
  return matches.length === 1 ? matches[0].key : null;
}
