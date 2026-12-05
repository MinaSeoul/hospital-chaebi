import { createAudioPlayer, setAudioModeAsync, type AudioPlayer } from 'expo-audio';
import type { File } from 'expo-file-system';
import { Stack, useFocusEffect } from 'expo-router';
import * as Speech from 'expo-speech';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { Notice } from '../../components/Notice';
import { fetchSpeechFile, SERVER_TTS_ENABLED, TtsUnavailableError, type TtsVoice } from '../../api/speech';
import { PageTitle } from '../../components/PageTitle';
import { Screen } from '../../components/Screen';
import type { InstructionView, PlanView } from './viewModel';
import { buildReadContent } from './readLines';
import { updateSettings, useSettings } from '../settings/settingsStore';

import { colors, radius, typo } from '../../theme';

type Speed = 'fast' | 'slow' | 'normal';

/** 읽는 속도. 1.0이 기본이고, 어르신이 듣기 편하도록 "천천히"를 기본으로 한다. */
const RATE: Record<Speed, number> = { fast: 1.2, slow: 0.8, normal: 1.0 };
const SPEEDS: { value: Speed; label: string }[] = [
  { value: 'fast', label: '빠르게' },
  { value: 'slow', label: '천천히' },
  { value: 'normal', label: '보통' },
];

const VOICES: { value: TtsVoice; label: string }[] = [
  { value: 'female', label: '여성' },
  { value: 'male', label: '남성' },
];
const PLAY_START_TIMEOUT_MS = 3000;

const HIGHLIGHT = '#FFF1A6';

/**
 * 휴대폰이 무음(진동) 모드여도 음성 안내가 들리게 한다. iOS는 소리 재생 방식을 ‘재생’으로 해 두어야 무음 스위치를 따르지 않는다.
 * 다른 화면이나 앞선 재생이 설정을 되돌렸을 수 있으므로 소리를 낼 때마다 다시 정한다.
 */
async function allowSilentModePlayback(): Promise<void> {
  try { await setAudioModeAsync({ playsInSilentMode: true }); } catch { /* 설정하지 못해도 읽기는 계속 시도한다. */ }
}

const NO_LINKED: readonly InstructionView[] = [];
/** 서버 음성을 우선 사용하고, 사용할 수 없으면 기기 음성으로 읽는다. */
export function PlanReader({ view, scope, linked = NO_LINKED }: {
  view: PlanView; scope: string; linked?: readonly InstructionView[];
}) {
  const [playing, setPlaying] = useState(false);
  const [active, setActive] = useState(-1);
  // 읽는 속도·목소리는 설정 탭과 같은 값을 쓴다. 여기서 바꾸면 다음에도 그대로 남는다.
  const { speed, voice } = useSettings();
  const setSpeed = (value: Speed) => updateSettings({ speed: value });
  const setVoice = (value: TtsVoice) => updateSettings({ voice: value });
  const [failed, setFailed] = useState(false);
  const [engine, setEngine] = useState<'server' | 'device' | null>(null);
  const [restart, setRestart] = useState(0);

  // 오래된 읽기(멈춘 뒤 늦게 도착한 콜백)가 화면을 바꾸지 않도록 읽기마다 번호를 붙인다.
  const session = useRef(0);
  const spoken = useRef('');
  const speedRef = useRef(speed);
  speedRef.current = speed;
  const voiceRef = useRef(voice);
  voiceRef.current = voice;
  const serverOff = useRef(!SERVER_TTS_ENABLED);
  const [deviceOnly, setDeviceOnly] = useState(!SERVER_TTS_ENABLED);
  const deviceVoiceId = useRef<string | undefined>(undefined);
  const audio = useRef<{ player: AudioPlayer; file: File; timer: ReturnType<typeof setTimeout> } | null>(null);

  const releasePlayer = () => {
    const p = audio.current;
    if (!p) return;
    audio.current = null;
    clearTimeout(p.timer);
    try { p.player.pause(); } catch {}
    try { p.player.remove(); } catch {}
    try { p.file.delete(); } catch {}
  };

  const content = useMemo(
    () => (view ? buildReadContent(view, scope ?? 'all', linked) : { title: '듣기', lines: [] }),
    [view, scope, linked],
  );

  /** 한 문장을 소리 내어 읽고, 다 읽으면 다음 문장으로 넘어간다. */
  const speakLine = async (text: string, current: number) => {
    if (!serverOff.current) {
      try {
        const file = await fetchSpeechFile(text, speedRef.current, voiceRef.current);
        if (session.current !== current) {
          try { file.delete(); } catch {}
          return;
        }
        await allowSilentModePlayback();
        if (session.current !== current) {
          try { file.delete(); } catch {}
          return;
        }
        const player = createAudioPlayer({ uri: file.uri });
        let started = false;
        const timer = setTimeout(() => {
          if (started || session.current !== current) return;
          releasePlayer();
          void speakOnDevice(text, current);
        }, PLAY_START_TIMEOUT_MS);
        audio.current = { player, file, timer };
        player.addListener('playbackStatusUpdate', (status) => {
          if (status.playing) started = true;
          if (!status.didJustFinish) return;
          releasePlayer();
          if (session.current === current) setActive((i) => i + 1);
        });
        setEngine('server');
        player.play();
        return;
      } catch (error) {
        if (error instanceof TtsUnavailableError && error.sticky) {
          serverOff.current = true;
          setDeviceOnly(true);
        }
        if (session.current !== current) return;
      }
    }
    void speakOnDevice(text, current);
  };

  const speakOnDevice = async (text: string, current: number) => {
    setEngine('device');
    await allowSilentModePlayback();
    if (session.current !== current) return;
    Speech.speak(text, {
      language: 'ko-KR',
      // iOS: 앱의 소리 설정(무음에서도 재생)을 그대로 쓴다.
      useApplicationAudioSession: true,
      voice: deviceVoiceId.current,
      rate: RATE[speedRef.current],
      onDone: () => {
        if (session.current === current) setActive((i) => i + 1);
      },
      onError: () => {
        if (session.current !== current) return;
        setFailed(true);
        setPlaying(false);
        setActive(-1);
      },
    });
  };

  useEffect(() => {
    if (!playing || active < 0) return;
    if (active >= content.lines.length) {
      setPlaying(false);
      setActive(-1);
      return;
    }
    const mark = `${session.current}:${active}`;
    if (spoken.current === mark) return;
    spoken.current = mark;
    void speakLine(content.lines[active], session.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, active, content.lines, restart]);

  const cutSound = () => {
    session.current += 1;
    releasePlayer();
    void Speech.stop();
  };

  const changeSetting = (apply: () => void) => {
    apply();
    if (!playing || active < 0) return;
    cutSound();
    setRestart((n) => n + 1);
  };

  // 화면을 떠나면 읽기를 멈춘다.
  useEffect(() => {
    void setAudioModeAsync({ playsInSilentMode: true }).catch(() => {});
    Speech.getAvailableVoicesAsync()
      .then((voices) => {
        deviceVoiceId.current = voices.find(
          (v) => v.language.toLowerCase().startsWith('ko') && v.quality === Speech.VoiceQuality.Enhanced,
        )?.identifier;
      })
      .catch(() => {});
    return () => {
      session.current += 1;
      releasePlayer();
      void Speech.stop();
    };
  }, []);

  useFocusEffect(useCallback(() => () => {
    session.current += 1;
    releasePlayer();
    void Speech.stop();
    setPlaying(false);
    setActive(-1);
  }, []));

  const start = () => {
    session.current += 1;
    spoken.current = '';
    setFailed(false);
    setActive(0);
    setPlaying(true);
  };
  const stop = () => {
    cutSound();
    setPlaying(false);
    setActive(-1);
  };

  return (
    <Screen
      footer={
        <>
          <Button
            label={playing ? '■  읽는 중 · 멈추기' : '🔊  읽어 주세요'}
            size="large"
            disabled={content.lines.length === 0}
            onPress={playing ? stop : start}
          />
          <View style={styles.speedRow} accessibilityRole="radiogroup">
            {SPEEDS.map((s) => {
              const selected = s.value === speed;
              return (
                <Pressable
                  key={s.value}
                  accessibilityRole="radio"
                  accessibilityState={{ selected }}
                  accessibilityLabel={`읽는 속도 ${s.label}`}
                  onPress={() => s.value !== speed && changeSetting(() => setSpeed(s.value))}
                  style={({ pressed }) => [styles.speed, selected && styles.speedOn, pressed && styles.pressed]}
                >
                  <Text style={[styles.speedText, selected && styles.speedTextOn]}>{s.label}</Text>
                </Pressable>
              );
            })}
          </View>
          {deviceOnly ? (
            <View style={styles.deviceVoice}>
              <Text style={styles.deviceVoiceText}>휴대폰 기본 음성으로 읽어요</Text>
            </View>
          ) : (
            <View style={styles.speedRow} accessibilityRole="radiogroup">
              {VOICES.map((v) => {
                const selected = v.value === voice;
                return (
                  <Pressable
                    key={v.value}
                    accessibilityRole="radio"
                    accessibilityState={{ selected }}
                    accessibilityLabel={`목소리 ${v.label}`}
                    onPress={() => v.value !== voice && changeSetting(() => setVoice(v.value))}
                    style={({ pressed }) => [styles.speed, selected && styles.speedOn, pressed && styles.pressed]}
                  >
                    <Text style={[styles.speedText, selected && styles.speedTextOn]}>{v.label}</Text>
                  </Pressable>
                );
              })}
            </View>
          )}
        </>
      }
    >
      <Stack.Screen options={{ title: '듣기' }} />
      <PageTitle title={'눈이 피곤하시면\n읽어 드릴게요'} subtitle={content.title} />

      {failed ? (
        <Notice
          title="소리를 내지 못했어요"
          message="휴대폰 소리와 무음 모드를 확인해 주세요. 그래도 안 나오면 휴대폰 설정에서 한국어 음성이 설치되어 있는지 확인해 주세요."
        />
      ) : null}

      <Card>
        {content.lines.length === 0 ? (
          <Text style={styles.line}>읽어 드릴 내용이 없어요.</Text>
        ) : (
          content.lines.map((line, idx) => (
            <Text
              key={`${idx}-${line}`}
              accessibilityState={{ selected: idx === active }}
              style={[styles.line, idx === active && styles.lineActive]}
            >
              {line}
            </Text>
          ))
        )}
      </Card>

      <Text style={styles.note}>
        {deviceOnly
          ? '읽는 속도는 아래에서 바꿀 수 있어요.'
          : engine === 'device'
            ? '연결이 잠시 느려서 휴대폰 기본 음성으로 읽고 있어요.'
            : '읽는 속도와 목소리는 아래에서 바꿀 수 있어요.'}
      </Text>
    </Screen>
  );
}

const styles = StyleSheet.create({
  line: {
    paddingVertical: 6,
    paddingHorizontal: 6,
    borderRadius: 8,
    fontSize: typo.body.fontSize,
    lineHeight: 30,
    color: colors.text,
  },
  lineActive: { backgroundColor: HIGHLIGHT, fontWeight: '700' },
  note: { paddingHorizontal: 4, fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  speedRow: { flexDirection: 'row', gap: 8 },
  deviceVoice: {
    minHeight: 48,
    borderRadius: radius.button,
    backgroundColor: colors.card,
    alignItems: 'center',
    justifyContent: 'center',
  },
  deviceVoiceText: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.textSub },
  speed: {
    flex: 1,
    minHeight: 48,
    borderRadius: radius.button,
    borderWidth: 1.5,
    borderColor: colors.border,
    backgroundColor: colors.card,
    alignItems: 'center',
    justifyContent: 'center',
  },
  speedOn: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  pressed: { opacity: 0.85 },
  speedText: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.text },
  speedTextOn: { color: colors.primary },
});
