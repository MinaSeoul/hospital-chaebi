import { useState } from 'react';
import { StyleSheet, TextInput, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { Button } from '../../components/Button';
import { ScheduleDateField } from '../../components/ScheduleDateField';
import { TimePicker } from '../../components/TimePicker';
import { colors, MAX_FONT_SCALE, radius, spacing, typo } from '../../theme';
import { MAX_INSTRUCTION_TEXT, type EventEdit } from './planEdits';

/** 고칠 항목. 저장할 곳에 따라 고른다 */
export type EditTarget =
  | { kind: 'date' }
  | { kind: 'time'; index: number; end: string | null }
  | { kind: 'location' }
  | { kind: 'detail'; key: 'department' | 'exam_name' }
  | { kind: 'instruction'; id: string };

/** 입력한 값을 일정 수정 기록으로 바꾼다. 날짜가 비어 있으면 저장하지 않는다(null). */
export function patchForEdit(target: EditTarget, value: string | null): EventEdit | null {
  const text = typeof value === 'string' ? value.trim() || null : null;
  if (target.kind === 'date') return text ? { dateKey: text } : null;
  if (target.kind === 'time') return { times: [{ index: target.index, start: text, end: target.end }] };
  if (target.kind === 'location') return { location: text };
  if (target.kind === 'instruction') return text ? { instructionTexts: { [target.id]: text } } : null;
  return { details: { [target.key]: text } };
}

/**
 * 그 자리에서 값을 고치는 입력 칸 (내용 확인 화면 공용).
 * 날짜는 달력, 시간은 오전·오후 선택, 그 밖은 글자 입력. 고친 값은 원문과 따로 보관한다.
 */
export function FieldEditor({ target, label, initial, busy, onSubmit, onCancel }: {
  target: EditTarget;
  label: string;
  initial: string | null;
  busy: boolean;
  onSubmit: (patch: EventEdit) => void;
  onCancel: () => void;
}) {
  const [draft, setDraft] = useState<string | null>(initial);
  const patch = patchForEdit(target, draft);
  return (
    <View style={styles.editor}>
      <Text style={styles.title}>{label} 직접 고치기</Text>
      {target.kind === 'date' ? (
        <ScheduleDateField value={draft} onChange={setDraft} />
      ) : target.kind === 'time' ? (
        <TimePicker value={draft} onChange={setDraft} />
      ) : (
        <TextInput maxFontSizeMultiplier={MAX_FONT_SCALE} accessibilityLabel={`${label} 입력`} value={draft ?? ''} onChangeText={setDraft} autoFocus
          placeholder={target.kind === 'location' ? '예: 본관 2층 검사실' : `${label}을(를) 입력해 주세요`}
          placeholderTextColor={colors.textSub} style={[styles.input, target.kind === 'instruction' && styles.inputLong]}
          maxLength={target.kind === 'instruction' ? MAX_INSTRUCTION_TEXT : 100}
          multiline={target.kind === 'instruction'} textAlignVertical={target.kind === 'instruction' ? 'top' : 'center'} />
      )}
      <Text style={styles.note}>{target.kind === 'instruction'
        ? '고친 문구는 원문과 따로 보관해요. 금식·약 안내는 앱에서 바꾸지 않아요.'
        : '고친 값은 원문과 따로 보관하고, 안내문 원문은 그대로 남아요.'}</Text>
      <Button label={busy ? '저장하고 있어요' : '이 값으로 저장하기'} icon="save" size="large"
        disabled={busy || !patch} onPress={() => patch && onSubmit(patch)} />
      <Button label="취소" variant="link" disabled={busy} onPress={onCancel} />
    </View>
  );
}

const styles = StyleSheet.create({
  editor: { gap: spacing.xs, padding: spacing.md, borderRadius: 20, borderWidth: 2, borderColor: colors.primary, backgroundColor: colors.card },
  title: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.primary },
  note: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  input: {
    minHeight: 56, paddingHorizontal: 16, paddingVertical: 12, borderRadius: radius.button, borderWidth: 1.5,
    borderColor: '#71877D', backgroundColor: colors.surface, fontSize: typo.body.fontSize, color: colors.text, fontFamily: 'Pretendard',
  },
  inputLong: { minHeight: 140, lineHeight: typo.body.lineHeight },
});
