import { useState } from 'react';
import { Alert, Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Button } from '../../components/Button';
import { colors, fontSize, lineHeight, minTouchSize, shadow, spacing } from '../../theme';
import { showReminderResult } from '../schedule/editFeedback';
import { patchFromCandidate } from './candidatePatch';
import { updateEvent } from './planStore';
import type { CandidateGroup } from './viewModel';

/** 받침이 있으면 "이", 없으면 "가" (예: 예약 시간이, 장소가) */
function subject(word: string): string {
  const code = word.charCodeAt(word.length - 1) - 0xac00;
  return code >= 0 && code <= 11171 && code % 28 !== 0 ? '이' : '가';
}

/**
 * 원문에서 값이 두 가지 이상으로 읽혀 정하지 못한 항목의 후보를 보여 주고, 사용자가 직접 고르게 한다.
 * 앱은 어느 쪽이 맞는지 대신 정하지 않는다. (예: 줄 긋고 새로 쓴 시각은 보통 새 값이 맞지만 시각을 잘못 안내하면 위험하다)
 * 고른 값은 이 휴대폰에만 저장되고, 이미 설정한 알림은 새 값에 맞춰 바뀐다.
 */
export function CandidatePicker({
  planId,
  eventId,
  groups,
}: {
  planId: string;
  eventId: string;
  groups: CandidateGroup[];
}) {
  const [selected, setSelected] = useState<Record<string, number | undefined>>({});
  const [savingId, setSavingId] = useState<string | null>(null);

  return (
    <>
      {groups.map((group) => {
        const index = selected[group.id];
        const chosen = index !== undefined ? group.candidates[index] : undefined;
        const canPick = group.pick !== null && group.candidates.some((c) => c.selectable);
        return (
          <View key={group.id} style={styles.card}>
            <Text accessibilityRole="header" style={styles.title}>어느 {group.label}{subject(group.label)} 맞나요?</Text>
            <Text style={styles.body}>
              {canPick
                ? `${group.label}${subject(group.label)} 두 가지로 읽혀요. 맞는 값을 골라 주세요. 고른 값은 이 휴대폰에만 저장돼요.`
                : `${group.label}${subject(group.label)} 두 가지로 읽혀요. 안내문 원문을 확인하거나 병원에 문의해 주세요.`}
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
                      <Text style={styles.value}>{c.text}</Text>
                      <Text style={[styles.mark, c.markLabel === '손글씨' && styles.markHand]}>
                        {c.markLabel}
                        {c.rawText ? ` · 원문 "${c.rawText}"` : ''}
                      </Text>
                    </View>
                  </Pressable>
                );
              })}
            </View>
            {canPick ? (
              <Button
                size="large"
                icon="check-circle"
                label={savingId === group.id ? '저장하고 있어요' : '이 값으로 확인했어요'}
                disabled={!chosen || !chosen.selectable || savingId !== null}
                onPress={() => {
                  if (!chosen || savingId !== null) return;
                  const patch = patchFromCandidate(group.pick, chosen);
                  if (!patch) return;
                  setSavingId(group.id);
                  void updateEvent(planId, eventId, patch)
                    .then((result) => showReminderResult(result))
                    .catch((e: unknown) =>
                      Alert.alert('저장하지 못했어요', e instanceof Error ? e.message : '다시 시도해 주세요.'),
                    )
                    .finally(() => setSavingId(null));
                }}
              />
            ) : null}
          </View>
        );
      })}
    </>
  );
}

const styles = StyleSheet.create({
  card: { gap: 12 },
  title: { paddingHorizontal: 4, marginTop: spacing.xs, fontSize: 24, lineHeight: 34, fontWeight: '700', color: colors.text },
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
  value: { fontSize: 24, lineHeight: 34, fontWeight: '700', color: colors.text },
  mark: { fontSize: fontSize.caption, lineHeight: lineHeight.caption, color: colors.textSub },
  markHand: { color: colors.success, fontWeight: '700' },
});
