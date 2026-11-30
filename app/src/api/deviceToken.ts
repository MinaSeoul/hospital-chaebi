import { Platform } from 'react-native';
import { createDeviceCredentialManager, credentialHeaders, DeviceTokenError, type DeviceRequestContext } from './deviceTokenCore';
import { DEVICE_TOKEN_POLICY } from './deviceTokenPolicy';

const STORAGE_KEY = 'hospital-chaebi.device-credential.v1';

function developmentWebStore(): Storage {
  if (!__DEV__ || !DEVICE_TOKEN_POLICY.allowDevelopmentWebStorage || typeof localStorage === 'undefined')
    throw new DeviceTokenError('device_token_unavailable');
  return localStorage;
}

const manager = createDeviceCredentialManager({
  read: async () => {
    if (Platform.OS === 'web') return developmentWebStore().getItem(STORAGE_KEY);
    const store = await import('expo-secure-store');
    return store.getItemAsync(STORAGE_KEY);
  },
  write: async value => {
    if (Platform.OS === 'web') {
      developmentWebStore().setItem(STORAGE_KEY, value);
      return;
    }
    const store = await import('expo-secure-store');
    await store.setItemAsync(STORAGE_KEY, value, { keychainAccessible: store.WHEN_UNLOCKED_THIS_DEVICE_ONLY });
  },
  randomBytes: async count => {
    const crypto = await import('expo-crypto');
    return crypto.getRandomBytesAsync(count);
  },
});

export async function newDeviceRequestContext(): Promise<DeviceRequestContext> {
  const credential = await manager.get();
  // The non-authenticating ID may be saved with recovery records. Never save the token there.
  return { mode: 'device', credentialId: credential.id };
}

export function deviceRequestHeaders(context?: DeviceRequestContext) {
  return credentialHeaders(context, () => manager.get(), DEVICE_TOKEN_POLICY.allowLegacyRecovery);
}
