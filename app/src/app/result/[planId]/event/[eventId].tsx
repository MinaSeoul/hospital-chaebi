import { useScheduleStore } from '../../../../features/schedule/scheduleStore';
import { LinkedGuides } from '../../../../features/plan/LinkedGuides';
import { router, useLocalSearchParams } from 'expo-router';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../../../components/AppText';

import { Button } from '../../../../components/Button';
import { Card } from '../../../../components/Card';
import { AddToPhoneCalendar } from '../../../../features/calendar/AddToPhoneCalendar';
import { draftFromEvent } from '../../../../features/calendar/phoneEventDraft';
import { ShareSchedule } from '../../../../features/share/ShareSchedule';
import { eventShareDraft } from '../../../../features/share/scheduleShareMessage';
import { PlanReader } from '../../../../features/plan/PlanReader';
import { Notice } from '../../../../components/Notice';
import { Screen } from '../../../../components/Screen';
import { SectionTitle } from '../../../../components/SectionTitle';
import { useChecklist } from '../../../../features/checklist/checklistStore';
import { useDateEdits } from '../../../../features/plan/planStore';
import { toPlanView } from '../../../../features/plan/viewModel';
import { editKey } from '../../../../features/plan/planEdits';
import { DateConfirm } from '../../../../features/plan/DateConfirm';
import { ContactsCard } from '../../../../features/plan/ContactsCard';
import { EventHero } from '../../../../features/plan/EventHero';
import { ReminderSettings } from '../../../../features/reminders/ReminderSettings';
import { InstructionList } from '../../../../features/plan/InstructionList';
import { PlanLoadState } from '../../../../features/plan/PlanLoadState';
import { usePlanView } from '../../../../features/plan/usePlanView';
import { colors, fontSize, lineHeight } from '../../../../theme';

/**
 * 상세 안내 화면: 일정 한 건의 핵심 정보와 준비사항 체크리스트.
 * 꼭 지켜야 하는 안내(금식·복약·주의사항)를 먼저 보여 주고, 나머지는 그 아래에 둔다.
 */
export default function EventDetailScreen() {
  const { planId, eventId } = useLocalSearchParams<{ planId: string; eventId: string }>();
  const { status, plan, view, errorMessage, retry } = usePlanView(planId);
  const { isDone, toggleDone } = useChecklist(planId ?? '');
  const store = useScheduleStore();
  const registered = !store.mergedEvents.some(m => m.planId === planId && m.eventId === eventId) && store.planIds.includes(planId) && (!store.selections[planId] || store.selections[planId].includes(eventId));
  const edits = useDateEdits();

  if (status !== 'ready' || !view) {
    return (
      <PlanLoadState
        status={status === 'error' ? 'error' : 'loading'}
        errorMessage={errorMessage}
        onRetry={retry}
      />
    );
  }

  const event = view.events.find((e) => e.id === eventId);
  if (!event) {
    return (
      <Screen>
        <Card>
          <Text style={styles.body}>이 일정을 찾을 수 없어요.</Text>
        </Card>
      </Screen>
    );
  }

  const original = plan && edits[editKey(view.planId, event.id)] ? toPlanView(plan).events.find(e => e.id === event.id) : null;
  const phoneDraft = draftFromEvent(event, view.hospital, view.contacts);
  const important = event.instructions.filter((i) => i.important);
  const normal = event.instructions.filter((i) => !i.important);
  const doneCount = event.instructions.filter((i) => isDone(i.id)).length;

  return (
    <Screen footer={registered && <AddToPhoneCalendar result={phoneDraft} />}>
      <EventHero event={event} hospital={view.hospital} />
      <PlanReader view={view} scope={`event:${event.id}`} inline />

      {event.reviewCount > 0 && <Button label="확인 필요 · 안내문에서 확인하기" variant="secondary"
        onPress={() => router.push(`/result/${planId}/event/${eventId}/confirm`)} />}

      {!event.dateKey || event.dateReview.needsReview || edits[editKey(view.planId, event.id)]?.dateKey !== undefined ? (
        <DateConfirm
          planId={view.planId}
          eventId={event.id}
          currentKey={event.dateKey}
          evidenceText={event.dateEvidence.map((d) => d.text).join(' ')}
          needsDate={!event.dateKey}
          confirmed={edits[editKey(view.planId, event.id)]?.dateKey !== undefined}
        />
      ) : null}

      {event.reviewCount > 0 ? (
        <Notice
          title={`확인이 필요한 내용이 ${event.reviewCount}개 있어요`}
          message="표시된 항목은 원문을 확인하거나 병원에 문의해 주세요."
        />
      ) : null}

      <View style={styles.sectionHead}>
        <SectionTitle>준비사항</SectionTitle>
        {event.instructions.length > 0 ? (
          <Text style={styles.progress} accessibilityLiveRegion="polite">
            {doneCount}/{event.instructions.length} 확인
          </Text>
        ) : null}
      </View>

      {event.instructions.length === 0 ? (
        <Card>
          <Text style={styles.body}>이 일정에 연결된 준비사항이 없어요.</Text>
        </Card>
      ) : (
        <>
          {important.length > 0 ? (
            <>
              <Text style={styles.group}>꼭 지켜 주세요</Text>
              <InstructionList items={important} isDone={isDone} onToggle={toggleDone} />
            </>
          ) : null}
          {normal.length > 0 ? (
            <>
              <Text style={styles.group}>미리 챙겨 주세요</Text>
              <InstructionList items={normal} isDone={isDone} onToggle={toggleDone} />
            </>
          ) : null}
        </>
      )}

      <LinkedGuides scheduleKey={`d:${planId}:${event.id}`} />
      <ShareSchedule
        draft={eventShareDraft(event, view.hospital)}
        onEdit={() => router.push(`/result/${planId}/event/${event.id}/confirm`)}
      />
      <Button label="일정 수정" variant="outline" size="large"
        onPress={() => router.push(`/result/${planId}/event/${event.id}/edit`)} />
      {original && <Card>
        <Text style={styles.group}>내가 확인하거나 고친 값이에요</Text>
        <Text style={styles.body}>원래 읽은 값 · {[original.dateText ?? '날짜 없음',
          ...original.times.map(t => [t.label, t.text ?? '시간 없음'].join(' ')),
          ...original.details.filter(d => d.label === '장소').map(d => d.text)].filter(Boolean).join(' · ')}</Text>
      </Card>}

      {registered && <ReminderSettings
        storeKey={`d:${planId}:${event.id}`}
        result={phoneDraft}
        route={`/result/${planId}/event/${event.id}`}
      />}

      {view.contacts.length > 0 ? (
        <>
          <SectionTitle>문의처</SectionTitle>
          <ContactsCard contacts={view.contacts} />
        </>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  body: { fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.text },
  sectionHead: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between' },
  progress: {
    marginTop: 12,
    paddingHorizontal: 4,
    fontSize: fontSize.body,
    lineHeight: lineHeight.body,
    fontWeight: '600',
    color: colors.textSub,
  },
  group: {
    paddingHorizontal: 4,
    fontSize: fontSize.body,
    lineHeight: lineHeight.body,
    fontWeight: '700',
    color: colors.textSub,
  },
});
