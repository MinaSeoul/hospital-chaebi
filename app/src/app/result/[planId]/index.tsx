import { eventSourcePages } from '../../../features/plan/sourcePages';
import { Stack, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../../components/AppText';

import { Button } from '../../../components/Button';
import { ListenButton } from '../../../components/ListenButton';

import { Card } from '../../../components/Card';
import { Notice } from '../../../components/Notice';
import { Screen } from '../../../components/Screen';
import { SectionTitle } from '../../../components/SectionTitle';
import { ContactsCard } from '../../../features/plan/ContactsCard';
import { EventCard } from '../../../features/plan/EventCard';
import { InstructionList } from '../../../features/plan/InstructionList';
import { PlanLoadState } from '../../../features/plan/PlanLoadState';
import { usePlanView } from '../../../features/plan/usePlanView';
import { formatTime } from '../../../features/plan/viewModel';
import { useSchedules } from '../../../features/schedule/useSchedules';
import { archivePlan, savePlanSelection, useScheduleStore, removePlan } from '../../../features/schedule/scheduleStore';
import { colors, fontSize, lineHeight } from '../../../theme';

/**
 * 안내·일정 화면: 병원 방문 일정을 날짜·시간 순으로 한눈에 보여 준다.
 * 일정을 누르면 해당 일정의 상세 안내(준비사항 체크리스트)로 이동한다.
 */
export default function ScheduleScreen() {
  const { planId, analyzed } = useLocalSearchParams<{ planId: string; analyzed?: string }>();
  const router = useRouter();
  const { status, view, plan, errorMessage, retry } = usePlanView(planId);
  const [confirming, setConfirming] = useState(false);

  const store = useScheduleStore();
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
    if (analyzed === '1' && !view.events.length && view.unlinkedInstructions.length) {
      router.replace({ pathname: '/guide-link', params: { planId } });
    }
  }, [planId, analyzed, view, router]);


  if (status !== 'ready' || !view || !store.hydrated) {
    return (
      <PlanLoadState
        status={status === 'error' ? 'error' : 'loading'}
        errorMessage={errorMessage}
        onRetry={retry}
      />
    );
  }

  const events = view.events.filter(event => !saved || !store.selections[planId] || store.selections[planId].includes(event.id));
  const selected = events.filter(event => !excluded.includes(event.id));
  const reviewing = store.hydrated && !saved && !view.outOfScope && events.length > 0;
  const matches = new Map(events.map(event => {
    const place = event.details.find(field => field.label === '장소')?.text;
    const candidates = items.filter(item => item.kind === 'document' && item.planId !== planId &&
      !!view.hospital && item.hospital === view.hospital && !!place && item.place === place &&
      !!event.dateKey && event.dateKey === item.dateKey && !!event.startTime && formatTime(event.startTime) === item.timeText &&
      event.title !== event.kindLabel && event.title === item.title && !event.reviewCount && !item.reviewCount);
    return [event.id, candidates.length === 1 ? candidates[0] : null];
  }));
  const merges = selected.flatMap(event => {
    const target = matches.get(event.id);
    return target && mergeChoices[event.id] === target.key ? [{ planId, eventId: event.id, targetKey: target.key }] : [];
  });
  return (
    <Screen footer={reviewing ? <Button label={`일정 ${selected.length}개 저장하기`} disabled={!selected.length}
      onPress={() => savePlanSelection(planId, selected.map(event => event.id), merges)} /> : undefined}>
      <Stack.Screen
        options={{
          title: reviewing ? '등록 전 확인' : '방문 일정표',
          headerRight: () => !reviewing && <ListenButton onPress={() => router.push(`/result/${view.planId}/read?scope=all`)} />,
        }}
      />
      <View style={styles.header}>
        <Text accessibilityRole="header" style={styles.hospital}>
          {view.hospital ?? '병원 이름을 확인해 주세요'}
        </Text>
        <Text style={styles.count}>일정 {events.length}건</Text>
      </View>

      {reviewing && <Text style={styles.empty}>저장할 일정을 고르고 날짜와 시간이 맞는지 확인해 주세요.</Text>}
      {plan?.document.completeness === 'missing_pages' && <Notice title="일부 장 누락 · 확인 필요" message="읽은 장에서 찾은 일정이에요. 빠진 안내는 원문에서 확인해 주세요." />}
      {view.outOfScope ? (
        <Notice
          title="병원 안내문이 아닌 것 같아요"
          message="안내문을 다시 찍어 주세요. 병원 이름과 날짜가 보이게 찍으면 더 잘 읽어요."
        />
      ) : view.mixed ? (
        <Notice
          title="여러 종류의 안내문이 섞여 있어요"
          message="일정이 맞는지 원문을 꼭 확인해 주세요."
        />
      ) : null}

      {view.reviewCount > 0 ? (
        <Notice
          title={`확인이 필요한 내용이 ${view.reviewCount}개 있어요`}
          message="표시된 항목은 원문을 확인하거나 병원에 문의해 주세요."
        />
      ) : null}

      {view.events.length === 0 ? (
        <Card>
          <Text style={styles.empty}>안내문에서 찾은 일정이 없어요.</Text>
        </Card>
      ) : (
        events.map((event) => (
          <View key={event.id} style={{ gap: 8 }}>
          <EventCard
            key={event.id}
            planId={view.planId}
            event={event}
            onPress={() => router.push(`/result/${view.planId}/event/${event.id}`)}
          />
          {plan && plan.events.filter(raw => raw.event_id === event.id).flatMap(raw => eventSourcePages(plan, raw)).map(label =>
            <Text key={label} style={styles.count}>{label}</Text>)}
          {event.reviewCount > 0 && <Button label="확인 필요 · 원문 보기" variant="outline"
            onPress={() => router.push(`/result/${planId}/event/${event.id}/confirm`)} />}
          {reviewing && matches.get(event.id) && !excluded.includes(event.id) && <Card>
            <Text style={styles.hospital}>이미 등록한 일정과 같아 보여요</Text>
            <Text style={styles.empty}>{matches.get(event.id)?.dateText} {matches.get(event.id)?.timeText} · {event.title}</Text>
            <Button label={mergeChoices[event.id] ? '✓ 같은 일정으로 합치기' : '같은 일정이에요 · 합치기'}
              variant="secondary" onPress={() => setMergeChoices(values => ({ ...values, [event.id]: matches.get(event.id)!.key }))} />
            <Button label={mergeChoices[event.id] === null ? '✓ 따로 저장하기' : '다른 일정이에요'}
              variant="outline" onPress={() => setMergeChoices(values => ({ ...values, [event.id]: null }))} />
          </Card>}
          {reviewing && <Button label="일정 고치기" variant="outline" onPress={() => router.push(`/result/${planId}/event/${event.id}/edit`)} />}
          {reviewing && <Button label={excluded.includes(event.id) ? '선택 안 됨 · 저장할 일정에 넣기' : '✓ 선택됨 · 저장할 일정에서 빼기'} variant="secondary"
            onPress={() => setExcluded(ids => ids.includes(event.id) ? ids.filter(id => id !== event.id) : [...ids, event.id])} />}
          </View>
        ))
      )}

      {view.unlinkedInstructions.length > 0 ? (
        <>
          <SectionTitle>{store.guideLinks[planId] ? '일정에 연결한 준비사항' : '어느 일정의 안내인지 확인이 필요해요'}</SectionTitle>
          <InstructionList items={view.unlinkedInstructions} />
        </>
      ) : null}

      {view.contacts.length > 0 ? (
        <>
          <SectionTitle>문의처</SectionTitle>
          <ContactsCard contacts={view.contacts} />
        </>
      ) : null}

      {view.outOfScope && <>
        <Button label="안내문 다시 찍기" onPress={() => router.replace('/upload')} />
        <Button label="일정 직접 입력하기" variant="secondary" onPress={() => router.push({ pathname: '/add', params: { hospital: view.hospital ?? '' } })} />
      </>}
      {view.unlinkedInstructions.length > 0 && <Button label={store.guideLinks[planId] ? "연결할 일정 바꾸기" : "연결할 일정 고르기"} onPress={() => router.push({ pathname: '/guide-link', params: { planId } })} />}
      {saved && (confirming ? (
        <View style={styles.confirm} accessibilityLiveRegion="polite">
          <Text style={styles.confirmText}>이 안내문의 일정을 내 일정에서 뺄까요?</Text>
          <Button
            label="빼기"
            onPress={() => {
              removePlan(view.planId);
              router.navigate('/');
            }}
          />
          <Button label="그대로 두기" variant="outline" onPress={() => setConfirming(false)} />
        </View>
      ) : (
        <Button label="내 일정에서 빼기" variant="outline" onPress={() => setConfirming(true)} />
      ))}
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { gap: 2, paddingHorizontal: 4, paddingBottom: 4 },
  hospital: {
    fontSize: fontSize.title,
    lineHeight: lineHeight.title,
    fontWeight: '700',
    color: colors.text,
  },
  count: { fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.textSub },
  confirm: { gap: 12, padding: 16, borderRadius: 16, backgroundColor: colors.dangerBg },
  confirmText: { fontSize: fontSize.heading, lineHeight: lineHeight.heading, fontWeight: '700', color: colors.danger },
  empty: { fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.text },
});
