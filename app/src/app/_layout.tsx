import { useEffect, useRef } from 'react';
import { Alert } from 'react-native';
import { discardImageSession } from '../features/redaction/sessionFiles';
import { Stack, usePathname } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { colors } from '../theme';
export default function RootLayout() {
    const path = usePathname();
    const previous = useRef(path);
    useEffect(() => {
        const captureRoutes = ['/upload', '/review', '/redact', '/redact-edit', '/redact-complete'];
        if (captureRoutes.includes(previous.current) && !captureRoutes.includes(path)) {
            void discardImageSession().then(count => {
                if (count) Alert.alert('사진 정리 확인', '일부 임시 사진을 삭제하지 못했어요. 앱을 다시 열어 확인해 주세요.');
            });
        }
        previous.current = path;
    }, [path]);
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
