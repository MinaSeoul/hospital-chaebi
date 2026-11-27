import { LinkedGuides } from '../../features/plan/LinkedGuides';
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge } from '../../components/Badge';
import { BottomSheet, IconRow, InfoBox, SuccessBanner } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { AddToPhoneCalendar } from '../../features/calendar/AddToPhoneCalendar';
import { draftFromManual } from '../../features/calendar/phoneEventDraft';
import { ShareSchedule } from '../../features/share/ShareSchedule';
import { manualShareDraft } from '../../features/share/scheduleShareMessage';
import { ReminderSettings } from '../../features/reminders/ReminderSettings';
import { Screen } from '../../components/Screen';
import { ddayText, formatDate, formatTime } from '../../features/plan/viewModel';
import { removeManual, useScheduleStore } from '../../features/schedule/scheduleStore';
import { colors, shadow, spacing } from '../../theme';

/**
 * 직접 입력한 일정 보기 (시안 ui_06_5 기준).
 * 잘못 넣었을 때를 위해 지우기를 제공하고, 실수로 지우지 않도록 아래에서 올라오는 창으로 한 번 더 물어본다.
 */
export default function ScheduleDetailScreen() {
  const { id, linked } = useLocalSearchParams<{ id: string; linked?: string }>();
  const [showLinked, setShowLinked] = useState(linked === '1');
  const { manual, hydrated } = useScheduleStore();
  const [confirming, setConfirming] = useState(false);
  const item = manual.find((m) => m.id === id);

  if (!item) {
    return (
      <Screen footer={<Button label="돌아가기" variant="secondary" size="large" onPress={() => router.back()} />}>
        <InfoBox tone="neutral" icon="event-busy" title={hydrated ? '이 일정을 찾을 수 없어요' : '불러오고 있어요'}
          message={hydrated ? '이미 지웠을 수 있어요.' : undefined} />
      </Screen>
    );
  }

  const date = formatDate(item.dateKey);
  const time = formatTime(item.time);
  const dday = ddayText(item.dateKey, new Date());
  const when = [date ? `${date.yearText} ${date.dateText}` : item.dateKey, time].filter(Boolean).join(' ');
  const edit = () => router.push({ pathname: '/add', params: { id: item.id } });

  return (
    <Screen footer={<>
      <ShareSchedule draft={manualShareDraft(item)} onEdit={edit}
        preview={{ title: item.title, hospital: item.place, when, dday, caution: null }} />
      <AddToPhoneCalendar result={draftFromManual(item)} />
    </>}>
      {showLinked ? <SuccessBanner title="준비사항을 연결했어요" onClose={() => setShowLinked(false)} /> : null}
      <View style={styles.card}>
        <View style={styles.chips}>
          <Badge label="직접 입력" icon="edit-calendar" tone="neutral" />
          {dday ? <Badge label={dday === 'D-DAY' ? '오늘' : `${dday}일 전`} tone="success" /> : null}
        </View>
        <Text accessibilityRole="header" style={styles.title}>{item.title}</Text>
        <IconRow icon="calendar-today" size="heading" strong>{when}</IconRow>
        {!time ? <IconRow icon="schedule" tone="caution">시간은 정하지 않았어요</IconRow> : null}
        {item.place ? <IconRow icon="place">{item.place}</IconRow> : null}
        {item.memo ? <IconRow icon="sticky-note-2" tone="sub">{item.memo}</IconRow> : null}
      </View>

      <LinkedGuides scheduleKey={`m:${item.id}`} />

      <Button label="일정 정보 직접 수정하기" icon="edit-calendar" variant="secondary" size="large" onPress={edit} />

      <ReminderSettings storeKey={`m:${item.id}`} result={draftFromManual(item)} route={`/schedule/${item.id}`} />

      <Button label="이 일정 지우기" icon="delete-outline" variant="link" onPress={() => setConfirming(true)} />
      <BottomSheet visible={confirming} onClose={() => setConfirming(false)} icon="delete" tone="danger"
        title="이 일정을 지울까요?"
        message="연결한 안내문은 보관함에 남아요. 휴대폰 달력에 넣은 일정은 달력 앱에서 따로 지워 주세요.">
        <Button label="지우기" size="large" variant="danger" onPress={() => {
          setConfirming(false);
          removeManual(item.id);
          router.back();
        }} />
        <Button label="그대로 두기" size="large" variant="secondary" onPress={() => setConfirming(false)} />
      </BottomSheet>
    </Screen>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.sm, padding: 20, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  chips: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', gap: spacing.xs },
  title: { fontSize: 28, lineHeight: 38, fontWeight: '700', color: colors.text },
});
