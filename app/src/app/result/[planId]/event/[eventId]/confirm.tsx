import { router, Stack, useLocalSearchParams } from 'expo-router';
import { AppText as Text } from '../../../../../components/AppText';
import { Button } from '../../../../../components/Button';
import { Card } from '../../../../../components/Card';
import { PageTitle } from '../../../../../components/PageTitle';
import { Screen } from '../../../../../components/Screen';
import { CandidatePicker } from '../../../../../features/plan/CandidatePicker';
import { ContactsCard } from '../../../../../features/plan/ContactsCard';
import { PlanLoadState } from '../../../../../features/plan/PlanLoadState';
import { usePlanView } from '../../../../../features/plan/usePlanView';
import { typo } from '../../../../../theme';

export default function ConfirmFields() {
  const { planId, eventId } = useLocalSearchParams<{ planId: string; eventId: string }>();
  const { status, view, retry, errorMessage } = usePlanView(planId);
  if (!view) return <PlanLoadState status={status === 'error' ? 'error' : 'loading'} onRetry={retry} errorMessage={errorMessage} />;
  const event = view.events.find(item => item.id === eventId);
  if (!event) return <Screen><Text>일정을 찾을 수 없어요.</Text></Screen>;
  const scheduleFields = [
    { label: '날짜', text: event.dateText, review: event.dateReview, evidence: event.dateEvidence },
    ...event.times, ...event.details,
  ].filter(field => field.review.needsReview || !field.text);
  const instructions = event.instructions.filter(item => item.review.needsReview);
  const fields = [...scheduleFields, ...instructions.map(item => ({ ...item, label: item.categoryLabel }))];
  return <Screen>
    <Stack.Screen options={{ title: '안내문에서 확인하기' }} />
    <PageTitle title={event.title} subtitle="안내문에서 읽은 문장과 비교해 주세요." />
    {fields.map((field, i) => <Card key={i}>
      <Text style={typo.heading}>{field.label} · {field.text ?? '값을 찾지 못했어요'}</Text>
      <Text style={typo.body}>{field.review.message ?? '안내문에서 확인해 주세요.'}</Text>
      {!field.evidence.length && <Text style={typo.body}>확인할 수 있는 원문 문장이 없어요.</Text>}
      {field.evidence.map(e => <Text selectable key={e.id} style={typo.body}>원문 · {e.text}</Text>)}
    </Card>)}
    <CandidatePicker planId={planId} eventId={eventId} groups={event.candidateGroups} />
    {instructions.some(item => item.important) && <Text style={typo.body}>금식·복약 등 중요한 준비는 안내문을 확인하고 병원에 문의해 주세요.</Text>}
    <ContactsCard contacts={view.contacts} />
    {(scheduleFields.length > 0 || !event.dateKey || !event.times.length) && <Button label="날짜·시간·장소 직접 고치기" variant="secondary" onPress={() => router.push(`/result/${planId}/event/${eventId}/edit`)} />}
    <Button label="일정으로 돌아가기" variant="outline" onPress={() => router.back()} />
  </Screen>;
}
