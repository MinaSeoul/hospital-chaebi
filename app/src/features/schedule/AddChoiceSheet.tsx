import { Modal, Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Button } from '../../components/Button';
import { colors, radius, spacing, typo } from '../../theme';

/**
 * 일정 추가 방법 고르기: 아래에서 올라오는 창에서 "안내문 찍기"와 "직접 입력" 중 하나를 고른다.
 * 어두운 바깥 부분이나 "취소"를 누르면 아무것도 하지 않고 닫힌다.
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
    <Modal transparent animationType="fade" visible={visible} onRequestClose={onClose}>
      <View style={styles.root}>
        <Pressable accessibilityLabel="닫기" accessibilityRole="button" style={styles.backdrop} onPress={onClose} />
        <View style={styles.sheet} accessibilityViewIsModal>
          <Text accessibilityRole="header" style={styles.title}>
            일정을 어떻게 추가할까요?
          </Text>
          {dateText ? <Text style={styles.date}>{dateText}</Text> : null}

          <Button label="📷  안내문 찍기" size="large" onPress={onCamera} />
          <Text style={styles.hint}>안내문에 적힌 날짜로 일정이 만들어져요.</Text>

          <Button label="✏️  직접 입력" variant="outline" size="large" onPress={onManual} />
          <Text style={styles.hint}>{dateText ? `${dateText}로 날짜를 맞춰 드려요.` : '날짜와 시간을 직접 정해요.'}</Text>

          <Button label="취소" variant="secondary" onPress={onClose} />
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, justifyContent: 'flex-end' },
  backdrop: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.5)' },
  sheet: {
    width: '100%',
    maxWidth: 720,
    alignSelf: 'center',
    gap: spacing.sm,
    padding: spacing.lg,
    paddingBottom: spacing.xl,
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    backgroundColor: colors.card,
  },
  title: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  date: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.primary, marginBottom: spacing.xs },
  hint: { paddingHorizontal: 4, marginBottom: spacing.xs, fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
});
