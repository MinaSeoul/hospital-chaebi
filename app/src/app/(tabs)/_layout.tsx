import { router, Tabs } from 'expo-router';
import { Image, Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppText as Text } from '../../components/AppText';
import { colors, typo } from '../../theme';

const destinations = [
  { name: 'index', label: '홈', icon: require('../../../assets/navigation/home.png') },
  { name: 'calendar', label: '달력', icon: require('../../../assets/navigation/calendar.png') },
  { name: 'capture', label: '촬영', icon: require('../../../assets/navigation/camera.png') },
  { name: 'archive', label: '보관함', icon: require('../../../assets/navigation/archive.png') },
  { name: 'settings', label: '설정', icon: require('../../../assets/navigation/settings.png') },
] as const;

export default function TabsLayout() {
  const insets = useSafeAreaInsets();
  return <Tabs screenOptions={{
    headerStyle: { backgroundColor: colors.card },
    headerTitleStyle: { fontWeight: '700', color: colors.text },
    headerShadowVisible: false,
    sceneStyle: { backgroundColor: colors.background },
  }} tabBar={({ state, emitter, navigateToTab }) => (
    <View style={[styles.bar, { paddingBottom: Math.max(6, insets.bottom), paddingLeft: insets.left, paddingRight: insets.right }]}>
      {destinations.map(({ name, label, icon }) => {
        const capture = name === 'capture';
        const selected = state.routes[state.index].name === name;
        const open = () => {
          if (capture) { router.push('/upload'); return; }
          const route = state.routes.find(item => item.name === name);
          if (!route) return;
          const event = emitter.emit({ type: 'tabPress', target: route.key, canPreventDefault: true });
          if (!selected && !event.defaultPrevented) navigateToTab(route.key);
        };
        return <Pressable key={name} onPress={open} accessibilityRole={capture ? 'button' : 'tab'}
          accessibilityLabel={capture ? '안내문 촬영하기' : label}
          accessibilityState={capture ? undefined : { selected }}
          style={({ pressed }) => [styles.item, capture && styles.capture, pressed && styles.pressed]}>
          <Image source={icon} accessible={false} style={capture ? styles.camera : styles.icon} />
          <Text style={[styles.label, selected && styles.active, capture && styles.light]}>{label}</Text>
          {!capture && <View style={[styles.line, selected && styles.underline]} />}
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
  bar: { flexDirection: 'row', alignItems: 'stretch', paddingTop: 6, backgroundColor: colors.card, borderTopWidth: 1, borderColor: colors.border },
  item: { flex: 1, minHeight: 64, paddingVertical: 4, alignItems: 'center', justifyContent: 'center', gap: 2 },
  capture: { backgroundColor: colors.primary, borderRadius: 16, marginHorizontal: 2 },
  icon: { width: 26, height: 26 },
  camera: { width: 32, height: 32 },
  label: { ...typo.small, color: colors.primary, textAlign: 'center' },
  light: { color: colors.onPrimary, fontWeight: '700' },
  active: { fontWeight: '700', color: colors.primary },
  line: { height: 3, width: 18, borderRadius: 2 },
  underline: { backgroundColor: colors.primary },
  pressed: { opacity: 0.75 },
});
