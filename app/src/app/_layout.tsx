import { useFonts } from 'expo-font';
import { useEffect, useRef, useState } from 'react';
import { Alert, Platform } from 'react-native';
import { discardImageSession } from '../features/redaction/sessionFiles';
import { Stack, usePathname } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { NotificationRouter } from '../features/reminders/NotificationRouter';
import { ReminderSync } from '../features/reminders/ReminderSync';
import { LaunchSplash } from '../components/LaunchSplash';
import { colors } from '../theme';
export default function RootLayout() {
    const [fontsLoaded, fontError] = useFonts({
        Pretendard: require('../../assets/fonts/Pretendard-Regular.otf'),
        PretendardBold: require('../../assets/fonts/Pretendard-Bold.otf'),
        PretendardExtraBold: require('../../assets/fonts/Pretendard-ExtraBold.otf'),
    });
    const [splashElapsed, setSplashElapsed] = useState(false);
    useEffect(() => {
        const timer = setTimeout(() => setSplashElapsed(true), 1000);
        return () => clearTimeout(timer);
    }, []);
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
    if (!splashElapsed || (!fontsLoaded && !fontError)) return <LaunchSplash />;
    return (<>
        <StatusBar style="dark" />
        <NotificationRouter />
        <ReminderSync />
        <Stack screenOptions={{
            headerStyle: { backgroundColor: colors.background },
            headerTintColor: colors.text,
            headerTitleAlign: 'center',
            headerTitleStyle: { fontWeight: '700' },
            headerShadowVisible: false,
            headerBackTitle: '뒤로',
            headerBackIcon: Platform.OS === 'ios' ? {
                type: 'image',
                source: require('../../assets/back-chevron.png'),
            } : undefined,
            contentStyle: { backgroundColor: colors.background },
        }}>
            <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
            <Stack.Screen name="add" options={{ title: '일정 직접 입력' }} />
            <Stack.Screen name="schedule/[id]" options={{ title: '일정' }} />
            <Stack.Screen name="past-schedules" options={{ title: '지난 일정' }} />
            <Stack.Screen name="upload" options={{ title: '안내문 찍기' }} />
            <Stack.Screen name="review" options={{ title: '찍은 사진 확인' }} />
            <Stack.Screen name="redact" options={{ title: '개인정보 가리기' }} />
            <Stack.Screen name="redact-edit" options={{ title: '더 가리기', gestureEnabled: false, fullScreenGestureEnabled: false }} />
            <Stack.Screen name="redact-complete" options={{ title: '보내기 전에' }} />
            <Stack.Screen name="result/[planId]/index" options={{ title: '안내·일정' }} />
            <Stack.Screen name="result/[planId]/event/[eventId]" options={{ title: '상세 안내' }} />
            <Stack.Screen name="result/[planId]/event/[eventId]/edit" options={{ title: '일정 수정' }} />
            <Stack.Screen name="result/[planId]/read" options={{ title: '듣기' }} />
            <Stack.Screen name="guide-photos/[planId]" options={{ title: '가린 안내문 사진' }} />
        </Stack>
    </>);
}
