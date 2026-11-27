import MaterialCommunityIcons from '@expo/vector-icons/MaterialCommunityIcons';
import { router, Tabs } from 'expo-router';
import type { ComponentProps } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppText as Text } from '../../components/AppText';
import { colors, typo } from '../../theme';

type TabIcon = ComponentProps<typeof MaterialCommunityIcons>['name'];

/** 선택된 탭은 채운 아이콘, 나머지는 테두리 아이콘 */
const destinations: readonly { name: string; label: string; icon: TabIcon; activeIcon: TabIcon }[] = [
  { name: 'index', label: '홈', icon: 'home-outline', activeIcon: 'home' },
  { name: 'calendar', label: '달력', icon: 'calendar-month-outline', activeIcon: 'calendar-month' },
  { name: 'capture', label: '촬영', icon: 'camera', activeIcon: 'camera' },
  { name: 'archive', label: '보관함', icon: 'archive-outline', activeIcon: 'archive' },
  { name: 'settings', label: '설정', icon: 'cog-outline', activeIcon: 'cog' },
];

/**
 * 하단 탭 바.
 * - 지금 있는 탭: 바 위아래를 꽉 채우는 민트 배경 + 채운 아이콘 + 진한 초록 굵은 글자
 * - 다른 탭: 테두리 아이콘 + 보조 회색 글자
 * - 촬영: 탭이 아니라 행동 버튼이므로 바 위로 솟은 둥근 버튼으로 구분한다(선택 표시와 헷갈리지 않게).
 */
export default function TabsLayout() {
  const insets = useSafeAreaInsets();
  return <Tabs screenOptions={{
    headerStyle: { backgroundColor: colors.card },
    headerTitleStyle: { fontWeight: '700', color: colors.text },
    headerShadowVisible: false,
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
        // 아이폰 홈 표시줄 여백(약 34)을 다 비우면 글자 아래가 너무 떠 보여서 절반쯤만 남긴다.
        // 홈 표시줄과 글자가 겹치지 않을 만큼(16)은 유지한다.
        const bottom = { paddingBottom: Math.max(6, insets.bottom - 18) };
        if (capture) {
          return <Pressable key={name} onPress={open} accessibilityRole="button" accessibilityLabel="안내문 촬영하기"
            style={({ pressed }) => [styles.item, bottom, pressed && styles.pressed]}>
            <View style={styles.fab}>
              <MaterialCommunityIcons name={icon} size={32} color={colors.onPrimary} accessible={false} importantForAccessibility="no" />
            </View>
            <Text style={[styles.label, styles.captureLabel]}>{label}</Text>
          </Pressable>;
        }
        return <Pressable key={name} onPress={open} accessibilityRole="tab"
          accessibilityLabel={label} accessibilityState={{ selected }}
          style={({ pressed }) => [styles.item, styles.tab, bottom, selected && styles.tabOn, pressed && styles.pressed]}>
          <View style={styles.tabInner}>
            <MaterialCommunityIcons name={selected ? activeIcon : icon} size={26}
              color={selected ? colors.primary : colors.textSub} accessible={false} importantForAccessibility="no" />
            <Text style={[styles.label, selected ? styles.labelOn : styles.labelOff]}>{label}</Text>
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
  bar: { flexDirection: 'row', alignItems: 'stretch', backgroundColor: colors.card, borderTopWidth: 1, borderColor: colors.border, overflow: 'visible' },
  item: { flex: 1, minHeight: 70, alignItems: 'center', justifyContent: 'flex-end' },
  // 선택 배경은 바의 맨 위부터 맨 아래(안전 영역 포함)까지 칸 전체를 채운다
  tab: { paddingTop: 8, justifyContent: 'center' },
  tabOn: { backgroundColor: colors.primarySoft },
  tabInner: { alignItems: 'center', justifyContent: 'center', gap: 1 },
  label: { ...typo.small, textAlign: 'center' },
  labelOn: { fontWeight: '700', color: colors.primary },
  labelOff: { color: colors.textSub },
  // 바 위로 솟은 둥근 촬영 버튼. 테두리 없이 딥그린으로 채우고 그림자로 띄운다.
  fab: {
    width: 64, height: 64, marginTop: -26, borderRadius: 32,
    backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center',
    shadowColor: '#0B2A20', shadowOpacity: 0.3, shadowRadius: 10, shadowOffset: { width: 0, height: 4 }, elevation: 8,
  },
  captureLabel: { fontWeight: '700', color: colors.primary, marginBottom: 4 },
  pressed: { opacity: 0.75 },
});
