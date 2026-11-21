import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';

import { colors } from '../theme';

export default function RootLayout() {
  return (
    <>
      <StatusBar style="dark" />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: colors.background },
          headerTintColor: colors.text,
          headerTitleStyle: { fontWeight: '700' },
          contentStyle: { backgroundColor: colors.background },
        }}
      >
        <Stack.Screen name="index" options={{ title: '병원채비' }} />
        <Stack.Screen name="upload" options={{ title: '안내문 올리기' }} />
        <Stack.Screen name="result/[planId]" options={{ title: '안내·일정' }} />
      </Stack>
    </>
  );
}
