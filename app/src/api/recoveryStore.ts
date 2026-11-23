import * as FileSystem from 'expo-file-system/legacy';
import { Platform } from 'react-native';
import { RECOVERY_MAX_AGE_MS, type RecoveryRecord } from './requestRecovery';
import { isOwnedWorkFile } from '../features/redaction/workFiles';

const STORE_URI = FileSystem.documentDirectory ? `${FileSystem.documentDirectory}request-recovery.json` : null;
const WEB_KEY = 'hospital-chaebi-request-recovery';
let memoryRecords: RecoveryRecord[] = [];
const WORK_DIRECTORY = FileSystem.cacheDirectory ? `${FileSystem.cacheDirectory}redaction-work/` : null;

async function deleteRecordFiles(records: RecoveryRecord[]) {
  if (!WORK_DIRECTORY || Platform.OS === 'web') return;
  const uris = [...new Set(records.flatMap(record => record.fileUris ?? []))];
  await Promise.allSettled(uris.map(uri => isOwnedWorkFile(uri, WORK_DIRECTORY)
    ? FileSystem.deleteAsync(uri, { idempotent: true })
    : Promise.resolve()));
}

async function readRecords(): Promise<RecoveryRecord[]> {
  try {
    if (Platform.OS === 'web') {
      const raw = typeof localStorage === 'undefined' ? null : localStorage.getItem(WEB_KEY);
      return raw ? JSON.parse(raw) as RecoveryRecord[] : memoryRecords;
    }
    if (!STORE_URI) return memoryRecords;
    const info = await FileSystem.getInfoAsync(STORE_URI);
    return info.exists ? JSON.parse(await FileSystem.readAsStringAsync(STORE_URI)) as RecoveryRecord[] : [];
  } catch {
    return memoryRecords;
  }
}

async function writeRecords(records: RecoveryRecord[]) {
  memoryRecords = records;
  if (Platform.OS === 'web') {
    if (typeof localStorage !== 'undefined') localStorage.setItem(WEB_KEY, JSON.stringify(records));
    return;
  }
  if (STORE_URI) await FileSystem.writeAsStringAsync(STORE_URI, JSON.stringify(records));
}

export async function listRecoveryRecords(now = Date.now()) {
  const records = await readRecords();
  const active = records.filter(record => record.expiresAt > now && record.startedAt + RECOVERY_MAX_AGE_MS > now);
  if (active.length !== records.length) {
    await deleteRecordFiles(records.filter(record => !active.includes(record)));
    await writeRecords(active);
  }
  return active;
}

export async function saveRecoveryRecord(record: RecoveryRecord) {
  const records = await listRecoveryRecords();
  await writeRecords([...records.filter(item => item.id !== record.id), record]);
  return record;
}

export async function removeRecoveryRecord(id: string) {
  const records = await readRecords();
  const removed = records.find(record => record.id === id) ?? null;
  await writeRecords(records.filter(record => record.id !== id));
  if (removed) await deleteRecordFiles([removed]);
  return removed;
}

export async function protectedRecoveryFiles() {
  return (await listRecoveryRecords()).flatMap(record => record.fileUris ?? []);
}
