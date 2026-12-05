import { tidyText } from './tidyText';
import { useState, type ReactNode } from 'react';
import { Alert, Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Button } from '../../components/Button';
import { colors, fontSize, lineHeight, minTouchSize, shadow, spacing, typo } from '../../theme';
import { showReminderResult } from '../schedule/editFeedback';
import { patchFromCandidate } from './candidatePatch';
import { updateEvent } from './planStore';
import type { VisitEvent } from '../../types/visitPlan';
import { FieldEditor, type EditTarget } from './FieldEditor';
import type { EventEdit } from './planEdits';
import type { CandidateGroup, EvidenceView } from './viewModel';

/** 받침이 있으면 "이", 없으면 "가" (예: 예약 시간이, 장소가) */
function subject(word: string): string {
  const code = word.charCodeAt(word.length - 1) - 0xac00;
  return code >= 0 && code <= 11171 && code % 28 !== 0 ? '이' : '가';
}

/**
 * 원문에서 값이 갈려 정하지 못한 항목의 후보를 보여 주고, 사용자가 직접 고르게 한다.
 * 후보가 하나뿐이면 그 값이 맞는지만 묻는다. 어느 후보도 아니면 ‘직접 고치기’로 그 자리에서 입력한다.
 * 앱은 어느 쪽이 맞는지 대신 정하지 않는다. (예: 줄 긋고 새로 쓴 시각은 보통 새 값이 맞지만 시각을 잘못 안내하면 위험하다)
 * 고른 값은 이 휴대폰에만 저장되고, 이미 설정한 알림은 새 값에 맞춰 바뀐다.
 */
export function CandidatePicker({
  planId,
  eventId,
  groups,
  event,
  onSaved,
  renderSource,
}: {
  planId: string;
  eventId: string;
  groups: CandidateGroup[];
  /** 사용자 수정값을 덧씌운 원래 일정 (직접 고치기의 처음 값) */
  event?: VisitEvent;
  onSaved?: (message: string) => void;
  /** 후보를 읽은 원문 기록·사진 카드 */
  renderSource?: (evidence: EvidenceView[]) => ReactNode;
}) {
  // 후보가 하나뿐이면 미리 골라 둔다(맞는지만 확인).
  const [selected, setSelected] = useState<Record<string, number | undefined>>(() => Object.fromEntries(
    groups.filter(g => g.candidates.length === 1 && g.candidates[0].selectable).map(g => [g.id, 0])));
  const [savingId, setSavingId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);

  const save = (group: CandidateGroup, patch: EventEdit, message: string) => {
    setSavingId(group.id);
    void updateEvent(planId, eventId, patch)
      .then((result) => { setEditingId(null); onSaved?.(message); showReminderResult(result); })
      .catch((e: unknown) => Alert.alert('저장하지 못했어요', e instanceof Error ? e.message : '다시 시도해 주세요.'))
      .finally(() => setSavingId(null));
  };

  return (
    <>
      {groups.map((group) => {
        const index = selected[group.id];
        const chosen = index !== undefined ? group.candidates[index] : undefined;
        const canPick = group.pick !== null && group.candidates.some((c) => c.selectable);
        const single = group.candidates.length === 1;
        const target = editTarget(group, event);
        const evidence = dedupe(group.candidates.flatMap((c) => c.evidence));
        return (
          <View key={group.id} style={styles.card}>
            <Text accessibilityRole="header" style={styles.title}>
              {single ? `이 ${group.label}${subject(group.label)} 맞나요?` : `어느 ${group.label}${subject(group.label)} 맞나요?`}
            </Text>
            <Text style={styles.body}>
              {single
                ? '원문에서 이렇게 읽었어요. 원문과 같으면 ‘원문과 같아요’, 다르면 ‘직접 고치기’를 눌러 주세요.'
                : `${group.label}${subject(group.label)} ${group.candidates.length}가지로 읽혀요. 맞는 값을 고르거나, 모두 아니면 직접 고쳐 주세요.`}
            </Text>
            <View style={styles.list} accessibilityRole="radiogroup">
              {group.candidates.map((c, i) => {
                const on = index === i;
                return (
                  <Pressable
                    key={`${group.id}:${i}`}
                    accessibilityRole="radio"
                    accessibilityState={{ checked: on, disabled: !c.selectable }}
                    accessibilityLabel={`${c.text}, ${c.markLabel}`}
                    disabled={!c.selectable || savingId !== null}
                    onPress={() => setSelected((s) => ({ ...s, [group.id]: i }))}
                    style={[styles.row, on && styles.rowOn, !c.selectable && styles.rowOff]}
                  >
                    <View style={[styles.radio, on && styles.radioOn]}>
                      {on ? <View style={styles.radioDot} /> : null}
                    </View>
                    <View style={styles.rowBody}>
                      <Text style={styles.value}>{tidyText(c.text)}</Text>
                      <Text style={[styles.mark, c.markLabel.endsWith('손글씨') && styles.markHand]}>
                        {c.markLabel}
                        {c.rawText ? ` · 원문 "${c.rawText}"` : ''}
                      </Text>
                    </View>
                  </Pressable>
                );
              })}
            </View>
            {renderSource ? renderSource(evidence) : null}
            {editingId === group.id && target ? (
              <FieldEditor target={target} label={group.label} initial={initialValue(target, event)} busy={savingId !== null}
                onSubmit={(patch) => save(group, patch, `${group.label} 고쳤어요`)} onCancel={() => setEditingId(null)} />
            ) : (
              <View style={styles.actions}>
                {canPick ? (
                  <Button
                    size="large"
                    icon="check"
                    label={savingId === group.id ? '저장하고 있어요' : single ? '원문과 같아요' : '이 값이 맞아요'}
                    disabled={!chosen || !chosen.selectable || savingId !== null}
                    onPress={() => {
                      if (!chosen || savingId !== null) return;
                      const patch = patchFromCandidate(group.pick, chosen);
                      if (patch) save(group, patch, `${group.label} 확인했어요`);
                    }}
                  />
                ) : null}
                {target ? (
                  <Button size="large" icon="edit" variant={canPick ? 'secondary' : 'primary'} label="직접 고치기"
                    disabled={savingId !== null} onPress={() => setEditingId(group.id)} />
                ) : null}
              </View>
            )}
          </View>
        );
      })}
    </>
  );
}

function editTarget(group: CandidateGroup, event?: VisitEvent): EditTarget | null {
  const pick = group.pick;
  if (!pick) return null;
  if (pick.kind === 'time') return { kind: 'time', index: pick.index, end: event?.times[pick.index]?.end ?? null };
  return pick;
}

function initialValue(target: EditTarget, event?: VisitEvent): string | null {
  if (!event) return null;
  if (target.kind === 'date') return event.fields.date?.value ?? null;
  if (target.kind === 'time') return event.times[target.index]?.start ?? null;
  if (target.kind === 'location') return event.fields.location?.value ?? '';
  if (target.kind === 'instruction') return null;
  return event.fields[target.key]?.value ?? '';
}

function dedupe(items: EvidenceView[]): EvidenceView[] {
  const seen = new Set<string>();
  return items.filter((e) => (seen.has(e.id) ? false : (seen.add(e.id), true)));
}

const styles = StyleSheet.create({
  card: { gap: 12 },
  actions: { gap: spacing.xs },
  title: { paddingHorizontal: 4, marginTop: spacing.xs, ...typo.headline, color: colors.text },
  body: { paddingHorizontal: 4, fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.textSub },
  list: { gap: spacing.sm },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    minHeight: minTouchSize + 24,
    padding: spacing.md,
    borderRadius: 20,
    borderWidth: 2,
    borderColor: 'transparent',
    backgroundColor: colors.card,
    ...shadow.card,
  },
  rowOn: { borderColor: colors.brand, backgroundColor: colors.surface },
  rowOff: { opacity: 0.7 },
  radio: {
    width: 26,
    height: 26,
    borderRadius: 13,
    borderWidth: 2,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    alignItems: 'center',
    justifyContent: 'center',
  },
  radioOn: { borderColor: colors.primary },
  radioDot: { width: 12, height: 12, borderRadius: 6, backgroundColor: colors.primary },
  rowBody: { flex: 1, gap: 2 },
  value: { ...typo.title, fontWeight: '700', color: colors.text },
  mark: { fontSize: fontSize.caption, lineHeight: lineHeight.caption, color: colors.textSub },
  markHand: { color: colors.success, fontWeight: '700' },
});
