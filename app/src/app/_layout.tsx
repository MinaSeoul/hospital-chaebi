import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { colors } from '../theme';
export default function RootLayout() {
    return (<>
      <StatusBar style="dark"/>
      <Stack screenOptions={{
            headerStyle: { backgroundColor: colors.card },
            headerTintColor: colors.text,
            headerTitleStyle: { fontWeight: '700' },
            headerShadowVisible: false,
            contentStyle: { backgroundColor: colors.background },
        }}>
        <Stack.Screen name="index" options={{ title: '병원채비' }}/>
        <Stack.Screen name="upload" options={{ title: '안내문 찍기' }}/>
        <Stack.Screen name="review" options={{ title: '찍은 사진 확인' }}/>
        <Stack.Screen name="redact" options={{ title: '이름 가리기' }}/>
        <Stack.Screen name="redact-edit" options={{ title: '더 가리기', gestureEnabled: false, fullScreenGestureEnabled: false }}/>
        <Stack.Screen name="redact-complete" options={{ title: '보내기 전에' }}/>
        <Stack.Screen name="result/[planId]/index" options={{ title: '안내·일정' }}/>
        <Stack.Screen name="result/[planId]/event/[eventId]" options={{ title: '상세 안내' }}/>
      </Stack>
    </>);
}
