import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, radius, typo } from '../theme';
import { Icon } from './Icon';

/** 시간 값 "HH:MM" 또는 시간을 모를 때 null */
export type TimeValue = string | null;

function split(value: string): { pm: boolean; hour12: number; minute: number } {
  const [h, m] = value.split(':').map(Number);
  return { pm: h >= 12, hour12: h % 12 === 0 ? 12 : h % 12, minute: m };
}

function join(pm: boolean, hour12: number, minute: number): string {
  const h = (hour12 % 12) + (pm ? 12 : 0);
  return `${String(h).padStart(2, '0')}:${String(minute).padStart(2, '0')}`;
}

/**
 * 시간 고르기. 키보드 없이 큰 버튼만 눌러 고른다.
 * 오전/오후 → 시(1~12) → 분(1분 단위). "시간을 몰라요"를 켜면 시간 없이 저장한다.
 */
export function TimePicker({ value, onChange }: { value: TimeValue; onChange: (v: TimeValue) => void }) {
  if (value === null) {
    return (
      <View style={styles.box}>
        <Text style={styles.unknown}>시간은 정하지 않았어요</Text>
        <Chip label="시간 정하기" onPress={() => onChange('09:00')} />
      </View>
    );
  }

  const { pm, hour12, minute } = split(value);
  return (
    <View style={styles.box}>
      <View style={[styles.row, styles.segments]} accessibilityRole="radiogroup">
        <Segment label="오전" selected={!pm} onPress={() => onChange(join(false, hour12, minute))} />
        <Segment label="오후" selected={pm} onPress={() => onChange(join(true, hour12, minute))} />
      </View>

      <View style={styles.row}>
        <Stepper
          unit="시"
          value={hour12}
          onMinus={() => onChange(join(pm, hour12 === 1 ? 12 : hour12 - 1, minute))}
          onPlus={() => onChange(join(pm, hour12 === 12 ? 1 : hour12 + 1, minute))}
        />
        <Stepper
          unit="분"
          value={minute}
          pad
          onMinus={() => onChange(join(pm, hour12, (minute + 59) % 60))}
          onPlus={() => onChange(join(pm, hour12, (minute + 1) % 60))}
        />
      </View>

      <Chip label="시간을 몰라요" onPress={() => onChange(null)} />
    </View>
  );
}

function Segment({ label, selected, onPress }: { label: string; selected: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ selected }}
      accessibilityLabel={label}
      onPress={onPress}
      style={({ pressed }) => [styles.segment, selected && styles.segmentOn, pressed && styles.pressed]}
    >
      <Icon name={label === '오전' ? 'wb-sunny' : 'bedtime'} size={22} color={selected ? colors.onPrimary : colors.textSub} />
      <Text style={[styles.segmentText, selected && styles.segmentTextOn]}>{label}</Text>
    </Pressable>
  );
}

function Stepper({
  unit,
  value,
  pad = false,
  onMinus,
  onPlus,
}: {
  unit: string;
  value: number;
  pad?: boolean;
  onMinus: () => void;
  onPlus: () => void;
}) {
  const shown = pad ? String(value).padStart(2, '0') : String(value);
  return (
    <View style={styles.stepper} accessible accessibilityRole="adjustable" accessibilityLabel={`${shown}${unit}`}>
      <StepButton label="−" a11y={`${unit} 줄이기`} onPress={onMinus} />
      <Text style={styles.stepValue}>
        {shown}
        <Text style={styles.stepUnit}>{unit}</Text>
      </Text>
      <StepButton label="+" a11y={`${unit} 늘리기`} onPress={onPlus} />
    </View>
  );
}

function StepButton({ label, a11y, onPress }: { label: string; a11y: string; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={a11y}
      onPress={onPress}
      style={({ pressed }) => [styles.stepButton, pressed && styles.pressed]}
    >
      <Text style={styles.stepButtonText}>{label}</Text>
    </Pressable>
  );
}

function Chip({ label, onPress }: { label: string; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      style={({ pressed }) => [styles.chip, pressed && styles.pressed]}
    >
      <Text style={styles.chipText}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  box: { gap: 12 },
  row: { flexDirection: 'row', gap: 10 },
  unknown: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  segments: { gap: 4, padding: 4, borderRadius: radius.button + 2, backgroundColor: colors.surface },
  segment: {
    flex: 1,
    flexDirection: 'row',
    gap: 6,
    minHeight: 52,
    borderRadius: radius.button,
    alignItems: 'center',
    justifyContent: 'center',
  },
  segmentOn: { backgroundColor: colors.primary },
  segmentText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.textSub },
  segmentTextOn: { color: colors.onPrimary },
  stepper: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: 6,
    borderRadius: radius.button,
    backgroundColor: colors.card,
    borderWidth: 1.5,
    borderColor: colors.border,
  },
  stepValue: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  stepUnit: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.textSub },
  stepButton: {
    width: 48,
    height: 48,
    borderRadius: 12,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepButtonText: { fontSize: 28, lineHeight: 32, fontWeight: '700', color: colors.primary },
  chip: {
    alignSelf: 'flex-start',
    minHeight: 48,
    paddingHorizontal: 18,
    borderRadius: radius.chip,
    borderWidth: 1.5,
    borderColor: colors.border,
    backgroundColor: colors.card,
    alignItems: 'center',
    justifyContent: 'center',
  },
  chipText: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.text },
  pressed: { opacity: 0.85 },
});
