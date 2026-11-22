import type { PlannedReminder } from './reminderPlan';

export async function replaceNotificationIds(
  previousIds: readonly string[], planned: PlannedReminder[],
  cancel: (id: string) => Promise<void>,
  schedule: (reminder: PlannedReminder) => Promise<string>,
  cleared: () => void,
): Promise<string[]> {
  for (const id of previousIds) await cancel(id);
  cleared();
  const ids: string[] = [];
  try {
    for (const reminder of planned) ids.push(await schedule(reminder));
    return ids;
  } catch (error) {
    await Promise.allSettled(ids.map(cancel));
    throw error;
  }
}
