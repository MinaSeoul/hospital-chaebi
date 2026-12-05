import { Checklist } from '../../../features/plan/Checklist';
import { useChecklist } from '../../../features/checklist/checklistStore';
import { AutomaticPreparationLinks } from '../../../features/plan/AutomaticPreparationLinks';
import { OtherGuides } from '../../../features/plan/OtherGuides';
import { useAutomaticPreparationLinks } from '../../../features/plan/useAutomaticPreparationLinks';
import { pendingPreparationInstructions, preparationLinkQuestion } from '../../../features/plan/preparationLinks';
import { SourceEvidence } from '../../../features/plan/SourceEvidence';
import { Stack, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { Badge } from '../../../components/Badge';
import { BottomSheet, InfoBox, SectionHeader, StatusHero, SuccessBanner } from '../../../components/Blocks';
import { Button } from '../../../components/Button';
import { ListenButton } from '../../../components/ListenButton';

import { Notice } from '../../../components/Notice';
import { PageTitle } from '../../../components/PageTitle';
import { Screen } from '../../../components/Screen';
import { ContactsCard } from '../../../features/plan/ContactsCard';
import { DayGroup } from '../../../features/plan/DayGroup';
import { displayGroups, withInstructionReviewCounts } from '../../../features/plan/eventDisplay';
import { groupByDay } from '../../../features/plan/dayGroups';
import { PlanLoadState } from '../../../features/plan/PlanLoadState';
import { ReviewDayGroup } from '../../../features/plan/ReviewDayGroup';
import { usePlanView } from '../../../features/plan/usePlanView';
import { ddayText, formatTime } from '../../../features/plan/viewModel';
import { sameScheduleCandidate } from '../../../features/schedule/sameSchedule';
import { useSchedules } from '../../../features/schedule/useSchedules';
import { archivePlan, savePlanSelection, useScheduleStore, removePlan } from '../../../features/schedule/scheduleStore';
import { spacing } from '../../../theme';

/** 저장 전에는 일정 선택, 저장 후에는 방문 일정표를 표시한다. */
export default function ScheduleScreen() {
  const { planId } = useLocalSearchParams<{ planId: string }>();
  const router = useRouter();
  const { status, view, plan, errorMessage, retry } = usePlanView(planId);
  const [confirming, setConfirming] = useState(false);
  const [justSaved, setJustSaved] = useState(0);

  const store = useScheduleStore();
  const checklist = useChecklist(planId);
  const [excluded, setExcluded] = useState<string[]>([]);
  const { items } = useSchedules();
  const comparison = useAutomaticPreparationLinks(view ?? null);
  const [deferLinking, setDeferLinking] = useState(false);
  const [mergeChoices, setMergeChoices] = useState<Record<string, string | null>>({});
  const saved = store.planIds.includes(planId);
  useEffect(() => {
    setExcluded([]);
    setMergeChoices({});
    setDeferLinking(false);
  }, [planId]);
  useEffect(() => {
    if (view?.planId !== planId || view.outOfScope) return;
    archivePlan(planId);
  }, [planId, view]);


  if (status !== 'ready' || !view || !store.hydrated) {
    return (
      <PlanLoadState
        status={status === 'error' ? 'error' : 'loading'}
        errorMessage={errorMessage}
        onRetry={retry}
      />
    );
  }

  if (view.outOfScope) {
    return (
      <Screen footer={<>
        <Button label="다시 찍기" icon="photo-camera" size="large" onPress={() => router.replace('/upload')} />
        <Button label="이대로 진행할게요" size="large" variant="secondary"
          onPress={() => router.push({ pathname: '/add', params: { hospital: view.hospital ?? '' } })} />
        <Button label="직접 입력하기" variant="link" onPress={() => router.push('/add')} />
      </>}>
        <Stack.Screen options={{ title: '분석 실패 안내' }} />
        <StatusHero icon="error-outline" tone="danger" title="병원 안내문을 찾지 못했어요"
          message={'병원 이름이나 진료·검사 안내가 보이지 않아요.\n안내문 전체가 나오게 다시 찍어 주세요.'} />
        <InfoBox tone="info" icon="info-outline"
          message={'이대로 진행하면 읽은 병원 이름만 채워 드려요.\n날짜·시간은 직접 입력해 주세요.'} />
      </Screen>
    );
  }

  const preparationOnly = !view.events.length && view.linkableInstructions.length > 0;
  const events = withInstructionReviewCounts(view.events.filter(event => !saved || !store.selections[planId] || store.selections[planId].includes(event.id)));
  // 날짜가 없는 일정은 저장할 수 없다.
  const selected = events.filter(event => !excluded.includes(event.id) && !!event.dateKey);
  const groups = displayGroups(events);
  const reviewing = store.hydrated && !saved && events.length > 0;
  // 이미 저장한 일정과 같은 예약으로 보이면 합칠지 묻는다. 이름이 조금 달라도(갑상선 수술 ↔ 갑상선 절제술) 종류·날짜가 맞으면 묻고,
  // 날짜가 비어 있는 일정(수술 후 안내문 속 수술 날짜 등)도 묻는다. 자동으로 합치지는 않는다.
  const matches = new Map(events.map(event => [event.id, sameScheduleCandidate({
    title: event.title, kind: event.kindLabel, dateKey: event.dateKey,
    timeText: event.startTime ? formatTime(event.startTime) : null, hospital: view.hospital,
  }, items.filter(item => item.kind === 'document'), planId)]));
  const merges = events.filter(event => !excluded.includes(event.id)).flatMap(event => {
    const target = matches.get(event.id);
    return target && mergeChoices[event.id] === target.key ? [{ planId, eventId: event.id, targetKey: target.key }] : [];
  });
  // 날짜가 없는 일정도 기존 일정과 합치면 저장한다.
  const saveIds = [...new Set([...selected.map(event => event.id), ...merges.map(merge => merge.eventId)])];
  const openConfirm = (eventId: string) => router.push(`/result/${planId}/event/${eventId}/confirm`);
  const sameDay = events.length > 1 && events.every(e => e.dateKey && e.dateKey === events[0].dateKey);
  const dday = ddayText(events[0]?.dateKey ?? null, new Date());

  const commonInstructions = view.unlinkedInstructions.filter(item => !view.linkableInstructions.some(guide => guide.id === item.id));
  const reviewGuideSection = <OtherGuides items={commonInstructions} />;
  const guideSection = view.unlinkedInstructions.length > 0 || view.linkableInstructions.length > 0 ? (
    <>
    {commonInstructions.length > 0 ? <>
      <SectionHeader title="일정과 별도로 볼 안내" sub="수납·운영시간·생활 안내 등을 확인해 주세요." />
      <Checklist items={commonInstructions} isDone={checklist.isDone} onToggle={checklist.toggleDone} title={null} grouped sourcePlanId={planId} />
      <SourceEvidence planId={view.planId} collapsed evidence={commonInstructions.flatMap(item => item.evidence)} />
    </> : null}
    </>
  ) : null;

  const pendingGuides = pendingPreparationInstructions(view, comparison.links, comparison.candidates, store.guideLinks[planId])
    .filter(item => comparison.links[item.id]?.mode !== 'manual');
  const linkQuestion = preparationLinkQuestion(view, comparison.links, comparison.candidates, comparison.result, store.guideLinks[planId]);
  if (reviewing && !deferLinking && pendingGuides.length > 0 && (linkQuestion || comparison.status !== 'idle')) {
    return <Screen footer={<Button label="나중에 연결하고 일정 확인" variant="link" onPress={() => setDeferLinking(true)} />}>
      <Stack.Screen options={{ title: '준비 안내 연결' }} />
      <PageTitle title="안내를 먼저 연결할게요" subtitle="연결을 마치면 새로 찾은 예약을 확인해요." />
      <AutomaticPreparationLinks key={view.planId} view={view} questionOnly />
    </Screen>;
  }

  if (reviewing) {
    return (
      <Screen footer={<>
        <Button label={`일정 ${saveIds.length}개 저장하기`} icon="save" size="large" disabled={!saveIds.length}
          onPress={() => { savePlanSelection(planId, saveIds, merges); setJustSaved(saveIds.length); }} />
        <Button label="처음부터 다시 찍기" variant="link" onPress={() => { router.dismissAll(); router.push('/upload'); }} />
      </>}>
        <Stack.Screen options={{ title: '찾은 일정 확인' }} />
        <PageTitle title={`진료·검사 ${events.length}개를 찾았어요`} subtitle="저장할 일정에 체크하고, 틀린 내용은 고쳐 주세요." />
        {plan?.document.completeness === 'missing_pages' && <Notice title="일부 장 누락 · 확인 필요" message="읽은 장에서 찾은 일정이에요. 빠진 안내는 원문에서 확인해 주세요." />}
        {view.mixed ? <Notice title="여러 종류의 안내문이 섞여 있어요" message="일정이 맞는지 원문을 꼭 확인해 주세요." /> : null}
        {groupByDay(events).map((group) => (
          <ReviewDayGroup key={group.key} events={group.events}
            isSelected={(id) => !excluded.includes(id)}
            onToggleAll={(select) => setExcluded(ids => select
              ? ids.filter(x => !group.events.some(e => e.id === x))
              : [...new Set([...ids, ...group.events.map(e => e.id)])])}
            cardProps={(event) => ({
              event,
              selected: !excluded.includes(event.id) && !!event.dateKey,
              onToggle: () => setExcluded(ids => ids.includes(event.id) ? ids.filter(id => id !== event.id) : [...ids, event.id]),
              onEdit: () => router.push(`/result/${planId}/event/${event.id}/edit`),
              onReview: () => openConfirm(event.id),
              onOpen: () => router.push(`/result/${planId}/event/${event.id}`),
              match: matches.get(event.id) ?? null,
              mergeChoice: mergeChoices[event.id],
              onMerge: (key) => setMergeChoices(values => ({ ...values, [event.id]: key })),
            })} />
        ))}
        {reviewGuideSection}
      </Screen>
    );
  }

  return (
    <Screen>
      <Stack.Screen
        options={{
          title: preparationOnly ? '준비 안내 연결' : view.events.length ? '방문 일정표' : '안내문 확인',
          headerRight: () => <ListenButton onPress={() => router.push(`/result/${view.planId}/read?scope=all`)} />,
        }}
      />
      {justSaved > 0 ? <SuccessBanner title={`일정 ${justSaved}개를 저장했어요`} onClose={() => setJustSaved(0)} /> : null}
      <View style={styles.chips}>
        <Badge label={view.hospital ?? '병원 이름을 확인해 주세요'} icon="local-hospital" tone="neutral" />
        {dday ? <Badge label={dday} icon="calendar-month" tone="primary" /> : null}
      </View>
      <PageTitle
        title={sameDay && events[0].dateText ? `${events[0].yearText ? `${events[0].yearText} ` : ''}${events[0].dateText} 방문 일정` : preparationOnly ? '준비 안내를 일정에 연결해요' : events.length ? '병원 일정' : '안내문 확인'}
        subtitle={events.length ? `진료·검사 ${events.length}개${groups.length < events.length ? ` · 채혈 항목을 묶어 목록 ${groups.length}개로 표시해요.` : '가 있어요.'}` : null}
      />

      {plan?.document.completeness === 'missing_pages' && <Notice title="일부 장 누락 · 확인 필요" message="읽은 장에서 찾은 일정이에요. 빠진 안내는 원문에서 확인해 주세요." />}
      {view.mixed ? <Notice title="여러 종류의 안내문이 섞여 있어요" message="일정이 맞는지 원문을 꼭 확인해 주세요." /> : null}

      {/* 예약지와 준비 안내를 함께 올려도, 저장된 다른 일정과의 연결을 여기서 확인한다. */}
      <AutomaticPreparationLinks key={view.planId} view={view} pendingOnly={!preparationOnly} />

      {view.events.length === 0 ? (
        <InfoBox tone="neutral" icon="event-busy"
          title={preparationOnly ? '준비 안내를 일정과 함께 확인해요' : '안내문에서 찾은 일정이 없어요'}
          message={preparationOnly ? '맞는 일정이 분명하면 자동으로 연결해요. 남은 안내는 적용할 일정을 골라 주세요.' : '원문과 확인한 내용은 안내문 보관함에 남아요.'} />
      ) : (
        groupByDay(events).map((group) => (
          <DayGroup key={group.key} planId={view.planId} hospital={view.hospital} events={group.events} onReview={openConfirm}
            onOpenGroup={(id) => router.push(`/result/${view.planId}/group/${id}`)}
            onOpen={(id) => router.push(`/result/${view.planId}/event/${id}`)} />
        ))
      )}

      {guideSection}

      {view.contacts.length > 0 ? <ContactsCard contacts={view.contacts} /> : null}

      {preparationOnly ? <Button label="예약 일정 직접 추가하기" variant="secondary" icon="add"
        onPress={() => router.push({ pathname: '/add', params: { hospital: view.hospital ?? '', linkFrom: planId } })} /> : null}
      {!view.events.length ? <Button label="홈으로" onPress={() => router.navigate('/')} /> : null}
      {saved ? <Button label="내 일정에서 빼기" icon="remove-circle-outline" variant="link" onPress={() => setConfirming(true)} /> : null}
      <BottomSheet visible={confirming} onClose={() => setConfirming(false)} icon="delete-outline" tone="danger"
        title="이 안내문의 일정을 뺄까요?"
        message="연결된 준비사항과 체크 기록도 함께 빠져요. 휴대폰 달력에 넣은 일정은 달력 앱에서 따로 지워 주세요.">
        <Button label="빼기" size="large" variant="danger" onPress={() => {
          setConfirming(false);
          removePlan(view.planId);
          router.navigate('/');
        }} />
        <Button label="그대로 두기" size="large" variant="secondary" onPress={() => setConfirming(false)} />
      </BottomSheet>
    </Screen>
  );
}

const styles = StyleSheet.create({
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs, paddingHorizontal: 4 },
});
