import { useState } from 'react';
import { Alert, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { InfoBox } from '../../components/Blocks';
import { Icon } from '../../components/Icon';
import { MonthCalendar } from '../../components/MonthCalendar';
import { parseDateKey, todayKey } from '../schedule/dateUtils';
import { formatDate } from './viewModel';
import { confirmDate } from './planStore';
import { CALENDAR_EDIT_NOTE, showReminderResult } from '../schedule/editFeedback';
import { guessDateFromText } from './planEdits';
import { colors, fontSize, lineHeight } from '../../theme';

/**
 * 날짜를 알 수 없거나 확인이 필요한 일정에서, 원문을 보고 사용자가 날짜를 직접 정한다.
 * 정한 값은 이 기기에만 저장된다. (안내문 원문·서버 결과는 바뀌지 않는다)
 * 원문에 "11월 25일"처럼 연도 없는 날짜가 있으면 그 날짜를 미리 골라 둔다. 확정은 사용자가 누를 때만 된다.
 */
export function DateConfirm({
  planId,
  eventId,
  currentKey,
  evidenceText,
  needsDate,
  confirmed = false,
}: {
  planId: string;
  eventId: string;
  currentKey: string | null;
  /** 날짜 부분의 원문 구절 (미리 고를 날짜를 짐작할 때만 쓴다) */
  evidenceText: string;
  /** true: 날짜가 비어 있음 / false: 날짜는 있지만 확인이 필요함 */
  needsDate: boolean;
  /** 이미 사용자가 날짜를 확인한 경우: 다시 바꿀 수 있게만 한다 */
  confirmed?: boolean;
}) {
  const today = todayKey();
  const initial = currentKey ?? guessDateFromText(evidenceText, new Date()) ?? today;
  const parsed = parseDateKey(initial) ?? parseDateKey(today)!;
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [month, setMonth] = useState({ year: parsed.year, month: parsed.month });
  const [selected, setSelected] = useState<string | null>(currentKey ?? guessDateFromText(evidenceText, new Date()));

  const selectedText = selected ? formatDate(selected) : null;

  const openPicker = () => {
    const next = currentKey ?? guessDateFromText(evidenceText, new Date());
    const date = parseDateKey(next ?? today)!;
    setSelected(next);
    setMonth({ year: date.year, month: date.month });
    setOpen(true);
  };

  // 날짜를 정해야 할 때는 ‘내용을 확인할 항목’ 박스와 같은 분홍 박스로 눈에 띄게 보여 준다.
  if (!open && !confirmed) {
    return (
      <InfoBox tone="caution" icon="priority-high" title={needsDate ? '날짜를 알 수 없어요' : '날짜를 확인해 주세요'}
        message={'원문을 보고 날짜를 직접 골라 주세요.\n고른 날짜는 이 휴대폰에만 저장돼요.'}>
        <Button label={needsDate ? '날짜 고르기' : '날짜 바꾸기'} icon="calendar-month" variant="outline" onPress={openPicker} />
      </InfoBox>
    );
  }

  if (!open) {
    return (
      <Card style={styles.card}>
        <View style={styles.head}>
          <Icon name="event-available" size={26} color={colors.primary} />
          <Text style={styles.title}>직접 확인한 날짜예요</Text>
        </View>
        <Text style={styles.body}>날짜가 틀렸다면 다시 고를 수 있어요. 설정한 알림도 새 날짜에 맞춰 바뀌어요.</Text>
        <Button label="날짜 바꾸기" icon="calendar-month" variant="secondary" onPress={openPicker} />
      </Card>
    );
  }

  return (
    <Card style={styles.card}>
      <Text style={styles.title}>날짜 고르기</Text>
      <MonthCalendar
        year={month.year}
        month={month.month}
        onChangeMonth={setMonth}
        selectedKey={selected}
        onSelect={setSelected}
        today={today}
      />
      <View accessibilityLiveRegion="polite">
        <Text style={styles.body}>
          {selectedText ? `${selectedText.yearText} ${selectedText.dateText}` : '날짜를 눌러 골라 주세요.'}
        </Text>
      </View>
      <Text style={styles.body}>{CALENDAR_EDIT_NOTE}</Text>
      <Button
        label={saving ? '저장하고 있어요' : '이 날짜로 확인했어요'}
        disabled={!selected || saving}
        onPress={() => {
          if (!selected || saving) return;
          setSaving(true);
          void confirmDate(planId, eventId, selected).then(result => {
            setOpen(false);
            showReminderResult(result);
          }).catch(() => Alert.alert('저장하지 못했어요', '다시 시도해 주세요.'))
            .finally(() => setSaving(false));
        }}
      />
      <Button label="취소" disabled={saving} variant="link" onPress={() => setOpen(false)} />
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { flex: 1, fontSize: fontSize.heading, lineHeight: lineHeight.heading, fontWeight: '700', color: colors.text },
  body: { fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.text },
});
