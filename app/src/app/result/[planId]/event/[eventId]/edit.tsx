import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Alert, BackHandler, View } from 'react-native';
import { AppText as Text } from '../../../../../components/AppText';

import { Button } from '../../../../../components/Button';
import { ScheduleDateField } from '../../../../../components/ScheduleDateField';
import { Screen } from '../../../../../components/Screen';
import { Badge } from '../../../../../components/Badge';
import { InfoBox } from '../../../../../components/Blocks';
import { PageTitle } from '../../../../../components/PageTitle';
import { FieldCard, TextField } from '../../../../../components/TextField';
import { TimePicker } from '../../../../../components/TimePicker';
import { PlanLoadState } from '../../../../../features/plan/PlanLoadState';
import { applyDateEdits, validateEventEdit, type EventEdit, type TimeEdit } from '../../../../../features/plan/planEdits';
import { updateEvent, useDateEdits } from '../../../../../features/plan/planStore';
import { usePlanView } from '../../../../../features/plan/usePlanView';
import { CALENDAR_EDIT_NOTE, showReminderResult } from '../../../../../features/schedule/editFeedback';
import type { VisitEvent } from '../../../../../types/visitPlan';
import { colors, spacing, typo } from '../../../../../theme';

const TIME_LABEL: Record<string, string> = {
  appointment: '예약 시간', check_in: '접수 시간', arrive_by: '도착 시간', unknown: '시간',
};

export default function EditEventScreen() {
  const { planId, eventId } = useLocalSearchParams<{ planId: string; eventId: string }>();
  const { status, plan, view, errorMessage, retry } = usePlanView(planId);
  const edits = useDateEdits();
  if (status !== 'ready' || !plan) return <PlanLoadState status={status === 'error' ? 'error' : 'loading'} errorMessage={errorMessage} onRetry={retry} />;
  const event = applyDateEdits(plan, edits).events.find(item => item.event_id === eventId);
  const displayed = view?.events.find(item => item.id === eventId);
  if (!event || !displayed) return <Screen><Text>이 일정을 찾을 수 없어요.</Text><Button label="돌아가기" onPress={() => router.back()} /></Screen>;
  return <EventForm key={`${planId}:${eventId}`} planId={plan.document_id} event={event} displayedTitle={displayed.title} />;
}

function EventForm({ planId, event, displayedTitle }: { planId: string; event: VisitEvent; displayedTitle: string }) {
  const [initial] = useState(event);
  const [initialTitle] = useState(displayedTitle);
  const [title, setTitle] = useState(initialTitle);
  const [dateKey, setDateKey] = useState(initial.fields.date?.value ?? null);
  const [location, setLocation] = useState(initial.fields.location?.value ?? '');
  const [times, setTimes] = useState<TimeEdit[]>(() => initial.times.length
    ? initial.times.map((time, index) => ({ index, start: time.start, end: time.end }))
    : [{ index: 0, start: null, end: null }]);
  const [confirmedDate, setConfirmedDate] = useState(false);
  const [confirmedTimeIndices, setConfirmedTimeIndices] = useState<number[]>([]);
  const [saving, setSaving] = useState(false);
  const saveLock = useRef(false);
  useEffect(() => {
    if (!saving) return;
    const subscription = BackHandler.addEventListener('hardwareBackPress', () => true);
    return () => subscription.remove();
  }, [saving]);

  const patch: EventEdit = {};
  if (title.trim() !== initialTitle) patch.title = title.trim();
  if (dateKey && (confirmedDate || dateKey !== initial.fields.date?.value)) patch.dateKey = dateKey;
  if ((location.trim() || null) !== (initial.fields.location?.value ?? null)) patch.location = location.trim() || null;
  const changedTimes = times.filter(time => time.start !== (initial.times[time.index]?.start ?? null)
    || time.end !== (initial.times[time.index]?.end ?? null)
    || confirmedTimeIndices.includes(time.index));
  if (changedTimes.length) patch.times = changedTimes;
  const changed = Object.keys(patch).length > 0;

  const save = async () => {
    if (saveLock.current || !changed) return;
    saveLock.current = true;
    setSaving(true);
    try {
      validateEventEdit(patch, initial);
      const result = await updateEvent(planId, initial.event_id, patch);
      router.back();
      showReminderResult(result);
    } catch (error) {
      saveLock.current = false;
      setSaving(false);
      Alert.alert('저장하지 못했어요', error instanceof Error ? error.message : '다시 시도해 주세요.');
    }
  };

  return <Screen footer={<>
    <Button label={saving ? '저장하고 있어요' : '일정 저장하기'} icon="save" size="large"
      disabled={saving || !changed || !title.trim()} onPress={() => void save()} />
    <Button label="수정 취소하고 나가기" variant="link" disabled={saving} onPress={() => router.back()} />
  </>}>
    <Stack.Screen options={{ title: '일정 수정', gestureEnabled: !saving, headerBackVisible: !saving }} />
    <View collapsable={false} pointerEvents={saving ? 'none' : 'auto'} style={{ gap: spacing.md }}>
      <PageTitle eyebrow={<Badge label="수정 중" icon="edit" tone="success" />} title="일정 상세 수정"
        subtitle="안내문 내용을 알맞게 다듬어 주세요" />
      <InfoBox tone="info" icon="verified-user" message="일정 이름과 직접 확인한 날짜·시간·장소를 입력해 주세요. 고친 값은 원문과 따로 보관하고, 원문과 준비사항은 그대로 남아요." />
      <TextField label="일정 이름" icon="edit" required value={title} onChangeText={setTitle} placeholder="예: MRI 검사" />
      <ScheduleDateField value={dateKey} onChange={setDateKey} />
      {dateKey && (initial.fields.date?.needs_review || initial.fields.date?.candidates?.length) ? (
        <Button label={confirmedDate ? '날짜 확인했어요' : '이 날짜가 맞아요'} icon={confirmedDate ? 'check-circle' : undefined}
          variant="secondary" disabled={confirmedDate || saving} onPress={() => setConfirmedDate(true)} />
      ) : null}
      {times.map(time => <FieldCard key={time.index} icon="schedule" required
        label={TIME_LABEL[initial.times[time.index]?.kind ?? 'appointment'] ?? '시간'}
        hint="안내문에 적힌 예약 시간을 정확히 맞춰 주세요">
        <TimePicker value={time.start} onChange={start => setTimes(items => items.map(item => item.index === time.index ? { ...item, start } : item))} />
        {initial.times[time.index]?.end !== null && initial.times[time.index]?.end !== undefined ? <>
          <Text style={{ ...typo.body, fontWeight: '700', color: colors.text }}>종료 시간</Text>
          <TimePicker value={time.end} onChange={end => setTimes(items => items.map(item => item.index === time.index ? { ...item, end } : item))} />
        </> : null}
        {initial.times[time.index]?.needs_review || initial.times[time.index]?.candidates?.length ? (
          <Button
            label={confirmedTimeIndices.includes(time.index) ? '시간 확인했어요' : (time.start ? '이 시간이 맞아요' : '시간 미정으로 확인')}
            icon={confirmedTimeIndices.includes(time.index) ? 'check-circle' : undefined}
            variant="secondary" disabled={confirmedTimeIndices.includes(time.index) || saving}
            onPress={() => setConfirmedTimeIndices(indices => [...indices, time.index])}
          />
        ) : null}
      </FieldCard>)}
      <TextField label="진료·검사 장소" icon="place" value={location} onChangeText={setLocation} placeholder="예: 본관 2층 검사실"
        hint="병원 동 번호와 층수를 함께 적으시면 당일 길 찾기가 훨씬 수월해요" />
      <Text style={{ ...typo.small, color: colors.textSub }}>{CALENDAR_EDIT_NOTE}</Text>
    </View>
  </Screen>;
}
