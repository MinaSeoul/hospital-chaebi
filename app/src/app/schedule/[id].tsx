import { LinkedGuides } from '../../features/plan/LinkedGuides';
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge } from '../../components/Badge';
import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { AddToPhoneCalendar } from '../../features/calendar/AddToPhoneCalendar';
import { draftFromManual } from '../../features/calendar/phoneEventDraft';
import { ShareSchedule } from '../../features/share/ShareSchedule';
import { manualShareDraft } from '../../features/share/scheduleShareMessage';
import { ReminderSettings } from '../../features/reminders/ReminderSettings';
import { Screen } from '../../components/Screen';
import { formatDate, formatTime } from '../../features/plan/viewModel';
import { removeManual, useScheduleStore } from '../../features/schedule/scheduleStore';
import { colors, spacing, typo } from '../../theme';

/**
 * 직접 입력한 일정 보기. 잘못 넣었을 때를 위해 지우기를 제공하고,
 * 실수로 지우지 않도록 한 번 더 물어본다.
 */
export default function ScheduleDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { manual, hydrated } = useScheduleStore();
  const [confirming, setConfirming] = useState(false);
  const item = manual.find((m) => m.id === id);

  if (!item) {
    return (
      <Screen>
        <Card>
          <Text style={styles.body}>{hydrated ? '이 일정을 찾을 수 없어요. 이미 지웠을 수 있어요.' : '불러오고 있어요'}</Text>
        </Card>
        <Button label="돌아가기" variant="outline" size="large" onPress={() => router.back()} />
      </Screen>
    );
  }

  const date = formatDate(item.dateKey);
  const time = formatTime(item.time);

  return (
    <Screen footer={<AddToPhoneCalendar result={draftFromManual(item)} />}>
      <Card style={styles.card}>
        <Badge label="직접 입력" tone="success" />
        <Text accessibilityRole="header" style={styles.title}>
          {item.title}
        </Text>
        <Row label="날짜" value={date ? `${date.yearText} ${date.dateText}` : item.dateKey} />
        <Row label="시간" value={time ?? '정하지 않았어요'} missing={!time} />
        {item.place ? <Row label="장소" value={item.place} /> : null}
        {item.memo ? <Row label="메모" value={item.memo} /> : null}
      </Card>

      <LinkedGuides scheduleKey={`m:${item.id}`} />
      <ShareSchedule
        draft={manualShareDraft(item)}
        onEdit={() => router.push({ pathname: '/add', params: { id: item.id } })}
      />
      <Button label="일정 수정" variant="outline" size="large"
        onPress={() => router.push({ pathname: '/add', params: { id: item.id } })} />

      <ReminderSettings storeKey={`m:${item.id}`} result={draftFromManual(item)} route={`/schedule/${item.id}`} />

      {confirming ? (
        <View style={styles.confirm} accessibilityLiveRegion="polite">
          <Text style={styles.confirmText}>이 일정을 지울까요?</Text>
          <Button
            label="지우기"
            size="large"
            onPress={() => {
              removeManual(item.id);
              router.back();
            }}
          />
          <Button label="그대로 두기" variant="outline" size="large" onPress={() => setConfirming(false)} />
        </View>
      ) : (
        <Button label="일정 지우기" variant="outline" size="large" onPress={() => setConfirming(true)} />
      )}
    </Screen>
  );
}

function Row({ label, value, missing = false }: { label: string; value: string; missing?: boolean }) {
  return (
    <View style={styles.row} accessible accessibilityLabel={`${label}, ${value}`}>
      <Text style={styles.label}>{label}</Text>
      <Text style={[styles.value, missing && styles.missing]}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  body: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.text },
  card: { gap: spacing.sm },
  title: { fontSize: typo.display.fontSize - 4, lineHeight: 34, fontWeight: '700', color: colors.text },
  row: { gap: 2 },
  label: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.textSub },
  value: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  missing: { color: colors.caution },
  confirm: { gap: spacing.sm, padding: spacing.md, borderRadius: 16, backgroundColor: colors.dangerBg },
  confirmText: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.danger },
});
