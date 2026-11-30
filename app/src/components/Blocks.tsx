import type { ReactNode } from 'react';
import { Modal, Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppText as Text } from './AppText';

import { colors, radius, spacing, typo } from '../theme';
import { Icon, type IconName } from './Icon';

/** 아이콘 + 글자 한 줄 (시안의 📅 날짜, 📍 장소, 🕐 시간 줄) */
export function IconRow({
  icon,
  children,
  tone = 'default',
  strong = false,
  size = 'body',
}: {
  icon: IconName;
  children: ReactNode;
  tone?: 'default' | 'sub' | 'caution' | 'primary';
  strong?: boolean;
  size?: 'body' | 'heading';
}) {
  const color = tone === 'caution' ? colors.caution : tone === 'sub' ? colors.textSub : tone === 'primary' ? colors.primary : colors.text;
  return (
    <View style={blocks.iconRow}>
      <View style={size === 'heading' ? blocks.iconHeading : blocks.iconBody}>
        <Icon name={icon} size={size === 'heading' ? 24 : 22} color={tone === 'default' || tone === 'sub' ? colors.textSub : color} />
      </View>
      <Text style={[size === 'heading' ? typo.heading : typo.body, blocks.iconRowText, { color }, strong && blocks.strong]}>{children}</Text>
    </View>
  );
}

export type BoxTone = 'caution' | 'info' | 'danger' | 'success' | 'neutral';

const BOX: Record<BoxTone, { bg: string; fg: string; border?: string }> = {
  caution: { bg: colors.cautionBg, fg: colors.caution, border: colors.cautionBorder },
  info: { bg: colors.surface, fg: colors.primary },
  danger: { bg: colors.dangerBg, fg: colors.danger },
  success: { bg: colors.primarySoft, fg: colors.primary },
  neutral: { bg: colors.card, fg: colors.text, border: colors.border },
};

/**
 * 색이 있는 안내 상자 (‘꼭 지켜 주세요’, ‘확인이 필요한 내용’ 등).
 * 첫 줄은 아이콘 + 제목, 설명과 children은 그 아래에서 아이콘 왼쪽 끝에 맞춰 시작한다(DESIGN.md ‘안내·주의 상자’).
 * 제목이 없으면 아이콘 옆에 설명을 둔다.
 */
export function InfoBox({
  tone = 'info',
  icon,
  title,
  message,
  children,
  role,
}: {
  tone?: BoxTone;
  icon?: IconName;
  title?: string;
  message?: ReactNode;
  children?: ReactNode;
  role?: 'alert';
}) {
  const t = BOX[tone];
  const body = message ? <Text style={[blocks.boxMessage, { color: tone === 'neutral' || tone === 'info' ? colors.text : t.fg }]}>{message}</Text> : null;
  return (
    <View
      accessibilityRole={role}
      style={[blocks.box, { backgroundColor: t.bg }, t.border ? { borderWidth: 1, borderColor: t.border } : null]}
    >
      {title ? (
        <View style={blocks.boxHead}>
          <View style={[blocks.boxRow, blocks.boxRowCenter]}>
            {icon ? <Icon name={icon} size={24} color={t.fg} /> : null}
            <Text style={[blocks.boxTitle, blocks.boxTitleText, { color: t.fg }]}>{title}</Text>
          </View>
          {body}
        </View>
      ) : (
        <View style={blocks.boxRow}>
          {icon ? <Icon name={icon} size={24} color={t.fg} /> : null}
          <View style={blocks.flex}>{body}</View>
        </View>
      )}
      {children}
    </View>
  );
}

/**
 * 가운데 정렬 상태 화면 (분석 실패, 결과 없음, 불러오는 중 등).
 * 큰 아이콘 → 제목 → 설명. 아래에 사진이나 버튼을 이어 붙인다.
 */
export function StatusHero({
  icon,
  tone = 'primary',
  title,
  message,
  shape = 'round',
}: {
  icon: IconName;
  tone?: 'primary' | 'danger' | 'caution';
  title: string;
  message?: string | null;
  shape?: 'round' | 'square';
}) {
  const bg = tone === 'danger' ? colors.dangerBg : tone === 'caution' ? colors.cautionBg : colors.primarySoft;
  const fg = tone === 'danger' ? colors.danger : tone === 'caution' ? colors.caution : colors.primary;
  return (
    <View style={blocks.hero} accessibilityLiveRegion="polite">
      <View style={[blocks.heroIcon, { backgroundColor: bg }, shape === 'square' && blocks.heroSquare]}>
        <Icon name={icon} size={48} color={fg} />
      </View>
      <Text accessibilityRole="header" style={blocks.heroTitle}>{title}</Text>
      {message ? <Text style={blocks.heroMessage}>{message}</Text> : null}
    </View>
  );
}

/** 섹션 제목 + 오른쪽 보조 글자(‘총 1건’, ‘1개 선택됨’) */
export function SectionHeader({ title, right, sub }: { title: string; right?: ReactNode; sub?: string }) {
  return (
    <View style={blocks.section}>
      <View style={blocks.sectionRow}>
        <Text accessibilityRole="header" style={blocks.sectionTitle}>{title}</Text>
        {typeof right === 'string' ? <Text style={blocks.sectionRight}>{right}</Text> : right}
      </View>
      {sub ? <Text style={blocks.sectionSub}>{sub}</Text> : null}
    </View>
  );
}

/** 화면 위쪽 완료 알림 (시안의 ‘✓ 준비사항을 연결했어요’) */
export function SuccessBanner({ title, message, onClose }: { title: string; message?: string; onClose?: () => void }) {
  return (
    <View style={blocks.banner} accessibilityRole="alert" accessibilityLiveRegion="polite">
      <Icon name="check-circle" size={26} color={colors.onPrimary} />
      <View style={blocks.flex}>
        <Text style={blocks.bannerTitle}>{title}</Text>
        {message ? <Text style={blocks.bannerMessage}>{message}</Text> : null}
      </View>
      {onClose ? (
        <Pressable accessibilityRole="button" accessibilityLabel="알림 닫기" hitSlop={10} onPress={onClose}>
          <Icon name="close" size={24} color={colors.onPrimary} />
        </Pressable>
      ) : null}
    </View>
  );
}

/** 아래에서 올라오는 확인 창 (지우기, 연결하기 확인). 바깥을 누르면 닫힌다. */
export function BottomSheet({
  visible,
  onClose,
  icon,
  tone = 'primary',
  title,
  message,
  children,
}: {
  visible: boolean;
  onClose: () => void;
  icon?: IconName;
  tone?: 'primary' | 'danger';
  title: string;
  message?: string;
  children: ReactNode;
}) {
  const insets = useSafeAreaInsets();
  return (
    <Modal transparent animationType="fade" visible={visible} onRequestClose={onClose}>
      <View style={blocks.sheetRoot}>
        <Pressable accessibilityLabel="닫기" accessibilityRole="button" style={blocks.backdrop} onPress={onClose} />
        <View style={[blocks.sheet, { paddingBottom: spacing.xl + insets.bottom }]} accessibilityViewIsModal>
          <View style={blocks.handle} />
          {icon ? (
            <View style={[blocks.sheetIcon, { backgroundColor: tone === 'danger' ? colors.dangerBg : colors.primarySoft }]}>
              <Icon name={icon} size={36} color={tone === 'danger' ? colors.danger : colors.primary} />
            </View>
          ) : null}
          <Text accessibilityRole="header" style={blocks.sheetTitle}>{title}</Text>
          {message ? <Text style={blocks.sheetMessage}>{message}</Text> : null}
          <View style={blocks.sheetBody}>{children}</View>
        </View>
      </View>
    </Modal>
  );
}

export const blocks = StyleSheet.create({
  flex: { flex: 1, gap: 2 },
  strong: { fontWeight: '700' },
  iconRow: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs },
  iconBody: { paddingTop: 3 },
  iconHeading: { paddingTop: 2 },
  iconRowText: { flex: 1 },

  box: { gap: spacing.sm, padding: spacing.md, borderRadius: radius.card },
  boxRow: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs },
  boxHead: { gap: 4 },
  boxRowCenter: { alignItems: 'center' },
  boxTitleText: { flex: 1 },
  boxTitle: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700' },
  boxMessage: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight },

  hero: { alignItems: 'center', gap: spacing.sm, paddingTop: spacing.lg, paddingBottom: spacing.sm },
  heroIcon: { width: 96, height: 96, borderRadius: 48, alignItems: 'center', justifyContent: 'center', marginBottom: spacing.xs },
  heroSquare: { borderRadius: 24 },
  heroTitle: { textAlign: 'center', fontSize: 26, lineHeight: 36, fontWeight: '700', color: colors.text },
  heroMessage: { textAlign: 'center', fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },

  section: { gap: 2, marginTop: spacing.sm, paddingHorizontal: 4 },
  sectionRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.sm },
  sectionTitle: { flexShrink: 1, fontSize: 22, lineHeight: 31, fontWeight: '700', color: colors.text },
  sectionRight: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.textSub },
  sectionSub: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },

  banner: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.primary },
  bannerTitle: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.onPrimary },
  bannerMessage: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.onPrimary },

  sheetRoot: { flex: 1, justifyContent: 'flex-end' },
  backdrop: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.45)' },
  sheet: {
    width: '100%', maxWidth: 720, alignSelf: 'center', alignItems: 'center', gap: spacing.sm,
    paddingHorizontal: spacing.lg, paddingTop: spacing.sm, borderTopLeftRadius: 28, borderTopRightRadius: 28, backgroundColor: colors.card,
  },
  handle: { width: 48, height: 5, borderRadius: 3, backgroundColor: colors.border, marginBottom: spacing.sm },
  sheetIcon: { width: 72, height: 72, borderRadius: 36, alignItems: 'center', justifyContent: 'center' },
  sheetTitle: { textAlign: 'center', fontSize: typo.title.fontSize + 2, lineHeight: 34, fontWeight: '700', color: colors.text },
  sheetMessage: { textAlign: 'center', fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  sheetBody: { alignSelf: 'stretch', gap: spacing.sm, marginTop: spacing.sm },
});
