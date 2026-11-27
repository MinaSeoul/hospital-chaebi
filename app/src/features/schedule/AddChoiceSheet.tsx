import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { BottomSheet } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { Icon, type IconName } from '../../components/Icon';
import { colors, radius, spacing, typo } from '../../theme';

/**
 * 일정 추가 방법 고르기 (시안 ui_01_4): 아래에서 올라오는 창에서 "안내문 찍기"와 "직접 입력하기" 중 하나를 고른다.
 * 어두운 바깥 부분이나 "닫기"를 누르면 아무것도 하지 않고 닫힌다.
 */
export function AddChoiceSheet({
  visible,
  dateText,
  onClose,
  onCamera,
  onManual,
}: {
  visible: boolean;
  /** 예: "11월 28일 (토)". 선택한 날짜를 보여 준다 */
  dateText: string | null;
  onClose: () => void;
  onCamera: () => void;
  onManual: () => void;
}) {
  return (
    <BottomSheet visible={visible} onClose={onClose} title="어떻게 등록할까요?" message={dateText ?? undefined}>
      <Choice icon="photo-camera" title="안내문 찍기" sub="사진으로 찍으면 일정을 찾아 드려요" onPress={onCamera} />
      <Choice icon="edit-calendar" title="직접 입력하기"
        sub={dateText ? `${dateText}로 날짜를 맞춰 드려요` : '날짜와 병원을 직접 적어요'} onPress={onManual} />
      <Button label="닫기" variant="link" onPress={onClose} />
    </BottomSheet>
  );
}

function Choice({ icon, title, sub, onPress }: { icon: IconName; title: string; sub: string; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${title}. ${sub}`}
      onPress={onPress}
      style={({ pressed }) => [styles.row, pressed && styles.pressed]}
    >
      <View style={styles.icon}><Icon name={icon} size={28} /></View>
      <View style={styles.body}>
        <Text style={styles.title}>{title}</Text>
        <Text style={styles.sub}>{sub}</Text>
      </View>
      <Icon name="chevron-right" size={28} color={colors.textSub} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row', alignItems: 'center', gap: spacing.sm, minHeight: 80,
    padding: spacing.md, borderRadius: radius.card, borderWidth: 1.5, borderColor: colors.border, backgroundColor: colors.card,
  },
  pressed: { backgroundColor: colors.surface },
  icon: { width: 56, height: 56, borderRadius: 16, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
  body: { flex: 1, gap: 2 },
  title: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  sub: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
});
