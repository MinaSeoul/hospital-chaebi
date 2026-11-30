export type DeviceCredential = { version: 1; token: string; id: string };
export type DeviceRequestContext = { mode: 'device'; credentialId: string } | { mode: 'legacy' };

const messages = {
  device_token_unavailable: '기기 확인 정보를 준비하지 못했어요. 잠시 후 다시 시도해 주세요.',
  device_token_lost: '기기 확인 정보가 달라 이전 처리를 이어갈 수 없어요. 안내문을 다시 등록해 주세요.',
  legacy_recovery_disabled: '이전 안내문을 이어서 처리할 수 없어요. 안내문을 다시 등록해 주세요.',
  legacy_recovery_unavailable: '이전 안내문을 서버에서 확인할 수 없어요. 안내문을 다시 등록해 주세요.',
} as const;

export class DeviceTokenError extends Error {
  constructor(public readonly code: keyof typeof messages) {
    super(messages[code]);
    this.name = 'DeviceTokenError';
  }
}

export function isCredentialRecoveryError(code: string) {
  return code === 'device_token_lost' || code === 'legacy_recovery_disabled'
    || code === 'legacy_recovery_unavailable';
}

type Dependencies = {
  read: () => Promise<string | null>;
  write: (value: string) => Promise<void>;
  randomBytes: (count: number) => Promise<Uint8Array>;
};

function parseCredential(raw: string): DeviceCredential {
  const value: unknown = JSON.parse(raw);
  if (!value || typeof value !== 'object') throw new DeviceTokenError('device_token_unavailable');
  const item = value as Partial<DeviceCredential>;
  if (item.version !== 1 || typeof item.token !== 'string' || !/^[0-9a-f]{64}$/.test(item.token)
    || typeof item.id !== 'string' || !/^[0-9a-f]{32}$/.test(item.id))
    throw new DeviceTokenError('device_token_unavailable');
  return item as DeviceCredential;
}

export function createDeviceCredentialManager(deps: Dependencies) {
  let pending: Promise<DeviceCredential> | null = null;
  return {
    get(): Promise<DeviceCredential> {
      // Parallel uploads and TTS share one persisted credential, including first use.
      if (pending) return pending;
      pending = Promise.resolve().then(async () => {
        const raw = await deps.read();
        if (raw !== null) return parseCredential(raw);
        const bytes = await deps.randomBytes(48);
        if (bytes.length !== 48) throw new DeviceTokenError('device_token_unavailable');
        const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
        const credential: DeviceCredential = { version: 1, token: hex.slice(0, 64), id: hex.slice(64) };
        // Do not send a token whose secure storage write has not succeeded.
        await deps.write(JSON.stringify(credential));
        return credential;
      }).catch(() => {
        // Native/storage errors can contain private values. Do not propagate them.
        pending = null;
        throw new DeviceTokenError('device_token_unavailable');
      });
      return pending;
    },
  };
}

export async function credentialHeaders(context: DeviceRequestContext | undefined,
  get: () => Promise<DeviceCredential>, allowLegacyRecovery: boolean): Promise<Record<string, string>> {
  if (context !== undefined && (!context || (context.mode !== 'legacy'
    && (context.mode !== 'device' || !/^[0-9a-f]{32}$/.test(context.credentialId)))))
    throw new DeviceTokenError('device_token_lost');
  if (context?.mode === 'legacy') {
    if (!allowLegacyRecovery) throw new DeviceTokenError('legacy_recovery_disabled');
    return {};
  }
  const credential = await get();
  if (context?.mode === 'device' && context.credentialId !== credential.id)
    throw new DeviceTokenError('device_token_lost');
  return { 'X-Device-Token': credential.token };
}
