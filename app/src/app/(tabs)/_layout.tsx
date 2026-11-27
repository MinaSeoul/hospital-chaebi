import { Tabs } from 'expo-router';
import { StyleSheet } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { colors, typo } from '../../theme';

function TabIcon({ glyph, focused }: { glyph: string; focused: boolean }) {
  return <Text style={[styles.icon, !focused && styles.iconOff]}>{glyph}</Text>;
}

/**
 * 아래 탭: 홈(다가오는 일정 + 새 일정 추가) / 캘린더(전체 일정).
 * 탭마다 아이콘과 글자 이름을 함께 보여 준다.
 */
export default function TabsLayout() {
  return (
    <Tabs
      screenOptions={{
        headerStyle: { backgroundColor: colors.card },
        headerTitleStyle: { fontWeight: '700', color: colors.text },
        headerShadowVisible: false,
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.textSub,
        tabBarStyle: { height: 68, paddingTop: 6, paddingBottom: 8, backgroundColor: colors.card, borderTopColor: colors.border },
        tabBarLabelStyle: { fontSize: typo.small.fontSize, fontWeight: '700' },
        sceneStyle: { backgroundColor: colors.background },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: '병원채비',
          tabBarLabel: '홈',
          tabBarIcon: ({ focused }) => <TabIcon glyph="🏠" focused={focused} />,
        }}
      />
      <Tabs.Screen
        name="calendar"
        options={{
          title: '달력',
          tabBarLabel: '달력',
          tabBarIcon: ({ focused }) => <TabIcon glyph="📅" focused={focused} />,
        }}
      />
      <Tabs.Screen name="archive" options={{
        title: '안내문 보관함', tabBarLabel: '보관함',
        tabBarIcon: ({ focused }) => <TabIcon glyph="▤" focused={focused} />,
      }} />
    </Tabs>
  );
}

const styles = StyleSheet.create({
  icon: { fontSize: 24 },
  iconOff: { opacity: 0.55 },
});
