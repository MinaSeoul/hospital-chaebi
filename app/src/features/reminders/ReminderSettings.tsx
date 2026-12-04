import { useState } from 'react';
import { Linking, Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { Icon } from '../../components/Icon';
import { colors, radius, spacing, typo } from '../../theme';
import type { DraftResult } from '../calendar/phoneEventDraft';
import { applyReminders, useReminderOffsets, type ApplyResult } from './reminderStore';
import { eventStart, REMINDER_OFFSETS, type OffsetId } from './reminderPlan';
import { describeOffsets } from '../settings/settingsModel';
import { useSettings } from '../settings/settingsStore';

type Message = { tone: 'good' | 'info' | 'bad'; text: string; settings?: boolean };

function toMessage(result: ApplyResult, selectedCount: number): Message {
  switch (result.status) {
    case 'ok':
      if (selectedCount === 0) return { tone: 'info', text: '알림을 껐어요.' };
      if (result.scheduled === 0) return { tone: 'bad', text: '이미 지난 시간이라 알림을 만들지 못했어요.' };
      return {
        tone: 'good',
        text: `알림을 설정했어요.${result.skipped > 0 ? ` 이미 지난 시간 ${result.skipped}개는 만들지 않았어요.` : ''}`,
      };
    case 'denied':
      return { tone: 'bad', text: '알림 권한이 꺼져 있어요. 휴대폰 설정에서 이 앱의 알림을 켜 주세요.', settings: true };
    case 'unsupported':
      return { tone: 'bad', text: '휴대폰 앱에서만 알림을 받을 수 있어요.' };
    default:
      return { tone: 'bad', text: '알림을 설정하지 못했어요. 잠시 후 다시 눌러 주세요.' };
  }
}

/**
 * 일정 알림 설정: 알림을 받을 시점(일정 시각, 1시간 전, 3시간 전, 하루 전)을 눌러서 고른다.
 * 여러 개를 고를 수 있고, 고르는 즉시 휴대폰 알림이 예약된다. 다시 누르면 꺼진다.
 *  - 날짜를 알 수 없는 일정은 알림을 만들 수 없다고 알려 준다.
 *  - 날짜·시간이 "확인 필요"인 일정은 알림 시간이 틀릴 수 있다고 알리고, 알림 글에도 그렇게 적는다.
 *  - 시간을 모르는 일정은 그날 오전 9시를 기준으로 한다.
 */
export function ReminderSettings({
  storeKey,
  result,
  route,
}: {
  storeKey: string;
  result: DraftResult;
  /** 알림을 누르면 열 화면 경로 */
  route: string;
}) {
  const selected = useReminderOffsets(storeKey);
  const defaults = useSettings().reminderOffsets;
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  const start = result.ok ? eventStart(result.draft) : null;
  const past = start !== null && start.getTime() < Date.now();

  const change = async (next: OffsetId[]) => {
    if (!result.ok || busy) return;
    setBusy(true);
    setMessage(null);
    const applied = await applyReminders(storeKey, result.draft, result.needsReview, next, route);
    setBusy(false);
    setMessage(toMessage(applied, next.length));
  };
  const toggle = (id: OffsetId) => change(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);

  return (
    <Card style={styles.card}>
      <View style={styles.head}>
        <Icon name="notifications" size={26} color={colors.text} />
        <Text accessibilityRole="header" style={styles.title}>알림 받기</Text>
      </View>

      {!result.ok ? (
        <Text style={styles.reason}>날짜를 알 수 없는 일정은 알림을 만들 수 없어요. 날짜를 먼저 확인해 주세요.</Text>
      ) : past ? (
        <Text style={styles.reason}>이미 지난 일정이라 알림을 설정할 수 없어요.</Text>
      ) : (
        <>
          <Text style={styles.help}>
            받고 싶은 때를 눌러 주세요. 여러 개를 고를 수 있어요.
            {!result.draft.startTime ? '\n시간을 모르는 일정은 그날 오전 9시를 기준으로 알려 드려요.' : ''}
          </Text>

          {selected.length === 0 && defaults.length > 0 ? (
            <Button label={`기본 알림 받기 · ${describeOffsets(defaults)}`} icon="notifications-active" size="large"
              disabled={busy} onPress={() => void change([...defaults])} />
          ) : null}

          <View style={styles.chips} accessibilityRole="none">
            {REMINDER_OFFSETS.map((o) => {
              const on = selected.includes(o.id);
              return (
                <Pressable
                  key={o.id}
                  accessibilityRole="checkbox"
                  accessibilityState={{ checked: on, disabled: busy }}
                  accessibilityLabel={`${o.label} 알림`}
                  disabled={busy}
                  onPress={() => void toggle(o.id)}
                  style={({ pressed }) => [styles.chip, on && styles.chipOn, pressed && styles.pressed]}
                >
                  <Text style={[styles.chipText, on && styles.chipTextOn]}>
                    {on ? '✓  ' : ''}
                    {o.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>

          {result.needsReview ? (
            <Text style={styles.caution}>날짜나 시간이 확인 필요한 일정이라 알림 시간이 틀릴 수 있어요.</Text>
          ) : null}
        </>
      )}

      {message ? (
        <View
          style={[styles.box, message.tone === 'good' && styles.good, message.tone === 'bad' && styles.bad]}
          accessible
          accessibilityRole="alert"
          accessibilityLiveRegion="polite"
        >
          <Text style={[styles.boxText, message.tone === 'good' && styles.goodText, message.tone === 'bad' && styles.badText]}>
            {message.text}
          </Text>
          {message.settings ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="휴대폰 설정 열기"
              onPress={() => void Linking.openSettings()}
              style={({ pressed }) => [styles.settings, pressed && styles.pressed]}
            >
              <Text style={styles.settingsText}>설정 열기</Text>
            </Pressable>
          ) : null}
        </View>
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.sm },
  head: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  title: { flexShrink: 1, fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  help: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  reason: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.caution, fontWeight: '700' },
  caution: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.caution, fontWeight: '700' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  chip: {
    flexBasis: '47%',
    flexGrow: 1,
    minHeight: 56,
    borderRadius: radius.button,
    borderWidth: 1.5,
    borderColor: colors.border,
    backgroundColor: colors.card,
    alignItems: 'center',
    justifyContent: 'center',
  },
  chipOn: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  chipText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.text },
  chipTextOn: { color: colors.primary },
  pressed: { opacity: 0.85 },
  box: { gap: 8, padding: 12, borderRadius: radius.button, backgroundColor: colors.primarySoft },
  good: { backgroundColor: colors.successBg },
  bad: { backgroundColor: colors.dangerBg },
  boxText: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.primary },
  goodText: { color: colors.success },
  badText: { color: colors.danger },
  settings: { alignSelf: 'flex-start', minHeight: 44, paddingHorizontal: 16, borderRadius: radius.button, backgroundColor: colors.card, alignItems: 'center', justifyContent: 'center' },
  settingsText: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.danger },
});
