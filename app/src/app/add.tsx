import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Alert, BackHandler, View } from 'react-native';
import { AppText as Text } from '../components/AppText';

import { Button } from '../components/Button';
import { Screen } from '../components/Screen';
import { ScheduleDateField } from '../components/ScheduleDateField';
import { Badge } from '../components/Badge';
import { PageTitle } from '../components/PageTitle';
import { FieldCard, TextField } from '../components/TextField';
import { InstructionChips } from '../features/plan/InstructionChips';
import { usePlanView } from '../features/plan/usePlanView';
import { TimePicker, type TimeValue } from '../components/TimePicker';
import { todayKey } from '../features/schedule/dateUtils';
import { useSchedules } from '../features/schedule/useSchedules';
import { addManual, updateManual, useScheduleStore, type ManualSchedule } from '../features/schedule/scheduleStore';
import { validDate } from '../features/schedule/manualSchedule';
import { CALENDAR_EDIT_NOTE, showReminderResult } from '../features/schedule/editFeedback';
import { colors, spacing, typo } from '../theme';

export default function AddScheduleScreen() {
  const { date, id, guide, hospital, linkFrom } = useLocalSearchParams<{ date?: string; id?: string; guide?: string; hospital?: string; linkFrom?: string }>();
  const { manual, hydrated } = useScheduleStore();
  const item = manual.find(value => value.id === id);
  if (id && !hydrated) return <Screen><Text>일정을 불러오고 있어요.</Text></Screen>;
  if (id && !item) return <Screen>
    <Text>이 일정을 찾을 수 없어요.</Text>
    <Button label="돌아가기" onPress={() => router.back()} />
  </Screen>;
  return <ScheduleForm key={id ?? 'new'} item={item} guide={guide} hospital={hospital} linkFrom={linkFrom} initialDate={date && validDate(date) ? date : guide || hospital !== undefined ? '' : todayKey()} />;
}

function ScheduleForm({ item, initialDate, guide, hospital, linkFrom }: { guide?: string; hospital?: string; item?: ManualSchedule; initialDate: string; linkFrom?: string }) {
  const [title, setTitle] = useState(item?.title ?? (guide ? '병원 방문' : ''));
  const [hospitalName, setHospitalName] = useState(item?.hospital ?? hospital ?? '');
  const [place, setPlace] = useState(item?.place ?? '');
  const [memo, setMemo] = useState(item?.memo ?? '');
  const [dateKey, setDateKey] = useState(item?.dateKey ?? initialDate);
  const [time, setTime] = useState<TimeValue>(item?.time ?? null);
  const [saving, setSaving] = useState(false);
  const { pendingGuides, items } = useSchedules();
  const saveLock = useRef(false);
  useEffect(() => {
    if (!saving) return;
    const subscription = BackHandler.addEventListener('hardwareBackPress', () => true);
    return () => subscription.remove();
  }, [saving]);

  const save = async () => {
    if (saveLock.current || !title.trim() || !validDate(dateKey)) return;
    saveLock.current = true;
    setSaving(true);
    const input = { title, hospital: hospitalName.trim() || null, place: place.trim() || null, memo: memo.trim() || null, dateKey, time };
    try {
      if (item) {
        const result = await updateManual(item.id, input);
        router.back();
        showReminderResult(result);
      } else {
        const newId = addManual({ ...input, title: title.trim() }, guide);
        if (guide) { router.replace(`/schedule/${newId}`); return; }
        if (linkFrom) {
          router.replace({ pathname: '/guide-link', params: { planId: linkFrom, select: `m:${newId}` } });
          return;
        }
        // 아직 일정에 연결하지 않은 준비 안내문이 있으면, 방금 만든 일정에 연결할지 바로 묻는다(홈에는 띄우지 않는다).
        if (pendingGuides.length && dateKey >= todayKey()) {
          router.replace({ pathname: '/guide-link', params: { planId: pendingGuides[0], select: `m:${newId}` } });
          return;
        }
        router.navigate({ pathname: '/calendar', params: { date: dateKey } });
      }
    } catch (error) {
      saveLock.current = false;
      setSaving(false);
      Alert.alert('저장하지 못했어요', error instanceof Error ? error.message : '다시 시도해 주세요.');
    }
  };

  const isNew = !item;
  return <Screen footer={<>
    <Button label={saving ? '저장하고 있어요' : isNew ? (guide ? '일정 저장하기' : '새 일정 저장하기') : '일정 저장하기'} icon="save"
      size="large" disabled={saving || !title.trim() || !validDate(dateKey)} onPress={() => void save()} />
    <Button label={isNew ? '등록 취소하고 돌아가기' : '수정 취소하고 나가기'} variant="link" disabled={saving} onPress={() => router.back()} />
  </>}>
    <Stack.Screen options={{ title: item ? '일정 수정' : guide ? '새 일정 등록' : '새 일정 등록', gestureEnabled: !saving, headerBackVisible: !saving }} />
    <View collapsable={false} pointerEvents={saving ? 'none' : 'auto'} style={{ gap: spacing.md }}>
      {guide ? <PageTitle title="날짜를 넣어 새 일정으로 저장해요" subtitle="날짜를 입력하면 준비사항과 함께 저장돼요" />
        : item ? <PageTitle eyebrow={<Badge label="수정 중" icon="edit" tone="success" />} title="일정을 알맞게 고쳐 주세요"
          subtitle="고친 내용은 홈 화면과 달력에 바로 반영돼요." />
        : <PageTitle eyebrow={<Badge label="직접 등록" icon="edit-calendar" tone="success" />} title="다녀올 병원 일정을 입력해 주세요"
          subtitle="종이 안내문이 없어도 날짜와 장소를 등록해 두면 잊지 않고 챙겨 드려요." />}
      <TextField label="진료 또는 검사 이름" icon="medical-services" value={title} onChangeText={setTitle}
        placeholder="예: 소화기내과 진료" required suggestions={guide ? undefined : SUGGESTIONS} />
      <ScheduleDateField value={dateKey} onChange={setDateKey}
        info={guide && !dateKey ? '안내문에 날짜가 없어요. 병원에서 받은 날짜를 골라 주세요.' : null} />
      <FieldCard label="방문 시간" icon="schedule" hint={guide ? null : '병원 예약 시간을 정확하게 맞춰 주세요'}>
        <TimePicker value={time} onChange={setTime} />
      </FieldCard>
      <TextField label="병원 이름" icon="local-hospital" value={hospitalName} onChangeText={setHospitalName}
        placeholder="예: 서울대학교병원" badge={hospital && hospitalName === hospital ? '안내문에서 읽었어요' : null}
        suggestions={[...new Set(items.map(item => item.hospital).filter((name): name is string => !!name))].slice(0, 4)}
        hint="병원 이름이 있으면 이 예약에 맞는 준비 안내를 찾을 수 있어요" />
      <TextField label="진료·검사 장소" icon="place" value={place} onChangeText={setPlace} placeholder="예: 본관 2층 검사실"
        hint="동 번호와 층수를 함께 적으시면 당일 길 찾기가 수월해요" />
      <TextField label="메모" icon="sticky-note-2" value={memo} onChangeText={setMemo} multiline maxLength={300}
        placeholder="예: 신분증 지참, 전날 밤 금식" />
      {guide ? <GuidePreview planId={guide} /> : null}
      {item ? <Text style={{ ...typo.small, color: colors.textSub }}>{CALENDAR_EDIT_NOTE}</Text> : null}
    </View>
  </Screen>;
}

const SUGGESTIONS = ['정기 진료', '혈액 검사', 'CT 검사', 'MRI 검사', '물리치료'];

/** 시안 ui_10_6: 새 일정에 함께 저장될 준비사항 */
function GuidePreview({ planId }: { planId: string }) {
  const { view } = usePlanView(planId);
  if (!view?.linkableInstructions.length) return null;
  return <FieldCard label={`연결될 준비사항 ${view.linkableInstructions.length}개`} icon="format-list-bulleted" showMark={false}>
    <InstructionChips items={view.linkableInstructions} />
  </FieldCard>;
}
