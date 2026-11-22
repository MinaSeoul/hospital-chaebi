export const WORK_FILE_PATTERN = /^(source|redacted)-[0-9]+-[0-9]+\.jpg$/;
const MAX_AGE_MS = 24 * 60 * 60 * 1000;
let sequence = 0;

export function newWorkFileName(kind: 'source' | 'redacted') {
  return `${kind}-${Date.now()}-${++sequence}.jpg`;
}

export function isOwnedWorkFile(uri: string, root: string) {
  try {
    const file = new URL(uri);
    const directory = new URL(root);
    if (file.protocol !== 'file:' || file.host !== directory.host || file.search || file.hash) return false;
    const path = decodeURIComponent(file.pathname);
    const parent = decodeURIComponent(directory.pathname);
    const name = path.slice(parent.length);
    return path.startsWith(parent) && WORK_FILE_PATTERN.test(name);
  } catch { return false; }
}

export function isExpiredWorkFile(name: string, modifiedMs: number, now = Date.now()) {
  return WORK_FILE_PATTERN.test(name) && Number.isFinite(modifiedMs) && modifiedMs < now - MAX_AGE_MS;
}

export async function cleanupFiles(uris: (string | null | undefined)[], remove: (uri: string) => Promise<void>) {
  const results = await Promise.allSettled([...new Set(uris.filter((uri): uri is string => !!uri))].map(async uri => remove(uri)));
  return results.filter(result => result.status === 'rejected').length;
}
