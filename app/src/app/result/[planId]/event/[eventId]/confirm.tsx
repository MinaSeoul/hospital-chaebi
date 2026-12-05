import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { Alert, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../../../../components/AppText';
import { ReviewBadge } from '../../../../../components/Badge';
import { InfoBox, SuccessBanner } from '../../../../../components/Blocks';
import { applyDateEdits, type EventEdit } from '../../../../../features/plan/planEdits';
import { saveContactValue, updateEvent, useDateEdits } from '../../../../../features/plan/planStore';
import { showReminderResult } from '../../../../../features/schedule/editFeedback';
import { Button } from '../../../../../components/Button';
import { TextField } from '../../../../../components/TextField';
import { Screen } from '../../../../../components/Screen';
import type { VisitEvent } from '../../../../../types/visitPlan';
import { skippedTimeIndexes, type ContactView, type EvidenceView, type ReviewInfo } from '../../../../../features/plan/viewModel';
import { SourceEvidence } from '../../../../../features/plan/SourceEvidence';
import { needsInstructionAction } from '../../../../../features/plan/instructionAttention';
import { CandidatePicker } from '../../../../../features/plan/CandidatePicker';
import { FieldEditor, type EditTarget } from '../../../../../features/plan/FieldEditor';
import { dial, firstDialNumber } from '../../../../../features/plan/ContactsCard';
import { PlanLoadState } from '../../../../../features/plan/PlanLoadState';
import { splitTitle } from '../../../../../features/plan/titleParts';
import { tidyText } from '../../../../../features/plan/tidyText';
import { usePlanView } from '../../../../../features/plan/usePlanView';
import { colors, spacing, typo } from '../../../../../theme';

/** 원문·후보를 대조해 값을 확인하거나 수정한다. 금식·복약 문구는 편집하지 않는다. */
export default function ConfirmFields() {
  const { planId, eventId } = useLocalSearchParams<{ planId: string; eventId: string }>();
  const { status, view, plan, retry, errorMessage } = usePlanView(planId);
  const edits = useDateEdits();
  const [done, setDone] = useState<string | null>(null);
  if (!view || !plan) return <PlanLoadState status={status === 'error' ? 'error' : 'loading'} onRetry={retry} errorMessage={errorMessage} />;
  const event = view.events.find(item => item.id === eventId);
  const raw = applyDateEdits(plan, edits).events.find(item => item.event_id === eventId);
  if (!event || !raw) return <Screen><InfoBox tone="neutral" icon="event-busy" title="일정을 찾을 수 없어요" /></Screen>;

  const skippedTimes = skippedTimeIndexes(raw);
  const scheduleFields = ([
    { id: 'date', kind: 'date', label: '날짜', text: event.dateText, review: event.dateReview, evidence: event.dateEvidence },
    ...(event.examName ? [{ ...event.examName, id: 'exam_name', kind: 'detail' as const }] : []),
    // 일정 카드에 이미 보이는 시작 시각과, 값이 빈 다른 시각은 묻지 않는다.
    ...event.times.map((t, index): ReviewField => ({ ...t, id: `time:${index}`, kind: 'time', index }))
      .filter(t => !skippedTimes.has(t.index ?? -1)),
    ...event.details.map((d): ReviewField => ({ ...d, id: d.key, kind: d.key === 'location' ? 'location' : 'detail' })),
  ] as ReviewField[]).filter(field => field.review.needsReview || !field.text)
    // 후보 고르기로 묻는 항목은 아래 후보 카드에서 한 번만 보여 준다.
    .filter(field => !event.candidateGroups.some(group => group.id === field.id));
  const instructionFields = event.instructions.filter(needsInstructionAction)
    .map((item): ReviewField => ({ ...item, id: `instruction:${item.id}`, kind: 'instruction', label: item.categoryLabel }));
  const contacts = view.contacts.filter(contact => contact.review.needsReview);
  const fields = [...scheduleFields, ...instructionFields];
  const phone = firstDialNumber(view.contacts);

  const save = async (patch: EventEdit, message: string) => {
    try {
      const result = await updateEvent(planId, eventId, patch);
      setDone(message);
      showReminderResult(result);
    } catch (error) {
      Alert.alert('저장하지 못했어요', error instanceof Error ? error.message : '다시 시도해 주세요.');
    }
  };

  // 확인할 항목이 하나도 남지 않으면 이 화면에서 멈추지 않고 일정 상세로 돌아간다. 완료 알림은 상세 화면이 보여 준다.
  const allDone = fields.length === 0 && contacts.length === 0 && event.candidateGroups.length === 0;

  return <Screen footer={<>
    {phone ? <Button label={`병원에 전화하기 (${phone.value})`} icon="call" size="large" variant="secondary" onPress={() => void dial(phone.number)} /> : null}
    <Button label="나중에 확인할게요" variant="link" onPress={() => router.back()} />
  </>}>
    <Stack.Screen options={{ title: '내용 확인' }} />
    {done ? <SuccessBanner title={done} onClose={() => setDone(null)} /> : null}
    {allDone ? <LeaveWhenDone planId={planId} eventId={eventId} /> : null}
    {contacts.map(contact => (
      <View key={contact.key} style={styles.field}>
        <Text style={styles.eyebrow}>문의처 · {contact.label}</Text>
        <View style={styles.valueRow}>
          <Text selectable style={styles.value}>{contact.value || '값을 찾지 못했어요'}</Text>
          <BadgeSlot height={typo.display.lineHeight} />
        </View>
        <InfoBox tone="caution" icon="info-outline" title="확인이 필요한 이유" message={contact.review.message ?? '안내문에서 확인해 주세요.'} />
        <SourceEvidence evidence={contact.evidence} planId={planId} />
        <ContactActions contact={contact} planId={planId} onDone={setDone} />
      </View>
    ))}
    {fields.map((field) => (
      <View key={field.id} style={styles.field}>
        <Text style={styles.eyebrow}>{splitTitle(event.title).main} · {field.label}</Text>
        <View style={styles.valueRow}>
          {/* 날짜·시간 같은 짧은 값은 크게, 준비사항 문장은 읽기 편한 크기로 원문 그대로 둔다 */}
          <Text style={[styles.value, field.kind === 'instruction' && styles.valueSentence, !field.text && styles.valueMissing]}>
            {!field.text ? '값을 찾지 못했어요' : field.id === 'exam_name' ? splitTitle(tidyText(field.text)).main : tidyText(field.text)}
          </Text>
          <BadgeSlot height={!field.text ? typo.headline.lineHeight : field.kind === 'instruction' ? typo.title.lineHeight : typo.display.lineHeight} />
        </View>
        {field.id === 'exam_name' && field.text && splitTitle(tidyText(field.text)).extra ? (
          <Text style={styles.valueExtra}>{splitTitle(tidyText(field.text)).extra}</Text>
        ) : null}
        <InfoBox tone="caution" icon="info-outline" title="확인이 필요한 이유" message={field.review.message ?? '안내문에서 확인해 주세요.'} />
        <SourceEvidence evidence={field.evidence} planId={planId} />
        <FieldActions key={`${field.id}:${field.text}`} field={field} event={raw} onSave={save} />
      </View>
    ))}
    <CandidatePicker planId={planId} eventId={eventId} groups={event.candidateGroups} event={raw}
      onSaved={setDone}
      renderSource={(evidence) => <SourceEvidence evidence={evidence} planId={planId} />} />
  </Screen>;
}

function LeaveWhenDone({ planId, eventId }: { planId: string; eventId: string }) {
  useEffect(() => {
    if (router.canGoBack()) router.back();
    else router.replace(`/result/${planId}/event/${eventId}`);
  }, [planId, eventId]);
  return null;
}

/** ‘내용 확인’ 표시를 값의 첫 줄 높이에 맞춰 세로 가운데에 둔다. (Badge는 기본이 위쪽 정렬이라 큰 글자 옆에서 떠 보인다) */
function BadgeSlot({ height }: { height: number }) {
  return <View style={{ height, justifyContent: 'center' }}><ReviewBadge /></View>;
}

function ContactActions({ contact, planId, onDone }: {
  contact: ContactView; planId: string; onDone: (message: string) => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const save = async (value: string) => {
    if (busy || !value.trim()) return;
    setBusy(true);
    try {
      await saveContactValue(planId, contact.key, value);
      onDone(`${contact.label} 확인했어요`);
    } catch {
      Alert.alert('문의처를 저장하지 못했어요', '다시 시도해 주세요.');
    } finally {
      setBusy(false);
    }
  };
  return <View style={styles.actions}>
    {draft === null ? <>
      {contact.value.trim() ? <Button label="원문과 같아요" icon="check" size="large" disabled={busy}
        onPress={() => void save(contact.value)} /> : null}
      <Button label={contact.value ? '직접 고치기' : '직접 입력하기'} icon="edit" variant="secondary"
        disabled={busy} onPress={() => setDraft(contact.value)} />
    </> : <>
      <TextField label={contact.label} value={draft} onChangeText={setDraft} required />
      <Button label="이 값으로 저장하기" icon="save" size="large" disabled={busy || !draft.trim()}
        onPress={() => void save(draft)} />
      <Button label="취소" variant="link" disabled={busy} onPress={() => setDraft(null)} />
    </>}
  </View>;
}

type ReviewField = {
  /** 확인 기록에 쓰는 이름: date · time:0 · location · department · instruction:<id> */
  id: string;
  kind: 'date' | 'time' | 'location' | 'detail' | 'instruction';
  label: string;
  text: string | null;
  review: ReviewInfo;
  evidence: EvidenceView[];
  index?: number;
  important?: boolean;
};

/**
 * 항목 아래의 행동. 값이 있으면 ‘원문과 같아요’와 ‘직접 고치기’, 값이 없으면 ‘직접 입력하기’.
 * 고치기를 누르면 그 자리에 입력 칸이 열리고, 저장하면 ‘내가 고친 값’으로 남는다(원문은 따로 보존).
 */
function FieldActions({ field, event, onSave }: {
  field: ReviewField;
  event: VisitEvent;
  onSave: (patch: EventEdit, message: string) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const run = async (patch: EventEdit, message: string) => {
    if (busy) return;
    setBusy(true);
    await onSave(patch, message);
    setBusy(false);
  };
  const confirm = () => void run({ confirmed: [field.id] }, `${field.label} 확인했어요`);

  // 금식·약·주의사항은 앱에서 고치지 않는다. 원문과 다르면 병원에 확인하게 한다.
  if (field.kind === 'instruction' && field.important) {
    return <View style={styles.actions}>
      <Button label="원문과 같아요" icon="check" size="large" disabled={busy} onPress={confirm} />
      <Text style={styles.photoNote}>금식·약 안내는 앱에서 바꾸지 않아요. 원문과 다르면 병원에 꼭 확인해 주세요.</Text>
    </View>;
  }

  const time = field.kind === 'time' ? event.times[field.index ?? 0] : null;
  const target: EditTarget = field.kind === 'instruction' ? { kind: 'instruction', id: field.id.slice('instruction:'.length) }
    : field.kind === 'date' ? { kind: 'date' }
    : field.kind === 'time' ? { kind: 'time', index: field.index ?? 0, end: time?.end ?? null }
      : field.kind === 'location' ? { kind: 'location' }
        : { kind: 'detail', key: field.id as 'department' | 'exam_name' };
  const initial = target.kind === 'instruction' ? tidyText(field.text ?? '')
    : target.kind === 'date' ? event.fields.date?.value ?? null
    : target.kind === 'time' ? time?.start ?? null
      : target.kind === 'location' ? event.fields.location?.value ?? ''
        : event.fields[target.key]?.value ?? '';

  if (editing) {
    return <FieldEditor target={target} label={field.label} initial={initial} busy={busy}
      onSubmit={patch => void run(patch, `${field.label} 고쳤어요`)} onCancel={() => setEditing(false)} />;
  }
  return <View style={styles.actions}>
    {field.text ? <Button label="원문과 같아요" icon="check" size="large" disabled={busy} onPress={confirm} /> : null}
    <Button label={field.text ? '직접 고치기' : '직접 입력하기'} icon="edit" size="large" variant={field.text ? 'secondary' : 'primary'}
      disabled={busy} onPress={() => setEditing(true)} />
  </View>;
}

const styles = StyleSheet.create({
  field: { gap: spacing.sm },
  eyebrow: { paddingHorizontal: 4, fontSize: typo.body.fontSize, fontWeight: '600', color: colors.textSub },
  valueRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-start', gap: spacing.sm, paddingHorizontal: 4 },
  value: { flexShrink: 1, ...typo.display, color: colors.text },
  valueExtra: { marginTop: -spacing.xs, paddingHorizontal: 4, fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  valueSentence: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight },
  valueMissing: { color: colors.caution, ...typo.headline },
  photoNote: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  actions: { gap: spacing.xs },
});
