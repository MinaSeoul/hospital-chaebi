import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { MonthCalendar } from '../../components/MonthCalendar';
import { parseDateKey, todayKey } from '../schedule/dateUtils';
import { formatDate } from './viewModel';
import { confirmDate } from './planStore';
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
  const [month, setMonth] = useState({ year: parsed.year, month: parsed.month });
  const [selected, setSelected] = useState<string | null>(currentKey ?? guessDateFromText(evidenceText, new Date()));

  const selectedText = selected ? formatDate(selected) : null;

  if (!open) {
    return (
      <Card style={styles.card}>
        <Text style={styles.title}>
          {confirmed ? '직접 확인한 날짜예요' : needsDate ? '날짜를 알 수 없어요' : '날짜를 확인해 주세요'}
        </Text>
        <Text style={styles.body}>
          {confirmed
            ? '날짜가 틀렸다면 다시 고를 수 있어요. 날짜를 바꾸면 설정한 알림은 꺼져요.'
            : '원문을 보고 날짜를 직접 골라 주세요. 고른 날짜는 이 휴대폰에만 저장돼요.'}
        </Text>
        <Button
          label={needsDate ? '날짜 고르기' : '날짜 바꾸기'}
          variant={confirmed ? 'outline' : 'primary'}
          onPress={() => setOpen(true)}
        />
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
      <Button
        label="이 날짜로 확인했어요"
        disabled={!selected}
        onPress={() => {
          if (!selected) return;
          void confirmDate(planId, eventId, selected);
          setOpen(false);
        }}
      />
      <Button label="취소" variant="outline" onPress={() => setOpen(false)} />
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: 12 },
  title: { fontSize: fontSize.heading, lineHeight: lineHeight.heading, fontWeight: '700', color: colors.text },
  body: { fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.text },
});
