import { Image, StyleSheet, View } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { colors, spacing, typo } from '../theme';
import { AppText } from './AppText';

const logo = require('../../assets/logo.png');

export function LaunchSplash() {
  return (
    <View style={styles.screen} accessible accessibilityLabel="병원채비">
      <StatusBar style="dark" />
      <Image source={logo} style={styles.logo} accessible={false} />
      <AppText style={styles.name}>병원채비</AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: {
    flex: 1, alignItems: 'center', justifyContent: 'center',
    padding: spacing.lg, gap: spacing.md, backgroundColor: colors.background,
  },
  // 로고 배경색이 화면 배경과 거의 같아 네모 테두리가 보이지 않도록 모서리를 둥글게 자른다.
  logo: { width: 128, height: 128, borderRadius: 32 },
  name: { ...typo.display, color: colors.primary, fontWeight: '700', textAlign: 'center' },
});
