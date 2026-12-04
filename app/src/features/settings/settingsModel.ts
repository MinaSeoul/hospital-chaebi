import { REMINDER_OFFSETS, type OffsetId } from '../reminders/reminderPlan';

/**
 * 앱 설정. 이 휴대폰에만 저장된다.
 * 순수 계산만 담아 기기 기능 없이도 시험할 수 있다. 저장·불러오기는 settingsStore.ts가 한다.
 */
export type ReadSpeed = 'fast' | 'slow' | 'normal';
export type ReadVoice = 'female' | 'male';

export interface Settings {
  /** 음성 안내를 읽는 속도 */
  speed: ReadSpeed;
  /** 음성 안내 목소리 */
  voice: ReadVoice;
  /** 저장한 모든 일정에 자동으로 설정할 알림 시점. 비어 있으면 알림을 만들지 않는다. */
  reminderOffsets: OffsetId[];
}

/** 어르신이 듣기 편하도록 읽는 속도는 ‘천천히’가 기본이다. */
export const DEFAULT_SETTINGS: Settings = { speed: 'slow', voice: 'female', reminderOffsets: ['1d'] };

const SPEEDS: readonly ReadSpeed[] = ['fast', 'slow', 'normal'];
const VOICES: readonly ReadVoice[] = ['female', 'male'];

/** 저장된 글에서 설정을 읽는다. 없거나 깨진 값은 기본값으로 채운다. */
export function parseSettings(raw: string | null | undefined): Settings {
  let value: Partial<Record<keyof Settings, unknown>> = {};
  try {
    const parsed: unknown = raw ? JSON.parse(raw) : {};
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) value = parsed;
  } catch { /* 깨진 내용은 기본값으로 시작한다. */ }
  const known = new Set<string>(REMINDER_OFFSETS.map(o => o.id));
  const offsets = Array.isArray(value.reminderOffsets)
    ? sortOffsets(value.reminderOffsets.filter((id): id is OffsetId => typeof id === 'string' && known.has(id)))
    : DEFAULT_SETTINGS.reminderOffsets;
  return {
    speed: SPEEDS.find(s => s === value.speed) ?? DEFAULT_SETTINGS.speed,
    voice: VOICES.find(v => v === value.voice) ?? DEFAULT_SETTINGS.voice,
    reminderOffsets: offsets,
  };
}

/** 같은 시점은 한 번만 두고, 일정에서 먼 시점부터(하루 전 → 일정 시각) 늘 같은 순서로 둔다. */
export function sortOffsets(ids: readonly OffsetId[]): OffsetId[] {
  const order = [...REMINDER_OFFSETS].sort((a, b) => b.minutes - a.minutes).map(o => o.id);
  return order.filter(id => ids.includes(id));
}

/** 시점을 켜고 끈다. */
export function toggleOffset(current: readonly OffsetId[], id: OffsetId): OffsetId[] {
  return sortOffsets(current.includes(id) ? current.filter(x => x !== id) : [...current, id]);
}

/** 예: “하루 전, 1시간 전”. 비어 있으면 “정해 두지 않았어요” */
export function describeOffsets(ids: readonly OffsetId[]): string {
  const labels = sortOffsets(ids).map(id => REMINDER_OFFSETS.find(o => o.id === id)!.label);
  return labels.length ? labels.join(', ') : '정해 두지 않았어요';
}
