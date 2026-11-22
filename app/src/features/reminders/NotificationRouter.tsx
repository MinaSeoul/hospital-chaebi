import * as Notifications from 'expo-notifications';
import { useRouter } from 'expo-router';
import { useEffect, useRef } from 'react';

import { notificationsSupported } from './notifications';

/**
 * 알림을 눌러 앱을 열면 그 일정 화면으로 이동한다.
 * 알림에 담아 둔 경로(data.route)를 열고, 같은 알림으로 두 번 이동하지 않는다.
 * 앱 맨 위(루트 레이아웃)에 한 번만 둔다. 웹에서는 아무것도 하지 않는다.
 */
export function NotificationRouter() {
  if (!notificationsSupported) return null;
  return <Listener />;
}

function Listener() {
  const router = useRouter();
  const response = Notifications.useLastNotificationResponse();
  const handled = useRef<string | null>(null);

  useEffect(() => {
    if (!response) return;
    const id = response.notification.request.identifier;
    const route = response.notification.request.content.data?.route;
    if (handled.current === id || typeof route !== 'string' || !route.startsWith('/')) return;
    handled.current = id;
    // 앱이 막 켜지는 중이면 화면 준비가 끝난 뒤에 이동한다.
    const timer = setTimeout(() => router.push(route as never), 300);
    return () => clearTimeout(timer);
  }, [response, router]);

  return null;
}
