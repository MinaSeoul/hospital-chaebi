import { router, Stack, useLocalSearchParams } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';

import { Button } from '../../../../components/Button';
import { Card } from '../../../../components/Card';
import { AddToPhoneCalendar } from '../../../../features/calendar/AddToPhoneCalendar';
import { draftFromEvent } from '../../../../features/calendar/phoneEventDraft';
import { ShareSchedule } from '../../../../features/share/ShareSchedule';
import { eventShareDraft } from '../../../../features/share/scheduleShareMessage';
import { ListenButton } from '../../../../components/ListenButton';
import { Notice } from '../../../../components/Notice';
import { Screen } from '../../../../components/Screen';
import { SectionTitle } from '../../../../components/SectionTitle';
import { useChecklist } from '../../../../features/checklist/checklistStore';
import { useDateEdits } from '../../../../features/plan/planStore';
import { editKey } from '../../../../features/plan/planEdits';
import { CandidatePicker } from '../../../../features/plan/CandidatePicker';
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
  const { status, view, errorMessage, retry } = usePlanView(planId);
  const { isDone, toggleDone } = useChecklist(planId ?? '');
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

  const phoneDraft = draftFromEvent(event, view.hospital, view.contacts);
  const important = event.instructions.filter((i) => i.important);
  const normal = event.instructions.filter((i) => !i.important);
  const doneCount = event.instructions.filter((i) => isDone(i.id)).length;

  return (
    <Screen footer={<AddToPhoneCalendar result={phoneDraft} />}>
      <Stack.Screen
        options={{
          headerRight: () => (
            <ListenButton onPress={() => router.push(`/result/${planId}/read?scope=event:${event.id}`)} />
          ),
        }}
      />
      <EventHero event={event} hospital={view.hospital} />

      {event.candidateGroups.length > 0 ? (
        <CandidatePicker planId={view.planId} eventId={event.id} groups={event.candidateGroups} />
      ) : null}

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

      <ShareSchedule
        draft={eventShareDraft(event, view.hospital)}
        onEdit={() => router.push(`/result/${planId}/event/${event.id}/edit`)}
      />
      <Button label="일정 수정" variant="outline" size="large"
        onPress={() => router.push(`/result/${planId}/event/${event.id}/edit`)} />
      {edits[editKey(view.planId, event.id)] ? (
        <Text style={styles.body}>직접 수정한 일정이에요. 원문 보기에는 처음 받은 안내가 표시돼요.</Text>
      ) : null}

      <ReminderSettings
        storeKey={`d:${planId}:${event.id}`}
        result={phoneDraft}
        route={`/result/${planId}/event/${event.id}`}
      />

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
