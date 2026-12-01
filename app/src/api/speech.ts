import { File, Paths } from 'expo-file-system';
import { fetch } from 'expo/fetch';
import { RequestTimeoutError, withTimeout } from '../utils/withTimeout';
import { deviceRequestHeaders } from './deviceToken';
import { DeviceTokenError } from './deviceTokenCore';

const API_BASE_URL = process.env.EXPO_PUBLIC_API_BASE_URL ?? '';
const API_KEY = process.env.EXPO_PUBLIC_API_KEY ?? '';
const TTS_TIMEOUT_MS = 5000;

export type TtsVoice = 'female' | 'male';
export type TtsRate = 'slow' | 'normal' | 'fast';

export class TtsUnavailableError extends Error {
    constructor(public readonly code: string, public readonly sticky: boolean) {
        super(code);
        this.name = 'TtsUnavailableError';
    }
}

export const SERVER_TTS_ENABLED = API_BASE_URL !== '';

let fileSeq = 0;

export async function fetchSpeechFile(text: string, rate: TtsRate, voice: TtsVoice): Promise<File> {
    if (!SERVER_TTS_ENABLED) throw new TtsUnavailableError('server_not_set', true);
    let bytes: ArrayBuffer;
    try {
        const deviceHeaders = await deviceRequestHeaders();
        bytes = await withTimeout(async (signal) => {
            const res = await fetch(`${API_BASE_URL}/api/speech/tts`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', 'X-API-Key': API_KEY, ...deviceHeaders },
                body: JSON.stringify({ text, rate, voice }),
                signal,
            });
            if (!res.ok) {
                let code = `http_${res.status}`;
                try { code = ((await res.json()) as { error_code?: string }).error_code ?? code; } catch {}
                throw new TtsUnavailableError(code, [401, 429, 503].includes(res.status));
            }
            return res.arrayBuffer();
        }, TTS_TIMEOUT_MS);
    } catch (error) {
        if (error instanceof TtsUnavailableError) throw error;
        if (error instanceof DeviceTokenError) throw new TtsUnavailableError(error.code, true);
        throw new TtsUnavailableError(error instanceof RequestTimeoutError ? 'timeout' : 'network', false);
    }
    const file = new File(Paths.cache, `tts-${Date.now()}-${fileSeq++}.mp3`);
    file.writeSync(new Uint8Array(bytes));
    return file;
}
