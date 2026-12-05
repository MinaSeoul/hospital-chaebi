import MaterialCommunityIcons from '@expo/vector-icons/MaterialCommunityIcons';
import { router, Tabs } from 'expo-router';
import type { ComponentProps } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppText as Text } from '../../components/AppText';
import { TabHeader } from '../../components/TabHeader';
import { colors, TAB_LABEL_MAX_FONT_SCALE, typo } from '../../theme';

type TabIcon = ComponentProps<typeof MaterialCommunityIcons>['name'];

/** 선택된 탭은 채운 아이콘, 나머지는 테두리 아이콘 */
const destinations: readonly { name: string; label: string; icon: TabIcon; activeIcon: TabIcon }[] = [
  { name: 'index', label: '홈', icon: 'home-outline', activeIcon: 'home' },
  { name: 'calendar', label: '달력', icon: 'calendar-month-outline', activeIcon: 'calendar-month' },
  { name: 'capture', label: '촬영', icon: 'camera', activeIcon: 'camera' },
  { name: 'archive', label: '보관함', icon: 'archive-outline', activeIcon: 'archive' },
  { name: 'settings', label: '설정', icon: 'cog-outline', activeIcon: 'cog' },
];

/** 현재 탭은 채운 배경, 촬영은 별도 행동 버튼으로 표시한다. */
export default function TabsLayout() {
  const insets = useSafeAreaInsets();
  return <Tabs screenOptions={{
    header: ({ options, route }) => <TabHeader title={typeof options.title === 'string' ? options.title : route.name} />,
    sceneStyle: { backgroundColor: colors.background },
  }} tabBar={({ state, emitter, navigateToTab }) => (
    <View style={[styles.bar, { paddingLeft: insets.left, paddingRight: insets.right }]}>
      {destinations.map(({ name, label, icon, activeIcon }) => {
        const capture = name === 'capture';
        const selected = state.routes[state.index].name === name;
        const open = () => {
          if (capture) { router.push('/upload'); return; }
          const route = state.routes.find(item => item.name === name);
          if (!route) return;
          const event = emitter.emit({ type: 'tabPress', target: route.key, canPreventDefault: true });
          if (!selected && !event.defaultPrevented) navigateToTab(route.key);
        };
        // 칠해지는 칸이 바닥 끝까지 닿도록 안전 영역을 칸 안에 포함하되, 아래 여백은 줄여 바가 너무 높아지지 않게 한다.
        const bottom = { paddingBottom: Math.max(6, insets.bottom - 14) };
        if (capture) {
          return <Pressable key={name} onPress={open} accessibilityRole="button" accessibilityLabel="안내문 촬영하기"
            style={({ pressed }) => [styles.item, bottom, pressed && styles.pressed]}>
            <View style={styles.fab}>
              <MaterialCommunityIcons name={icon} size={28} color={colors.onPrimary} accessible={false} importantForAccessibility="no" />
            </View>
            <Text maxFontSizeMultiplier={TAB_LABEL_MAX_FONT_SCALE} numberOfLines={1} style={[styles.label, styles.captureLabel]}>{label}</Text>
          </Pressable>;
        }
        return <Pressable key={name} onPress={open} accessibilityRole="tab"
          accessibilityLabel={label} accessibilityState={{ selected }}
          style={({ pressed }) => [styles.item, styles.tab, bottom, selected && styles.tabOn, pressed && styles.pressed]}>
          <View style={styles.tabInner}>
            <MaterialCommunityIcons name={selected ? activeIcon : icon} size={24}
              color={selected ? colors.onPrimary : colors.textSub} accessible={false} importantForAccessibility="no" />
            <Text maxFontSizeMultiplier={TAB_LABEL_MAX_FONT_SCALE} numberOfLines={1} style={[styles.label, selected ? styles.labelOn : styles.labelOff]}>{label}</Text>
          </View>
        </Pressable>;
      })}
    </View>
  )}>
    <Tabs.Screen name="index" options={{ title: '병원채비' }} />
    <Tabs.Screen name="calendar" options={{ title: '달력' }} />
    <Tabs.Screen name="archive" options={{ title: '안내문 보관함' }} />
    <Tabs.Screen name="settings" options={{ title: '설정' }} />
  </Tabs>;
}

const styles = StyleSheet.create({
  bar: { flexDirection: 'row', alignItems: 'stretch', backgroundColor: colors.card, borderTopWidth: StyleSheet.hairlineWidth, borderColor: colors.border, overflow: 'visible' },
  item: { flex: 1, minHeight: 52, alignItems: 'center', justifyContent: 'flex-end' },
  // 선택한 탭은 딥그린으로 칸 전체를 칠하고 아이콘·글자를 흰색으로 바꾼다(맨 아래 안전 영역까지)
  tab: { paddingTop: 6, justifyContent: 'center' },
  tabOn: { backgroundColor: colors.primary },
  tabInner: { alignItems: 'center', justifyContent: 'center', gap: 1 },
  label: { ...typo.small, textAlign: 'center' },
  labelOn: { fontWeight: '700', color: colors.onPrimary },
  labelOff: { color: colors.textSub },
  // 바 위로 솟은 둥근 촬영 버튼. 테두리 없이 딥그린으로 채우고 그림자로 띄운다.
  fab: {
    width: 56, height: 56, marginTop: -22, borderRadius: 28,
    backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center',
    shadowColor: '#0B2A20', shadowOpacity: 0.3, shadowRadius: 10, shadowOffset: { width: 0, height: 4 }, elevation: 8,
  },
  captureLabel: { fontWeight: '700', color: colors.primary, marginBottom: 4 },
  pressed: { opacity: 0.75 },
});
