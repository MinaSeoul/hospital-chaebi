import { StyleSheet, View } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { colors, radius, spacing, typo } from '../theme';
import { AppText } from './AppText';

export function LaunchSplash() {
  return (
    <View style={styles.screen} accessible accessibilityLabel="병원채비">
      <StatusBar style="dark" />
      <View style={styles.calendar} accessible={false}>
        <View style={[styles.binding, styles.leftBinding]} />
        <View style={[styles.binding, styles.rightBinding]} />
        <View style={styles.page}>
          <View style={styles.check} />
        </View>
      </View>
      <AppText style={styles.name}>병원채비</AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: {
    flex: 1, alignItems: 'center', justifyContent: 'center',
    padding: spacing.lg, gap: spacing.md, backgroundColor: colors.background,
  },
  calendar: {
    width: 72, height: 68, padding: 5, paddingTop: 18,
    borderRadius: radius.card, backgroundColor: colors.primary,
  },
  binding: {
    position: 'absolute', top: -6, width: 7, height: 13,
    borderRadius: 4, backgroundColor: colors.brand,
  },
  leftBinding: { left: 16 },
  rightBinding: { right: 16 },
  page: {
    flex: 1, borderRadius: 10, backgroundColor: colors.card,
    alignItems: 'center', justifyContent: 'center',
  },
  check: {
    width: 16, height: 27, marginTop: -5, borderRightWidth: 5, borderBottomWidth: 5,
    borderColor: colors.primary, transform: [{ rotate: '45deg' }],
  },
  name: { ...typo.display, color: colors.primary, fontWeight: '700', textAlign: 'center' },
});
