import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Alert, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../../../../components/AppText';
import { ReviewBadge } from '../../../../../components/Badge';
import { IconRow, InfoBox, SuccessBanner } from '../../../../../components/Blocks';
import { applyDateEdits, type EventEdit } from '../../../../../features/plan/planEdits';
import { saveContactValue, updateEvent, useDateEdits } from '../../../../../features/plan/planStore';
import { showReminderResult } from '../../../../../features/schedule/editFeedback';
import { Button } from '../../../../../components/Button';
import { Icon } from '../../../../../components/Icon';
import { TextField } from '../../../../../components/TextField';
import { Screen } from '../../../../../components/Screen';
import { daysLeft, encodeBoxes, photoIndexFor, type GuidePhotoEntry } from '../../../../../features/archive/guidePhotoRules';
import type { DocumentPage, VisitEvent } from '../../../../../types/visitPlan';
import type { ContactView, EvidenceView, ReviewInfo } from '../../../../../features/plan/viewModel';
import { useGuidePhotos } from '../../../../../features/archive/guidePhotos';
import { CandidatePicker } from '../../../../../features/plan/CandidatePicker';
import { FieldEditor, type EditTarget } from '../../../../../features/plan/FieldEditor';
import { dial, firstDialNumber } from '../../../../../features/plan/ContactsCard';
import { PlanLoadState } from '../../../../../features/plan/PlanLoadState';
import { evidenceLines } from '../../../../../features/plan/evidenceLines';
import { splitTitle } from '../../../../../features/plan/titleParts';
import { usePlanView } from '../../../../../features/plan/usePlanView';
import { colors, radius, shadow, spacing, typo } from '../../../../../theme';

/**
 * 확인 필요 해결 (시안 ui_13_1, ui_13_3, ui_13_5).
 * 항목마다: ‘일정 · 항목’ → 현재 값(크게, ?) + 확인 필요 → 확인 이유 상자 → 인식된 원문 기록.
 * 후보가 여럿이면 후보 중에서 고른다. 원문 기록 아래에 ‘원문 사진 보기’를 두어, 이 휴대폰에 30일 동안 남긴
 * 가린 사진을 열 수 있게 한다. 사진이 없으면(기간이 지났거나 예전 결과) 원문 문장만 보여 준다.
 * 항목마다 ‘원문과 같아요’(값은 그대로, 확인 필요만 없앰)와 ‘고치기’(그 자리에서 입력)를 둔다.
 * 준비사항은 원문 문구를 바꾸지 않고 확인만 한다(금식·약 안내는 앱에서 바꾸지 않는다).
 * 아래: 병원에 전화하기(번호가 있을 때) · 나중에 확인할게요
 */
export default function ConfirmFields() {
  const { planId, eventId } = useLocalSearchParams<{ planId: string; eventId: string }>();
  const { status, view, plan, retry, errorMessage } = usePlanView(planId);
  const photos = useGuidePhotos()[planId ?? ''];
  const edits = useDateEdits();
  const [done, setDone] = useState<string | null>(null);
  if (!view || !plan) return <PlanLoadState status={status === 'error' ? 'error' : 'loading'} onRetry={retry} errorMessage={errorMessage} />;
  const event = view.events.find(item => item.id === eventId);
  const raw = applyDateEdits(plan, edits).events.find(item => item.event_id === eventId);
  if (!event || !raw) return <Screen><InfoBox tone="neutral" icon="event-busy" title="일정을 찾을 수 없어요" /></Screen>;

  const scheduleFields = ([
    { id: 'date', kind: 'date', label: '날짜', text: event.dateText, review: event.dateReview, evidence: event.dateEvidence },
    ...event.times.map((t, index): ReviewField => ({ ...t, id: `time:${index}`, kind: 'time', index })),
    ...event.details.map((d): ReviewField => ({ ...d, id: d.key, kind: d.key === 'location' ? 'location' : 'detail' })),
    ...(event.examName ? [{ ...event.examName, id: 'exam_name', kind: 'detail' } as ReviewField] : []),
  ] as ReviewField[]).filter(field => field.review.needsReview || !field.text)
    // 후보 고르기로 묻는 항목은 아래 후보 카드에서 한 번만 보여 준다.
    .filter(field => !event.candidateGroups.some(group => group.id === field.id));
  const instructionFields = event.instructions.filter(item => item.review.needsReview)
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

  return <Screen footer={<>
    {phone ? <Button label={`병원에 전화하기 (${phone.value})`} icon="call" size="large" variant="secondary" onPress={() => void dial(phone.number)} /> : null}
    <Button label="나중에 확인할게요" variant="link" onPress={() => router.back()} />
  </>}>
    <Stack.Screen options={{ title: '내용 확인' }} />
    {done ? <SuccessBanner title={done} onClose={() => setDone(null)} /> : null}
    {fields.length === 0 && contacts.length === 0 && event.candidateGroups.length === 0 ? (
      <InfoBox tone="success" icon="check-circle" title="확인이 필요한 내용이 없어요" message="확인한 값은 일정 상세에 ‘내가 확인함’으로 남아요." />
    ) : null}
    {contacts.map(contact => (
      <View key={contact.key} style={styles.field}>
        <Text style={styles.eyebrow}>문의처 · {contact.label}</Text>
        <View style={styles.valueRow}>
          <Text selectable style={styles.value}>{contact.value || '값을 찾지 못했어요'}</Text>
          <ReviewBadge />
        </View>
        <InfoBox tone="caution" icon="info-outline" message={contact.review.message ?? '안내문에서 확인해 주세요.'} />
        <SourceCard evidence={contact.evidence} planId={planId} photos={photos} pages={plan.document.pages} />
        <ContactActions contact={contact} planId={planId} onDone={setDone} />
      </View>
    ))}
    {fields.map((field) => (
      <View key={field.id} style={styles.field}>
        <Text style={styles.eyebrow}>{splitTitle(event.title).main} · {field.label}</Text>
        <View style={styles.valueRow}>
          {/* 날짜·시간 같은 짧은 값은 크게, 준비사항 문장은 읽기 편한 크기로 원문 그대로 둔다 */}
          <Text style={[styles.value, field.kind === 'instruction' && styles.valueSentence, !field.text && styles.valueMissing]}>
            {!field.text ? '값을 찾지 못했어요' : field.id === 'exam_name' ? splitTitle(field.text).main : field.text}
          </Text>
          <ReviewBadge />
        </View>
        {field.id === 'exam_name' && field.text && splitTitle(field.text).extra ? (
          <Text style={styles.valueExtra}>{splitTitle(field.text).extra}</Text>
        ) : null}
        <InfoBox tone="caution" icon="info-outline" message={field.review.message ?? '안내문에서 확인해 주세요.'} />
        <SourceCard evidence={field.evidence} planId={planId} photos={photos} pages={plan.document.pages} />
        <FieldActions key={`${field.id}:${field.text}`} field={field} event={raw} onSave={save} />
      </View>
    ))}
    <CandidatePicker planId={planId} eventId={eventId} groups={event.candidateGroups} event={raw}
      onSaved={setDone}
      renderSource={(evidence) => <SourceCard evidence={evidence} planId={planId} photos={photos} pages={plan.document.pages} />} />
  </Screen>;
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

  if (field.kind === 'instruction') {
    return <View style={styles.actions}>
      <Button label="원문과 같아요" icon="check" size="large" disabled={busy} onPress={confirm} />
      <Text style={styles.photoNote}>
        {field.important ? '금식·약 안내는 앱에서 바꾸지 않아요. 원문과 다르면 병원에 꼭 확인해 주세요.'
          : '준비사항 문구는 원문 그대로 보여 드려요. 원문과 다르면 병원에 확인해 주세요.'}
      </Text>
    </View>;
  }

  const time = field.kind === 'time' ? event.times[field.index ?? 0] : null;
  const target: EditTarget = field.kind === 'date' ? { kind: 'date' }
    : field.kind === 'time' ? { kind: 'time', index: field.index ?? 0, end: time?.end ?? null }
      : field.kind === 'location' ? { kind: 'location' }
        : { kind: 'detail', key: field.id as 'department' | 'exam_name' };
  const initial = target.kind === 'date' ? event.fields.date?.value ?? null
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

/** 인식된 원문 기록 + 원문 사진(30일 보관)으로 가는 버튼 */
function SourceCard({ evidence, planId, photos, pages }: {
  evidence: readonly EvidenceView[];
  planId: string;
  photos?: GuidePhotoEntry;
  pages: readonly DocumentPage[];
}) {
  const left = photos ? daysLeft(photos, Date.now()) : 0;
  return <View style={styles.source}>
    <View style={styles.sourceHead}>
      <Icon name="description" size={22} color={colors.text} />
      <Text style={styles.sourceTitle}>인식된 원문 기록</Text>
    </View>
    {evidence.length ? evidenceLines(evidence).map(line => (
      <IconRow key={line.key} icon="history-edu" tone="default">{line.text}</IconRow>
    )) : <Text style={styles.sourceEmpty}>확인할 수 있는 원문 문장이 없어요.</Text>}
    {photos ? <>
      <SourcePhotoButton planId={planId} photos={photos} pages={pages} evidence={evidence} />
      <Text style={styles.photoNote}>{left ? `${left}일 뒤` : '오늘'} 사진이 자동으로 지워져요.</Text>
    </> : null}
  </View>;
}

/**
 * 이 값을 읽은 장이 보관한 사진 중 몇 번째인지 찾아 그 장으로 바로 연다. 장을 모르면 첫 장부터 연다.
 * 같은 장에서 읽은 문장들의 위치(bbox)를 함께 넘겨 사진 위에 테두리를 그린다.
 */
function SourcePhotoButton({ planId, photos, pages, evidence }: {
  planId: string;
  photos: GuidePhotoEntry;
  pages: readonly DocumentPage[];
  evidence: readonly EvidenceView[];
}) {
  const page = evidence.map(e => e.page).find((p): p is number => p !== null) ?? null;
  const index = page !== null ? photoIndexFor(photos, pages, page) : null;
  const boxes = index !== null ? encodeBoxes(evidence.filter(e => e.page === page).map(e => e.bbox)) : '';
  const params = index === null ? { planId } : boxes ? { planId, page: String(index + 1), boxes } : { planId, page: String(index + 1) };
  return <Button label={index !== null ? `원문 ${index + 1}번 사진 보기` : `원문 사진 보기 (${photos.files.length}장)`}
    icon="image" variant="outline"
    onPress={() => router.push({ pathname: '/guide-photos/[planId]', params })} />;
}

const styles = StyleSheet.create({
  field: { gap: spacing.sm },
  eyebrow: { paddingHorizontal: 4, fontSize: typo.body.fontSize, fontWeight: '600', color: colors.textSub },
  valueRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm, paddingHorizontal: 4 },
  value: { flexShrink: 1, fontSize: 30, lineHeight: 40, fontWeight: '700', color: colors.text },
  valueExtra: { marginTop: -spacing.xs, paddingHorizontal: 4, fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  valueSentence: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight },
  valueMissing: { color: colors.caution, fontSize: 24, lineHeight: 34 },
  source: { gap: spacing.sm, padding: spacing.md, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  sourceHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  sourceTitle: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.text },
  photoNote: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  actions: { gap: spacing.xs },
  sourceEmpty: { padding: spacing.sm, borderRadius: radius.button, backgroundColor: colors.surface, fontSize: typo.body.fontSize, color: colors.textSub },
});
