import { useState } from 'react';
import { Linking, Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Card } from '../../components/Card';
import { Icon } from '../../components/Icon';
import { colors, radius, spacing, typo } from '../../theme';
import type { DraftResult } from '../calendar/phoneEventDraft';
import { turnOffReminder, turnOnReminder, useReminderMuted, type ApplyResult } from './reminderStore';
import { eventStart, planReminders } from './reminderPlan';
import { describeOffsets } from '../settings/settingsModel';
import { useSettings } from '../settings/settingsStore';

type Message = { tone: 'good' | 'info' | 'bad'; text: string; settings?: boolean };

function toMessage(result: ApplyResult | null): Message {
  if (result === null) return { tone: 'info', text: '알림을 설정했어요.' };
  switch (result.status) {
    case 'ok':
      if (result.scheduled === 0) return { tone: 'bad', text: '이미 지난 시간이라 알림을 만들지 못했어요.' };
      return { tone: 'good', text: '알림을 설정했어요.' };
    case 'denied':
      return { tone: 'bad', text: '알림 권한이 꺼져 있어요. 휴대폰 설정에서 이 앱의 알림을 켜 주세요.', settings: true };
    case 'unsupported':
      return { tone: 'bad', text: '휴대폰 앱에서만 알림을 받을 수 있어요.' };
    default:
      return { tone: 'bad', text: '알림을 설정하지 못했어요. 잠시 후 다시 눌러 주세요.' };
  }
}

/**
 * 일정 알림: 알림을 받는 때는 설정 탭에서 한 번 정하고, 저장한 일정에는 그때에 맞춰 자동으로 설정된다(ReminderSync).
 * 이 카드는 이 일정의 알림을 받을지(스위치)만 정한다.
 *  - 날짜를 알 수 없는 일정은 알림을 만들 수 없다고 알려 준다.
 *  - 날짜·시간이 ‘확인 필요’인 일정은 확인을 마치면 알림이 설정된다고 알려 준다. (틀린 시각으로 울리지 않게)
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
  const offsets = useSettings().reminderOffsets;
  const muted = useReminderMuted(storeKey);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);
  // 누르는 즉시 화면이 바뀌도록 먼저 보여 주고, 저장이 끝나면 실제 상태를 따른다.
  const [pendingOn, setPendingOn] = useState<boolean | null>(null);

  const start = result.ok ? eventStart(result.draft) : null;
  const past = start !== null && start.getTime() < new Date().getTime();
  // 지금 설정하면 만들어질 알림 시점. 이미 지난 시점은 빠진다.
  const upcoming = result.ok ? planReminders(result.draft, offsets, new Date()).planned.map(item => item.offsetId) : [];

  const change = async (turnOn: boolean) => {
    if (busy) return;
    setBusy(true);
    setPendingOn(turnOn);
    try {
      if (!turnOn) {
        await turnOffReminder(storeKey);
        setMessage({ tone: 'info', text: '이 일정의 알림을 껐어요.' });
      } else {
        setMessage(toMessage(await turnOnReminder({ key: storeKey, result, route }, offsets)));
      }
    } catch {
      setMessage(toMessage({ status: 'error' }));
    } finally {
      setPendingOn(null);
      setBusy(false);
    }
  };

  const status = (() => {
    if (!result.ok) return { text: '날짜를 알 수 없는 일정은 알림을 만들 수 없어요. 날짜를 먼저 확인해 주세요.', problem: true };
    if (past) return { text: '이미 지난 일정이라 알림이 필요 없어요.', problem: true };
    if (offsets.length === 0) return { text: '설정 탭에서 알림 받을 때를 고르면 알림을 받을 수 있어요.', problem: false };
    if (result.needsReview) return { text: '날짜와 시간을 확인하면 알림이 설정돼요.', problem: false };
    if (upcoming.length === 0) return { text: '이미 지난 시간이라 만들 수 있는 알림이 없어요.', problem: false };
    if (muted) return { text: `이 일정은 알림을 받지 않아요.${!result.draft.startTime ? '\n시간을 모르는 일정은 그날 오전 9시를 기준으로 해요.' : ''}`, problem: false };
    return { text: `${describeOffsets(upcoming)}에 알려 드려요.${!result.draft.startTime ? '\n시간을 모르는 일정은 그날 오전 9시를 기준으로 해요.' : ''}`, problem: false };
  })();
  // 알림을 만들 수 없는 일정(날짜 없음·지난 일정·확인 필요·만들 알림 없음)은 스위치를 꺼 둔 채 눌러지지 않게 하고, 이유는 설명 글로 알려 준다.
  const canSwitch = result.ok && !past && offsets.length > 0 && !result.needsReview && upcoming.length > 0;
  const on = canSwitch && (pendingOn ?? !muted);
  // 방금 누른 결과가 없을 때도(화면에 처음 들어왔을 때) 지금 상태를 같은 상자로 보여 준다.
  const resting: Message | null = !canSwitch ? null
    : muted ? { tone: 'info', text: '이 일정의 알림을 껐어요.' }
    : !result.needsReview && upcoming.length > 0 ? { tone: 'good', text: '알림을 설정했어요.' }
    : null;
  const shown = message ?? resting;

  return (
    <Card style={styles.card}>
      <View style={styles.head}>
        <Icon name="notifications" size={26} color={colors.text} />
        <Text accessibilityRole="header" style={styles.title}>알림 받기</Text>
        {(
          <Pressable
            accessibilityRole="switch"
            accessibilityLabel="이 일정 알림 받기"
            accessibilityState={{ checked: on, disabled: busy || !canSwitch }}
            disabled={busy || !canSwitch}
            onPress={() => void change(!on)}
            hitSlop={8}
            style={({ pressed }) => [styles.toggle, !canSwitch && styles.toggleDisabled, pressed && styles.pressed]}
          >
            <Text style={[styles.toggleText, on && styles.toggleTextOn]}>{on ? '켜짐' : '꺼짐'}</Text>
            <View style={[styles.track, on && styles.trackOn]}>
              <View style={[styles.thumb, on && styles.thumbOn]} />
            </View>
          </Pressable>
        )}
      </View>

      <Text style={[styles.help, status.problem && styles.reason]}>{status.text}</Text>

      {/* 안내 상자가 들어갈 자리를 미리 잡아 두어, 상자 문구가 바뀌어도 카드 높이가 변하지 않게 한다. */}
      <View style={canSwitch && styles.slot}>
      {shown ? (
        <View
          style={[styles.box, shown.tone === 'good' && styles.good, shown.tone === 'bad' && styles.bad]}
          accessible
          accessibilityRole="alert"
          accessibilityLiveRegion="polite"
        >
          <Text style={[styles.boxText, shown.tone === 'good' && styles.goodText, shown.tone === 'bad' && styles.badText]}>
            {shown.text}
          </Text>
          {shown.settings ? (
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
      </View>
      {canSwitch ? <Text style={styles.sub}>알림 시각은 설정 탭에서 바꿀 수 있어요.</Text> : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.sm },
  head: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  title: { flex: 1, fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  help: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.text },
  reason: { color: colors.caution, fontWeight: '700' },
  sub: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  pressed: { opacity: 0.85 },
  toggle: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs, minHeight: 48 },
  toggleDisabled: { opacity: 0.45 },
  toggleText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.textSub },
  toggleTextOn: { color: colors.primary },
  track: { width: 60, height: 34, borderRadius: 17, padding: 3, backgroundColor: colors.textSub, justifyContent: 'center' },
  trackOn: { backgroundColor: colors.primary },
  thumb: { width: 28, height: 28, borderRadius: 14, backgroundColor: colors.card },
  thumbOn: { alignSelf: 'flex-end' },
  slot: { minHeight: typo.body.lineHeight + 24 },
  box: { gap: 8, padding: 12, borderRadius: radius.button, backgroundColor: colors.surface },
  good: { backgroundColor: colors.primarySoft },
  bad: { backgroundColor: colors.dangerBg },
  boxText: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.primary },
  goodText: { color: colors.primary },
  badText: { color: colors.danger },
  settings: { alignSelf: 'flex-start', minHeight: 44, paddingHorizontal: 16, borderRadius: radius.button, backgroundColor: colors.card, alignItems: 'center', justifyContent: 'center' },
  settingsText: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.danger },
});
