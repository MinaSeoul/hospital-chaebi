import { SourceEvidence } from '../../../../features/plan/SourceEvidence';
import { DeleteScheduleButton } from '../../../../features/schedule/DeleteScheduleButton';
import { removeDocumentEvent, useScheduleStore } from '../../../../features/schedule/scheduleStore';
import { LinkedGuides } from '../../../../features/plan/LinkedGuides';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../../../components/AppText';

import { InfoBox, SuccessBanner } from '../../../../components/Blocks';
import { Button } from '../../../../components/Button';
import { AddToPhoneCalendar } from '../../../../features/calendar/AddToPhoneCalendar';
import { draftFromEvent } from '../../../../features/calendar/phoneEventDraft';
import { ShareSchedule } from '../../../../features/share/ShareSchedule';
import { eventShareDraft, withPreparationReadiness } from '../../../../features/share/scheduleShareMessage';
import { useLinkedInstructions } from '../../../../features/share/useLinkedInstructions';
import { ListenButton } from '../../../../components/ListenButton';
import { Screen } from '../../../../components/Screen';
import { useChecklist } from '../../../../features/checklist/checklistStore';
import { useDateEdits } from '../../../../features/plan/planStore';
import { ddayText } from '../../../../features/plan/viewModel';
import { editKey } from '../../../../features/plan/planEdits';
import { DateConfirm } from '../../../../features/plan/DateConfirm';
import { ContactsCard } from '../../../../features/plan/ContactsCard';
import { PlainInstructions } from '../../../../features/plan/PlainInstructions';
import { PendingEventGuides } from '../../../../features/plan/PendingEventGuides';
import { EventHero } from '../../../../features/plan/EventHero';
import { ReminderSettings } from '../../../../features/reminders/ReminderSettings';
import { PlanLoadState } from '../../../../features/plan/PlanLoadState';
import { usePlanView } from '../../../../features/plan/usePlanView';
import { colors, fontSize, lineHeight } from '../../../../theme';

/** 일정 상세, 준비사항, 원문 확인과 공유·달력 연결. */
export default function EventDetailScreen() {
  const { planId, eventId, linked } = useLocalSearchParams<{ planId: string; eventId: string; linked?: string }>();
  const [showLinked, setShowLinked] = useState(linked === '1');
  const { status, plan, view, errorMessage, retry } = usePlanView(planId);
  const { isDone, toggleDone } = useChecklist(planId ?? '', `d:${planId}:${eventId}`,
    view?.linkableInstructions.filter(i => i.originalTargetKeys?.length === 1 && i.originalTargetKeys[0] === `d:${planId}:${eventId}`).map(i => i.id));
  const store = useScheduleStore();
  const registered = !store.mergedEvents.some(m => m.planId === planId && m.eventId === eventId) && store.planIds.includes(planId) && (!store.selections[planId] || store.selections[planId].includes(eventId));
  const edits = useDateEdits();
  const linkedInstructions = useLinkedInstructions(`d:${planId}:${eventId}`);

  // 내용 확인 화면에서 마지막 항목까지 확인하면(확인할 항목 수가 0이 되면) 이 화면에서 완료 알림을 보여 준다.
  const [showChecked, setShowChecked] = useState(false);
  const reviewNow = (() => {
    const e = view?.events.find(x => x.id === eventId);
    return e && view ? e.reviewCount + e.sharedReviewCount + view.contacts.filter(c => c.review.needsReview).length : null;
  })();
  const prevReview = useRef<number | null>(null);
  useEffect(() => {
    if (reviewNow === null) return;
    if (prevReview.current !== null && prevReview.current > 0 && reviewNow === 0) setShowChecked(true);
    prevReview.current = reviewNow;
  }, [reviewNow]);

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
        <InfoBox tone="neutral" icon="event-busy" title="이 일정을 찾을 수 없어요" />
      </Screen>
    );
  }

  const phoneDraft = draftFromEvent(event, view.hospital, view.contacts);
  const important = event.instructions.filter((i) => i.important);
  const openEdit = () => router.push(`/result/${planId}/event/${event.id}/edit`);
  const reviewCount = event.reviewCount + event.sharedReviewCount + view.contacts.filter(contact => contact.review.needsReview).length;
  // 날짜는 아래 ‘날짜 고르기’ 카드에서 바로 정하므로, 날짜 때문에 생긴 확인 필요는 위 ‘내용을 확인할 항목’ 개수에서 뺀다. (같은 일을 두 카드가 묻지 않게)
  // 날짜를 아직 정하지 못했거나 확인이 필요할 때만 보여 준다. 저장하며 이미 정한 날짜는 ‘직접 확인한 날짜예요’로 다시 알리지 않는다.
  // (저장한 뒤 날짜를 바꾸려면 ‘일정 정보 수정’을 쓴다) 아직 저장하지 않은 일정은 확인한 날짜를 바꿀 수 있게 카드를 남긴다.
  const dateConfirmed = edits[editKey(view.planId, event.id)]?.dateKey !== undefined;
  const dateCardShown = !event.dateKey || event.dateReview.needsReview || (dateConfirmed && !registered);
  const boxCount = reviewCount - (dateCardShown && event.dateReview.needsReview ? 1 : 0);
  const openConfirm = () => router.push(`/result/${planId}/event/${eventId}/confirm`);
  const firstTime = event.times.find(t => t.text)?.text;

  return (
    <Screen footer={<>
      <ShareSchedule onRetry={linkedInstructions.canRetry ? () => void linkedInstructions.retry() : undefined}
        draft={withPreparationReadiness(eventShareDraft(event, view.hospital, linkedInstructions.instructions), linkedInstructions)}
        onEdit={openConfirm}
        preview={{
          title: event.title,
          hospital: view.hospital,
          when: event.dateText ? [event.yearText, event.dateText, firstTime].filter(Boolean).join(' ') : null,
          dday: ddayText(event.dateKey, new Date()),
          caution: important[0]?.text ?? null,
        }}
      />
      {registered ? <AddToPhoneCalendar result={phoneDraft} /> : null}
    </>}>
      <Stack.Screen options={{ headerRight: () => <ListenButton onPress={() => router.push(`/result/${planId}/read?scope=event:${event.id}`)} /> }} />
      {showChecked ? <SuccessBanner title="내용 확인을 마쳤어요" message="확인한 값은 이 휴대폰에 저장돼요." onClose={() => setShowChecked(false)} /> : null}
      {showLinked ? <SuccessBanner title="준비사항을 연결했어요" onClose={() => setShowLinked(false)} /> : null}
      <EventHero onEdit={openEdit} event={event} hospital={view.hospital} />

      {boxCount > 0 ? (
        <InfoBox tone="caution" icon="priority-high" title={`내용을 확인할 항목이 ${boxCount}개 있어요`}
          message={'읽은 내용이 정확하지 않을 수 있어요.\n안내문과 비교해 확인해 주세요.'}>
          <Button label="안내문에서 확인하기" icon="fact-check" variant="outline" onPress={openConfirm} />
        </InfoBox>
      ) : null}

      {dateCardShown ? (
        <DateConfirm
          planId={view.planId}
          eventId={event.id}
          needsDate={!event.dateKey}
          confirmed={dateConfirmed}
        />
      ) : null}

      <PlainInstructions plan={plan} items={event.instructions} isDone={isDone} onToggle={toggleDone}
        onReview={openConfirm} sourcePlanId={view.planId}
        commonItems={view.unlinkedInstructions.filter(item => !view.linkableInstructions.some(guide => guide.id === item.id))} />

      <PendingEventGuides view={view} eventId={event.id} />

      <SourceEvidence planId={view.planId} collapsed evidence={[
        ...event.dateEvidence, ...event.times.flatMap(item => item.evidence),
        ...event.details.flatMap(item => item.evidence), ...event.instructions.flatMap(item => item.evidence),
        ...view.contacts.flatMap(item => item.evidence),
      ]} />

      <LinkedGuides scheduleKey={`d:${planId}:${event.id}`} />

      {registered && <ReminderSettings
        storeKey={`d:${planId}:${event.id}`}
        result={phoneDraft}
        route={`/result/${planId}/event/${event.id}`}
      />}

      {view.contacts.length > 0 ? <ContactsCard contacts={view.contacts} onReview={openConfirm} /> : null}

      {registered && <DeleteScheduleButton label="이 일정 삭제하기" title={event.title}
        when={[event.yearText, event.dateText ?? '날짜 미정', firstTime].filter(Boolean).join(' ')}
        onDelete={() => removeDocumentEvent(view.planId, event.id, view.events.map(e => e.id))} />}
    </Screen>
  );
}

const styles = StyleSheet.create({
  body: { fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.text },
});
