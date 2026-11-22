import { useSyncExternalStore } from 'react';
import { getImageSession, subscribeImageSession } from './sessionStore';
export * from './sessionStore';
export function useImageSession() {
  return useSyncExternalStore(subscribeImageSession, getImageSession, getImageSession);
}
