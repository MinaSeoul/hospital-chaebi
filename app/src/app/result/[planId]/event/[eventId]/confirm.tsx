import { router, Stack, useLocalSearchParams } from 'expo-router';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../../../../components/AppText';
import { ReviewBadge } from '../../../../../components/Badge';
import { IconRow, InfoBox } from '../../../../../components/Blocks';
import { Button } from '../../../../../components/Button';
import { Icon } from '../../../../../components/Icon';
import { Screen } from '../../../../../components/Screen';
import { CandidatePicker } from '../../../../../features/plan/CandidatePicker';
import { dial, firstDialNumber } from '../../../../../features/plan/ContactsCard';
import { PlanLoadState } from '../../../../../features/plan/PlanLoadState';
import { usePlanView } from '../../../../../features/plan/usePlanView';
import { colors, radius, shadow, spacing, typo } from '../../../../../theme';

/**
 * 확인 필요 해결 (시안 ui_13_1, ui_13_3, ui_13_5).
 * 항목마다: ‘일정 · 항목’ → 현재 값(크게, ?) + 확인 필요 → 확인 이유 상자 → 인식된 원문 기록.
 * 후보가 여럿이면 후보 중에서 고른다. 원문 사진은 아직 불러올 수 없어 원문 문장으로 대신 보여 준다.
 * 행동: 이 값으로 확인했어요(후보) · 직접 고치기 · 병원에 전화하기(번호가 있을 때) · 나중에 확인할게요
 */
export default function ConfirmFields() {
  const { planId, eventId } = useLocalSearchParams<{ planId: string; eventId: string }>();
  const { status, view, retry, errorMessage } = usePlanView(planId);
  if (!view) return <PlanLoadState status={status === 'error' ? 'error' : 'loading'} onRetry={retry} errorMessage={errorMessage} />;
  const event = view.events.find(item => item.id === eventId);
  if (!event) return <Screen><InfoBox tone="neutral" icon="event-busy" title="일정을 찾을 수 없어요" /></Screen>;
  const scheduleFields = [
    { label: '날짜', text: event.dateText, review: event.dateReview, evidence: event.dateEvidence },
    ...event.times, ...event.details,
  ].filter(field => field.review.needsReview || !field.text);
  const instructions = event.instructions.filter(item => item.review.needsReview);
  const fields = [...scheduleFields, ...instructions.map(item => ({ ...item, label: item.categoryLabel }))];
  const phone = firstDialNumber(view.contacts);
  const canEdit = scheduleFields.length > 0 || !event.dateKey || !event.times.length;

  return <Screen footer={<>
    {canEdit ? <Button label="직접 고치기" icon="edit" size="large" variant={event.candidateGroups.length ? 'secondary' : 'primary'}
      onPress={() => router.push(`/result/${planId}/event/${eventId}/edit`)} /> : null}
    {phone ? <Button label={`병원에 전화하기 (${phone.value})`} icon="call" size="large" variant="secondary" onPress={() => void dial(phone.number)} /> : null}
    <Button label="나중에 확인할게요" variant="link" onPress={() => router.back()} />
  </>}>
    <Stack.Screen options={{ title: '내용 확인' }} />
    {fields.length === 0 && event.candidateGroups.length === 0 ? (
      <InfoBox tone="success" icon="check-circle" title="확인이 필요한 내용이 없어요" message="안내문에서 읽은 값을 그대로 쓰고 있어요." />
    ) : null}
    {fields.map((field, i) => (
      <View key={i} style={styles.field}>
        <Text style={styles.eyebrow}>{event.title} · {field.label}</Text>
        <View style={styles.valueRow}>
          <Text style={[styles.value, !field.text && styles.valueMissing]}>{field.text ? `${field.text}?` : '값을 찾지 못했어요'}</Text>
          <ReviewBadge />
        </View>
        <InfoBox tone="caution" icon="info-outline" message={field.review.message ?? '안내문에서 확인해 주세요.'} />
        <View style={styles.source}>
          <View style={styles.sourceHead}>
            <Icon name="description" size={22} color={colors.text} />
            <Text style={styles.sourceTitle}>인식된 원문 기록</Text>
          </View>
          {field.evidence.length ? field.evidence.map(e => (
            <IconRow key={e.id} icon="history-edu" tone="default">{e.text}</IconRow>
          )) : <Text style={styles.sourceEmpty}>확인할 수 있는 원문 문장이 없어요.</Text>}
        </View>
      </View>
    ))}
    <CandidatePicker planId={planId} eventId={eventId} groups={event.candidateGroups} />
    {instructions.some(item => item.important) ? (
      <InfoBox tone="caution" icon="warning" title="금식·약 안내는 앱에서 바꾸지 않아요" message="병원에 꼭 확인해 주세요." />
    ) : null}
  </Screen>;
}

const styles = StyleSheet.create({
  field: { gap: spacing.sm },
  eyebrow: { paddingHorizontal: 4, fontSize: typo.body.fontSize, fontWeight: '600', color: colors.textSub },
  valueRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm, paddingHorizontal: 4 },
  value: { flexShrink: 1, fontSize: 30, lineHeight: 40, fontWeight: '700', color: colors.text },
  valueMissing: { color: colors.caution, fontSize: 24, lineHeight: 34 },
  source: { gap: spacing.sm, padding: spacing.md, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  sourceHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  sourceTitle: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.text },
  sourceEmpty: { padding: spacing.sm, borderRadius: radius.button, backgroundColor: colors.surface, fontSize: typo.body.fontSize, color: colors.textSub },
});
