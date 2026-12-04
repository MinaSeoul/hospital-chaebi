import type { Instruction } from '../../types/visitPlan';
import { toReview, type ReviewInfo } from './reviewInfo';

interface InstructionReviews {
  review: ReviewInfo;
  contentReview?: ReviewInfo;
  linkReview?: ReviewInfo;
}

const clear = () => toReview({ needs_review: false, review_reason: null });
const fromReason = (reason: string | null, hasEvidence = false) => toReview({ needs_review: !!reason, review_reason: reason }, hasEvidence);

export function needsInstructionLink(item: Instruction): boolean {
  return !!item.review_details?.linking || (item.needs_review && item.review_reason === 'unclear_event_link');
}

export function confirmInstructionContent(item: Instruction): Instruction {
  const linking = needsInstructionLink(item) ? 'unclear_event_link' : null;
  return { ...item, confidence: null, status: linking ? 'needs_review' : 'user_confirmed',
    needs_review: !!linking, review_reason: linking, review_details: { content: null, linking } };
}

export function instructionReviews(item: Instruction, hasEvidence = false): Required<InstructionReviews> {
  const legacy = toReview(item);
  const content = item.review_details?.content ?? (legacy.kind === 'content' ? item.review_reason ?? 'ambiguous' : null);
  const linking = needsInstructionLink(item) ? 'unclear_event_link' : null;
  const contentReview = fromReason(content, hasEvidence), linkReview = fromReason(linking);
  const review = contentReview.needsReview && linkReview.needsReview
    ? { ...contentReview, label: '내용 확인 · 일정 선택', message: `${contentReview.message} ${linkReview.message}` }
    : contentReview.needsReview ? contentReview : linkReview;
  return { review, contentReview, linkReview };
}

export function resolveInstructionLink<T extends InstructionReviews>(item: T): T {
  const content = item.contentReview ?? (item.review.kind === 'content' ? item.review : clear());
  return { ...item, review: content, contentReview: content, linkReview: clear() };
}
