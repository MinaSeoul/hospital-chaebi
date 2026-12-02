import { standaloneGuide } from '../../../features/plan/standaloneGuide';
import { Checklist } from '../../../features/plan/Checklist';
import { useChecklist } from '../../../features/checklist/checklistStore';
import { InstructionChips } from '../../../features/plan/InstructionChips';
import { AutomaticPreparationLinks } from '../../../features/plan/AutomaticPreparationLinks';
import { linkedGuideInstructions } from '../../../features/plan/viewModel';
import { SourceEvidence } from '../../../features/plan/SourceEvidence';
import { eventSourcePages } from '../../../features/plan/sourcePages';
import { Stack, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../../components/AppText';

import { Badge } from '../../../components/Badge';
import { BottomSheet, InfoBox, SectionHeader, StatusHero, SuccessBanner } from '../../../components/Blocks';
import { Button } from '../../../components/Button';
import { Icon } from '../../../components/Icon';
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
import { useSchedules } from '../../../features/schedule/useSchedules';
import { showGuideOnHome, archivePlan, savePlanSelection, useScheduleStore, removePlan } from '../../../features/schedule/scheduleStore';
import { colors, radius, spacing, typo } from '../../../theme';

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
  const [mergeChoices, setMergeChoices] = useState<Record<string, string | null>>({});
  const saved = store.planIds.includes(planId);
  useEffect(() => {
    setExcluded([]);
    setMergeChoices({});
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

  const guide = plan ? standaloneGuide(plan) : null;
  const events = withInstructionReviewCounts(view.events.filter(event => !saved || !store.selections[planId] || store.selections[planId].includes(event.id)));
  const selected = events.filter(event => !excluded.includes(event.id));
  const groups = displayGroups(events);
  const reviewing = store.hydrated && !saved && events.length > 0;
  const matches = new Map(events.map(event => {
    const place = event.details.find(field => field.label === '장소')?.text;
    const candidates = items.filter(item => item.kind === 'document' && item.planId !== planId &&
      !!view.hospital && item.hospital === view.hospital && !!place && item.place === place &&
      !!event.dateKey && event.dateKey === item.dateKey && !!event.startTime && formatTime(event.startTime) === item.timeText &&
      event.title !== event.kindLabel && event.title === item.title && !event.reviewCount && !event.sharedReviewCount && !item.reviewCount);
    return [event.id, candidates.length === 1 ? candidates[0] : null];
  }));
  const merges = selected.flatMap(event => {
    const target = matches.get(event.id);
    return target && mergeChoices[event.id] === target.key ? [{ planId, eventId: event.id, targetKey: target.key }] : [];
  });
  const sourcesOf = (eventId: string) => plan
    ? plan.events.filter(raw => raw.event_id === eventId).flatMap(raw => eventSourcePages(plan, raw)) : [];
  const openConfirm = (eventId: string) => router.push(`/result/${planId}/event/${eventId}/confirm`);
  const linked = !!store.guideLinks[planId];
  const sameDay = events.length > 1 && events.every(e => e.dateKey && e.dateKey === events[0].dateKey);
  const dday = ddayText(events[0]?.dateKey ?? null, new Date());

  const guides = linked ? linkedGuideInstructions(view).filter(i => !i.originalTargetKeys?.length) : view.linkableInstructions;
  const commonInstructions = view.unlinkedInstructions.filter(item => !view.linkableInstructions.some(guide => guide.id === item.id));
  const guideSection = view.unlinkedInstructions.length > 0 || view.linkableInstructions.length > 0 ? (
    <>
    <AutomaticPreparationLinks view={view} />
    {commonInstructions.length > 0 ? <>
      <SectionHeader title="일정과 별도로 볼 안내" sub="수납·운영시간·생활 안내 등을 확인해 주세요." />
      <Checklist items={commonInstructions} isDone={checklist.isDone} onToggle={checklist.toggleDone} title={null} grouped sourcePlanId={planId} />
      <SourceEvidence planId={view.planId} collapsed evidence={commonInstructions.flatMap(item => item.evidence)} />
    </> : null}
    {linked && guides.length > 0 ? (
    <>
      <SectionHeader title={linked ? '일정에 연결한 준비사항' : '준비할 일정 선택'} />
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`${view.hospital ?? ''} 준비 안내, 준비사항 ${guides.length}개. ${linked ? '연결할 일정 바꾸기' : '일정 고르기'}`}
        onPress={() => router.push({ pathname: '/guide-link', params: { planId } })}
        style={({ pressed }) => [styles.guide, linked && styles.guideLinked, pressed && styles.pressed]}
      >
        <View style={styles.guideIcon}><Icon name={linked ? 'link' : 'assignment-late'} size={28} /></View>
        <View style={styles.guideBody}>
          <Text style={styles.guideTitle}>{view.hospital ? `${view.hospital} 준비 안내` : '준비 안내'}</Text>
          <Text style={styles.guideSub}>준비사항 {guides.length}개 · {linked ? '내가 연결함' : '일정 선택 전'}</Text>
        </View>
        <Text style={styles.guideAction}>{linked ? '바꾸기' : '일정 고르기'}</Text>
        <Icon name="chevron-right" size={24} />
      </Pressable>
      <Text style={styles.guideSub}>{linked ? '선택한 일정에서 준비사항을 볼 수 있어요.' : '어느 검사·진료의 준비인지 정해지지 않았어요. 해당 일정을 골라 주세요.'}</Text>
      <InstructionChips items={guides} />
      <SourceEvidence planId={view.planId} collapsed evidence={guides.flatMap(item => item.evidence)} />
    </>
    ) : null}
    </>
  ) : null;

  if (reviewing) {
    return (
      <Screen footer={<>
        <Button label={`일정 ${selected.length}개 저장하기`} icon="save" size="large" disabled={!selected.length}
          onPress={() => { savePlanSelection(planId, selected.map(event => event.id), merges); setJustSaved(selected.length); }} />
        <Button label="처음부터 다시 찍기" variant="link" onPress={() => { router.dismissAll(); router.push('/upload'); }} />
      </>}>
        <Stack.Screen options={{ title: '찾은 일정 확인' }} />
        <PageTitle title={`안내문에서\n진료·검사 ${events.length}개를 찾았어요`} subtitle="항목별로 확인해 주세요. 같은 날·같은 장소의 채혈 항목은 저장 후 목록에서 묶어 보여드려요." />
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
              selected: !excluded.includes(event.id),
              onToggle: () => setExcluded(ids => ids.includes(event.id) ? ids.filter(id => id !== event.id) : [...ids, event.id]),
              onEdit: () => router.push(`/result/${planId}/event/${event.id}/edit`),
              onReview: () => openConfirm(event.id),
              onOpen: () => router.push(`/result/${planId}/event/${event.id}`),
              sources: sourcesOf(event.id),
              match: matches.get(event.id) ?? null,
              mergeChoice: mergeChoices[event.id],
              onMerge: (key) => setMergeChoices(values => ({ ...values, [event.id]: key })),
            })} />
        ))}
        {guideSection}
      </Screen>
    );
  }

  return (
    <Screen>
      <Stack.Screen
        options={{
          title: guide ? '병원 안내' : '방문 일정표',
          headerRight: () => <ListenButton onPress={() => router.push(`/result/${view.planId}/read?scope=all`)} />,
        }}
      />
      {justSaved > 0 ? <SuccessBanner title={`일정 ${justSaved}개를 저장했어요`} onClose={() => setJustSaved(0)} /> : null}
      <View style={styles.chips}>
        <Badge label={view.hospital ?? '병원 이름을 확인해 주세요'} icon="local-hospital" tone="neutral" />
        {dday ? <Badge label={dday} icon="calendar-month" tone="primary" /> : null}
      </View>
      <PageTitle
        title={sameDay && events[0].dateText ? `${events[0].yearText ? `${events[0].yearText} ` : ''}${events[0].dateText} 방문 일정` : guide?.title ?? '병원 일정'}
        subtitle={events.length ? `진료·검사 ${events.length}개${groups.length < events.length ? ` · 채혈 항목을 묶어 목록 ${groups.length}개로 표시해요.` : '가 있어요.'}` : null}
      />

      {plan?.document.completeness === 'missing_pages' && <Notice title="일부 장 누락 · 확인 필요" message="읽은 장에서 찾은 일정이에요. 빠진 안내는 원문에서 확인해 주세요." />}
      {view.mixed ? <Notice title="여러 종류의 안내문이 섞여 있어요" message="일정이 맞는지 원문을 꼭 확인해 주세요." /> : null}

      {view.events.length === 0 ? (
        <InfoBox tone="neutral" icon="event-busy"
          title={guide ? '안내를 보관했어요' : '안내문에서 찾은 일정이 없어요'}
          message={guide ? store.hiddenGuideIds?.includes(planId) ? '보관함에서 다시 볼 수 있어요. 일정은 만들지 않았어요.'
            : '홈의 ‘챙겨 볼 안내’에서 다시 볼 수 있어요. 일정은 만들지 않았어요.' : undefined} />
      ) : (
        groupByDay(events).map((group) => (
          <DayGroup key={group.key} planId={view.planId} hospital={view.hospital} events={group.events} sourcesOf={sourcesOf} onReview={openConfirm}
            onOpenGroup={(id) => router.push(`/result/${view.planId}/group/${id}`)}
            onOpen={(id) => router.push(`/result/${view.planId}/event/${id}`)} />
        ))
      )}

      {guideSection}

      {view.contacts.length > 0 ? <ContactsCard contacts={view.contacts} /> : null}

      {guide ? <>
        <Button label={store.hiddenGuideIds?.includes(planId) ? '홈에서 다시 보기' : '홈에서 빼기'} variant="outline"
          onPress={() => showGuideOnHome(planId, !!store.hiddenGuideIds?.includes(planId))} />
        <Text style={styles.guideSub}>홈에서 빼도 안내문과 확인한 기록은 보관함에 남아요.</Text>
        <Button label="홈으로" onPress={() => router.navigate('/')} />
      </> : null}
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
  pressed: { opacity: 0.9 },
  guide: {
    flexDirection: 'row', alignItems: 'center', gap: spacing.sm, padding: spacing.md,
    borderRadius: radius.card, borderWidth: 1.5, borderStyle: 'dashed', borderColor: colors.border, backgroundColor: colors.card,
  },
  guideLinked: { borderStyle: 'solid' },
  guideIcon: { width: 52, height: 52, borderRadius: 14, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  guideBody: { flex: 1, gap: 2 },
  guideTitle: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.text },
  guideSub: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  guideAction: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.primary },
});
