/**
 * 서버 기한이 없는 구형 가린 사진의 기본 보관 기간.
 * 원본(가리기 전) 사진은 남기지 않는다. 가린 사진만 앱 전용 폴더에 둔다.
 */
export const GUIDE_PHOTO_DAYS = 30;
const DAY_MS = 24 * 60 * 60 * 1000;

export interface GuidePhotoDocument {
  /** 서버 문서 ID */
  id: string;
  /** 이 문서의 1장, 2장…이 files의 몇 번째 사진인지 */
  pages: number[];
}

export interface GuidePhotoEntry {
  /** 보관을 시작한 시각(ms) */
  savedAt: number;
  /** 서버가 확정한 만료 시각(ms). 구형 기록은 savedAt + 30일. */
  expiresAt?: number;
  /** 보낸 순서대로의 사진 파일 주소 */
  files: string[];
  /** 문서별 장 → 사진 번호. 예전 기록이나 예시 결과에는 없다 */
  documents?: GuidePhotoDocument[];
}

/**
 * 원문 근거의 장(evidence.page)이 보관한 사진 중 몇 번째(0부터)인지 찾는다.
 * 결과의 각 장은 `{문서ID}_p{장}` 이름을 가지므로, 보낼 때 남긴 문서별 장 목록으로 사진을 찾는다.
 * 그 정보가 없으면 결과의 장 순서를 그대로 쓴다. 찾을 수 없으면 null.
 */
export function photoIndexFor(
  entry: GuidePhotoEntry,
  planPages: readonly { number: number; masked_image_id: string }[],
  evidencePage: number,
): number | null {
  const inRange = (i: number) => (Number.isInteger(i) && i >= 0 && i < entry.files.length ? i : null);
  const position = planPages.findIndex((p) => p.number === evidencePage);
  const page = planPages[position];
  const match = page ? /^(.+)_p(\d+)$/i.exec(page.masked_image_id) : null;
  if (match && entry.documents) {
    const doc = entry.documents.find((d) => d.id === match[1]);
    const found = doc ? inRange(doc.pages[Number(match[2]) - 1]) : null;
    if (found !== null) return found;
  }
  return inRange(position >= 0 ? position : evidencePage - 1);
}

export type GuidePhotoIndex = Readonly<Record<string, GuidePhotoEntry>>;

export function expiresAt(entry: GuidePhotoEntry): number {
  return typeof entry.expiresAt === 'number' && Number.isFinite(entry.expiresAt)
    ? entry.expiresAt : entry.savedAt + GUIDE_PHOTO_DAYS * DAY_MS;
}

export function serverPhotoExpiry(retention: { policy: string; expires_at: string } | null | undefined): number | undefined {
  if (retention?.policy !== 'event_date_30d_v1') return undefined;
  const value = Date.parse(retention.expires_at);
  return Number.isFinite(value) ? value : undefined;
}

export function isExpired(entry: GuidePhotoEntry, now: number): boolean {
  return now >= expiresAt(entry);
}

/** 남은 날 수. 오늘 지워지면 0, 지났으면 음수 없이 0 */
export function daysLeft(entry: GuidePhotoEntry, now: number): number {
  return Math.max(0, Math.ceil((expiresAt(entry) - now) / DAY_MS) - 1);
}

/** 만료된 항목과 남길 항목을 나눈다 */
export function splitExpired(index: GuidePhotoIndex, now: number): { keep: Record<string, GuidePhotoEntry>; expired: string[] } {
  const keep: Record<string, GuidePhotoEntry> = {};
  const expired: string[] = [];
  for (const [planId, entry] of Object.entries(index)) {
    if (isExpired(entry, now)) expired.push(planId);
    else keep[planId] = entry;
  }
  return { keep, expired };
}

/** 저장 파일을 읽어 올바른 항목만 남긴다 */
export function parseIndex(raw: string | null): Record<string, GuidePhotoEntry> {
  if (!raw) return {};
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== 'object') return {};
    const out: Record<string, GuidePhotoEntry> = {};
    for (const [id, value] of Object.entries(parsed as Record<string, unknown>)) {
      const v = value as Partial<GuidePhotoEntry> | null;
      if (v && typeof v.savedAt === 'number' && Array.isArray(v.files) && v.files.every((f) => typeof f === 'string')) {
        const documents = Array.isArray(v.documents)
          ? v.documents.filter((d): d is GuidePhotoDocument => !!d && typeof d.id === 'string' && Array.isArray(d.pages))
          : undefined;
        out[id] = {
          savedAt: v.savedAt, files: v.files,
          ...(documents?.length ? { documents } : {}),
          ...(typeof v.expiresAt === 'number' && Number.isFinite(v.expiresAt) ? { expiresAt: v.expiresAt } : {}),
        };
      }
    }
    return out;
  } catch {
    return {};
  }
}

export type Box = [number, number, number, number];

/** 사진 안 위치 상자가 0~1 범위의 올바른 사각형인지 */
export function validBox(b: unknown): b is Box {
  return Array.isArray(b) && b.length === 4 && b.every((n) => typeof n === 'number' && Number.isFinite(n) && n >= 0 && n <= 1)
    && b[2] > b[0] && b[3] > b[1];
}

/** 화면 이동 주소에 넣을 수 있게 상자 목록을 글자로 바꾼다: "0.1,0.2,0.5,0.3;…" */
export function encodeBoxes(boxes: readonly unknown[]): string {
  return boxes.filter(validBox).map((b) => b.map((n) => Number(n.toFixed(4))).join(',')).join(';');
}

export function decodeBoxes(text: string | null | undefined): Box[] {
  if (!text) return [];
  return text.split(';').map((part) => part.split(',').map(Number)).filter(validBox);
}
