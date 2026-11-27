import { useState } from 'react';
import { AppText as Text } from './AppText';
import { MonthCalendar } from './MonthCalendar';
import { SectionTitle } from './SectionTitle';
import { dateLabel, parseDateKey, todayKey } from '../features/schedule/dateUtils';
import { colors, typo } from '../theme';

export function ScheduleDateField({ value, onChange }: { value: string | null; onChange: (value: string) => void }) {
  const today = todayKey();
  const initial = parseDateKey(value ?? today) ?? parseDateKey(today)!;
  const [month, setMonth] = useState({ year: initial.year, month: initial.month });
  return <>
    <SectionTitle>날짜</SectionTitle>
    <Text style={{ ...typo.heading, color: colors.primary }}>
      {value ? dateLabel(value) : '날짜를 골라 주세요'}
    </Text>
    <MonthCalendar year={month.year} month={month.month} onChangeMonth={setMonth}
      selectedKey={value} onSelect={onChange} today={today} />
  </>;
}
