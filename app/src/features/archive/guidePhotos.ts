import * as FileSystem from 'expo-file-system/legacy';
import { useEffect, useSyncExternalStore } from 'react';
import { Platform } from 'react-native';

import { readStored, writeStored } from '../schedule/storage';
import { parseIndex, serverPhotoExpiry, splitExpired, type GuidePhotoDocument, type GuidePhotoEntry, type GuidePhotoIndex } from './guidePhotoRules';
import type { VisitPlan } from '../../types/visitPlan';

/**
 * 서버로 보낸 가린 사진을 앱 전용 폴더에 서버 만료일까지 둔다(구형 기록 30일).
 * - 가리기 전 원본은 남기지 않는다(촬영 단계를 벗어나면 지금처럼 지운다).
 * - 기한이 지나거나 안내문을 내 일정에서 빼면 사진도 지운다.
 * - 앱을 지우거나 휴대폰을 바꾸면 함께 사라진다(로그인 없이 기기 저장).
 * - 웹에는 앱 전용 폴더가 없어 보관하지 않는다.
 */
const STORE_NAME = 'guide-photos';
const ROOT = Platform.OS !== 'web' && FileSystem.documentDirectory ? `${FileSystem.documentDirectory}guide-photos/` : null;

let index: GuidePhotoIndex = {};
let loaded = false;
let loading: Promise<void> | null = null;
const listeners = new Set<() => void>();

function emit(next: GuidePhotoIndex) {
  index = next;
  listeners.forEach((l) => l());
  void writeStored(JSON.stringify(next), STORE_NAME);
}

function folderOf(planId: string) {
  return `${ROOT}${encodeURIComponent(planId)}/`;
}

async function deleteFolder(planId: string) {
  if (!ROOT) return;
  try { await FileSystem.deleteAsync(folderOf(planId), { idempotent: true }); } catch {}
}

/** 저장된 목록을 불러오고, 기간이 지난 사진은 지운다. 여러 번 불러도 한 번만 읽는다. */
export function loadGuidePhotos(): Promise<void> {
  if (loaded) return Promise.resolve();
  loading ??= (async () => {
    const { keep, expired } = splitExpired(parseIndex(await readStored(STORE_NAME)), Date.now());
    await Promise.all(expired.map(deleteFolder));
    loaded = true;
    emit({ ...keep, ...index });
  })();
  return loading;
}

/**
 * 보낸 가린 사진(보낸 순서)을 안내문 결과에 묶어 보관한다. 실패해도 일정 만들기는 계속한다.
 * documents: 서버 문서 ID와 그 문서의 장들이 몇 번째 사진인지. 원문 근거의 장으로 바로 가는 데 쓴다.
 */
export async function keepGuidePhotos(
  planId: string,
  uris: readonly string[],
  documents?: readonly { id: string | null; pages: readonly number[] }[],
  retention?: VisitPlan['retention'] | string,
): Promise<void> {
  if (!ROOT || !uris.length) return;
  try {
    await loadGuidePhotos();
    const folder = folderOf(planId);
    await FileSystem.deleteAsync(folder, { idempotent: true });
    await FileSystem.makeDirectoryAsync(folder, { intermediates: true });
    const files: string[] = [];
    for (const [i, uri] of uris.entries()) {
      const target = `${folder}page-${i + 1}.jpg`;
      await FileSystem.copyAsync({ from: uri, to: target });
      files.push(target);
    }
    const docs: GuidePhotoDocument[] = (documents ?? []).flatMap((d) => (d.id ? [{ id: d.id, pages: [...d.pages] }] : []));
    const entry: GuidePhotoEntry = docs.length ? { savedAt: Date.now(), files, documents: docs } : { savedAt: Date.now(), files };
    // 복구 상태의 expires_at 문자열도 서버가 확정한 같은 기한이다.
    const expiresAt = typeof retention === 'string' ? Date.parse(retention) : serverPhotoExpiry(retention);
    if (expiresAt !== undefined && Number.isFinite(expiresAt)) entry.expiresAt = expiresAt;
    emit({ ...index, [planId]: entry });
  } catch {
    await deleteFolder(planId);
  }
}

/** 안내문을 내 일정에서 빼면 사진도 지운다 */
export function removeGuidePhotos(planId: string) {
  if (!index[planId]) { void deleteFolder(planId); return; }
  const next = { ...index };
  delete next[planId];
  emit(next);
  void deleteFolder(planId);
}

/** 서버가 내려준 기한을 따른다. 기기의 수정 날짜로 독자적으로 연장하지 않는다. */
export async function syncGuidePhotoRetention(plan: VisitPlan): Promise<void> {
  const expiresAt = serverPhotoExpiry(plan.retention);
  if (expiresAt === undefined) return;
  await loadGuidePhotos();
  const entry = index[plan.document_id];
  if (entry && entry.expiresAt !== expiresAt) emit({ ...index, [plan.document_id]: { ...entry, expiresAt } });
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useGuidePhotos(): GuidePhotoIndex {
  useEffect(() => { void loadGuidePhotos(); }, []);
  return useSyncExternalStore(subscribe, () => index, () => index);
}
