/**
 * 공통 JSON 스키마 타입.
 *
 * 기준: Notion 「역할 분담 이후 개발에 대하여」에 첨부된
 * EX_NORMAL_001_v1_final_evidence_review.json (schema_version "1.0").
 * 예시 파일에서 관찰된 구조를 그대로 옮겼다. 규격 상세는 팀 확정 전이다.
 * 스키마가 바뀌면 이 파일만 수정한다.
 */

/** 문자열 리터럴 자동완성은 유지하면서, 아직 보지 못한 값도 허용한다. */
type Loose<T extends string> = T | (string & {});

export type ItemStatus = Loose<'extracted' | 'ambiguous'>;

export type ReviewReason = Loose<
  | 'insufficient_evidence'
  | 'unclear_event_link'
  | 'incomplete'
  | 'ambiguous'
  | 'illegible'
  | 'masked'
  | 'cropped'
  | 'conflict'
  | 'invalid_format'
  | 'low_confidence'
>;

/** 값이 두 가지 이상으로 읽힐 때 남기는 후보 (v1.1 선택 필드). 값이 갈리면 값은 null이고 후보만 온다. */
export type CandidateMark = Loose<'printed' | 'handwritten' | 'checkbox' | 'crossed_out' | 'unknown'>;

export interface Candidate {
  value: string | null;
  raw_text: string | null;
  mark: CandidateMark;
  evidence_ids: string[];
}

/** 추출된 모든 값(필드·시각·안내·문의처)이 공통으로 가지는 메타데이터 */
export interface ExtractionMeta {
  confidence: number | null;
  status: ItemStatus;
  evidence_ids: string[];
  needs_review: boolean;
  review_reason: ReviewReason | null;
}

export interface Field extends ExtractionMeta {
  value: string | null;
  candidates?: Candidate[] | null;
}

export type EventKind = Loose<'exam' | 'surgery' | 'next_visit' | 'admission'>;

export interface EventFields {
  date?: Field;
  department?: Field;
  exam_name?: Field;
  location?: Field;
}

export type TimeKind = Loose<'appointment'>;

/** start·end는 "HH:MM" 문자열. 없으면 null */
export interface EventTime extends ExtractionMeta {
  kind: TimeKind;
  start: string | null;
  end: string | null;
  candidates?: Candidate[] | null;
}

export interface VisitEvent {
  event_id: string;
  kind: EventKind;
  fields: EventFields;
  times: EventTime[];
}

export type InstructionCategory = Loose<
  'arrival' | 'fasting' | 'medication' | 'bring' | 'caution' | 'care'
>;

/** 다른 일정의 시각을 기준으로 한 상대 시점 (예: 검사 시작 240분 전) */
export interface InstructionTiming {
  event_id: string;
  time_kind: TimeKind;
  reference: Loose<'start'>;
  offset_minutes: number;
}

export interface Instruction extends ExtractionMeta {
  instruction_id: string;
  category: InstructionCategory;
  /** 원문 */
  text: string;
  /** 적용 대상 event_id 목록. 대상이 불명확하면 null */
  applies_to: string[] | null;
  condition: string | null;
  timing: InstructionTiming | null;
  /** 내용과 일정 연결의 독립적인 확인 사유. 이전 응답에는 없을 수 있다. */
  review_details?: { content: ReviewReason | null; linking: ReviewReason | null } | null;
}

export interface Contact extends ExtractionMeta {
  label: string;
  value: string;
}

export type EvidenceSource = Loose<'printed' | 'handwritten'>;

export interface Evidence {
  id: string;
  page: number;
  /** 원문 그대로 */
  text: string;
  /** [왼쪽, 위, 오른쪽, 아래], 가림 이미지 기준 0~1. 위치를 모르면 null */
  bbox: [number, number, number, number] | null;
  source: EvidenceSource;
}

export interface DocumentPage {
  number: number;
  masked_image_id: string;
}

export interface DocumentInfo {
  doc_type: Loose<'exam_appointment' | 'admission_notice'>;
  source_type: Loose<'paper_photo'>;
  hospital: string | null;
  /** AI가 안내문 전체 맥락으로 정한 짧은 제목(예: ‘갑상선 수술 후 주의사항’). 예전 결과에는 없다. */
  title?: string | null;
  pages: DocumentPage[];
  completeness: Loose<'partial_crop'>;
  group_id: string | null;
}

/** 문서 한 장의 분석 결과 */
export interface VisitPlan {
  schema_version: string;
  document_id: string;
  document: DocumentInfo;
  events: VisitEvent[];
  instructions: Instruction[];
  contacts: Contact[];
  evidence: Evidence[];
  /** 서버에서 계산한 보관 기한. 구형 서버·기존 저장 결과는 생략한다. */
  retention?: {
    policy: 'event_date_30d_v1' | (string & {});
    basis: 'event_date' | 'registration' | (string & {});
    anchor_date: string | null;
    expires_at: string;
  } | null;
}

/** 서버 오류 응답 (서버 아키텍처 기본안 v0.1) */
export interface ApiError {
  error_code: string;
  message: string;
  detail?: unknown;
}
