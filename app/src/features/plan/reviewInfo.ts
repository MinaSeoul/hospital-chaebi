export interface ReviewInfo {
  needsReview: boolean;
  kind: 'content' | 'link' | null;
  label: string | null;
  message: string | null;
}

const MESSAGES: Record<string, string> = {
  unclear_event_link: '어느 진료·검사의 준비인지 정해지지 않았어요. 해당 일정을 골라 주세요.',
  incomplete: '날짜 등 필요한 내용을 확인하지 못했어요. 안내문에 있으면 입력하고, 없으면 병원에 확인해 주세요.',
  ambiguous: '두 가지 이상으로 해석될 수 있어요. 안내문을 보고 맞는 내용을 확인해 주세요.',
  illegible: '글씨가 흐리거나 읽기 어려워요. 안내문 사진을 확인해 주세요.',
  masked: '필요한 내용이 가려져 있어요. 가지고 계신 안내문에서 확인해 주세요.',
  cropped: '필요한 내용이 사진에서 잘렸어요. 가지고 계신 안내문에서 확인해 주세요.',
  conflict: '서로 다르게 읽히거나 고쳐 쓴 내용이 있어요. 사진에서 확인하고, 어느 값이 맞는지 알 수 없으면 병원에 문의해 주세요.',
  invalid_format: '날짜나 시간이 올바른 형식이 아니에요. 안내문을 보고 고쳐 주세요.',
  low_confidence: '글자는 읽었지만 인식이 충분히 확실하지 않아요. 안내문 사진과 같은지 확인해 주세요.',
};

/**
 * 서버가 ‘안내문과 같은지 충분히 확인하지 못했다’(insufficient_evidence)고만 표시한 값은 묻지 않는다.
 * 읽은 값이 맞는 경우가 많아 확인 필요로 띄우면 사용자가 불필요하게 되묻는 것처럼 느끼고, 틀렸다면 직접 고칠 수 있다.
 * 다른 사유(흐림·가려짐·해석 둘 이상 등)는 그대로 확인을 요청한다.
 */
const NOT_ASKED = new Set(['insufficient_evidence']);

export function toReview(item: { needs_review: boolean; review_reason: string | null }): ReviewInfo {
  if (!item.needs_review || NOT_ASKED.has(item.review_reason ?? '')) return { needsReview: false, kind: null, label: null, message: null };
  const link = item.review_reason === 'unclear_event_link';
  return {
    needsReview: true,
    kind: link ? 'link' : 'content',
    label: link ? '일정 선택' : '내용 확인',
    message: MESSAGES[item.review_reason ?? ''] ?? '읽은 내용이 맞는지 안내문 사진과 비교해 주세요.',
  };
}
