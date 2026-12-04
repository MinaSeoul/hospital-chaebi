import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Alert, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../../../../components/AppText';
import { InfoBox } from '../../../../../components/Blocks';
import { Button } from '../../../../../components/Button';
import { MonthCalendar } from '../../../../../components/MonthCalendar';
import { Screen } from '../../../../../components/Screen';
import { PlanLoadState } from '../../../../../features/plan/PlanLoadState';
import { guessDateFromText } from '../../../../../features/plan/planEdits';
import { confirmDate } from '../../../../../features/plan/planStore';
import { splitTitle } from '../../../../../features/plan/titleParts';
import { tidyText } from '../../../../../features/plan/tidyText';
import { usePlanView } from '../../../../../features/plan/usePlanView';
import { formatDate } from '../../../../../features/plan/viewModel';
import { parseDateKey, todayKey } from '../../../../../features/schedule/dateUtils';
import { CALENDAR_EDIT_NOTE, showReminderResult } from '../../../../../features/schedule/editFeedback';
import { colors, spacing, typo } from '../../../../../theme';

/**
 * 날짜를 알 수 없거나 확인이 필요한 일정에서, 안내문 내용을 보며 날짜를 직접 고르는 화면.
 * 정한 값은 이 기기에만 저장된다. (안내문 원문·서버 결과는 바뀌지 않는다)
 * 원문에 "11월 25일"처럼 연도 없는 날짜가 있으면 그 날짜를 미리 골라 둔다. 확정은 사용자가 저장을 누를 때만 된다.
 */
export default function PickDate() {
  const { planId, eventId } = useLocalSearchParams<{ planId: string; eventId: string }>();
  const { status, view, retry, errorMessage } = usePlanView(planId);
  const event = view?.events.find(item => item.id === eventId);
  if (!view || !event) {
    return <PlanLoadState status={status === 'error' || (view && !event) ? 'error' : 'loading'} onRetry={retry} errorMessage={errorMessage} />;
  }
  return <Picker planId={planId} eventId={eventId} title={event.title} currentKey={event.dateKey}
    evidenceText={event.dateEvidence.map(item => item.text).join(' ')} />;
}

function Picker({ planId, eventId, title, currentKey, evidenceText }: {
  planId: string; eventId: string; title: string; currentKey: string | null; evidenceText: string;
}) {
  const today = todayKey();
  const initial = currentKey ?? guessDateFromText(evidenceText, new Date());
  const shownEvidence = tidyText(evidenceText);
  const start = parseDateKey(initial ?? today) ?? parseDateKey(today)!;
  const [month, setMonth] = useState({ year: start.year, month: start.month });
  const [selected, setSelected] = useState<string | null>(initial);
  const [saving, setSaving] = useState(false);
  const picked = selected ? formatDate(selected) : null;

  const save = () => {
    if (!selected || saving) return;
    setSaving(true);
    confirmDate(planId, eventId, selected).then(result => {
      showReminderResult(result);
      router.back();
    }).catch(() => {
      setSaving(false);
      Alert.alert('저장하지 못했어요', '다시 시도해 주세요.');
    });
  };

  return <Screen footer={<>
    <Button label={saving ? '저장하고 있어요' : '이 날짜로 저장하기'} icon="check" size="large" disabled={!selected || saving} onPress={save} />
    <Button label="취소" variant="link" disabled={saving} onPress={() => router.back()} />
  </>}>
    <Stack.Screen options={{ title: '날짜 고르기' }} />
    <Text style={styles.eyebrow}>{splitTitle(title).main}</Text>
    <Text accessibilityLiveRegion="polite" style={[styles.value, !picked && styles.empty]}>
      {picked ? `${picked.yearText} ${picked.dateText}` : '날짜를 눌러 골라 주세요'}
    </Text>
    {shownEvidence ? (
      <InfoBox tone="neutral" icon="description" title="안내문에 적힌 내용" message={shownEvidence} />
    ) : <InfoBox tone="info" icon="info-outline" message="안내문에서 날짜를 찾지 못했어요. 안내문을 보고 날짜를 골라 주세요." />}
    <View>
      <MonthCalendar year={month.year} month={month.month} onChangeMonth={setMonth}
        selectedKey={selected} onSelect={setSelected} today={today} />
    </View>
    <Text style={styles.note}>{CALENDAR_EDIT_NOTE}</Text>
  </Screen>;
}

const styles = StyleSheet.create({
  eyebrow: { paddingHorizontal: 4, fontSize: typo.body.fontSize, fontWeight: '600', color: colors.textSub },
  value: { paddingHorizontal: 4, ...typo.display, color: colors.text },
  empty: { ...typo.headline, color: colors.caution },
  note: { paddingHorizontal: 4, marginBottom: spacing.sm, ...typo.small, color: colors.textSub },
});
