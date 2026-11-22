import { Stack, useLocalSearchParams } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { Button } from '../../../components/Button';
import { Card } from '../../../components/Card';
import { PageTitle } from '../../../components/PageTitle';
import { Screen } from '../../../components/Screen';
import { PlanLoadState } from '../../../features/plan/PlanLoadState';
import { buildReadContent } from '../../../features/plan/readLines';
import { usePlanView } from '../../../features/plan/usePlanView';
import { colors, radius, typo } from '../../../theme';

type Speed = 'fast' | 'slow' | 'normal';

/** 한 문장을 강조해 두는 시간(밀리초). 소리가 연결되면 실제 읽는 시간으로 바꾼다. */
const LINE_MS: Record<Speed, number> = { fast: 1500, slow: 3500, normal: 2500 };
const SPEEDS: { value: Speed; label: string }[] = [
  { value: 'fast', label: '빠르게' },
  { value: 'slow', label: '천천히' },
  { value: 'normal', label: '보통' },
];

const HIGHLIGHT = '#FFF1A6';

/**
 * 듣기 화면: 안내를 짧은 문장으로 보여 주고, 읽는 동안 문장을 한 줄씩 강조한다.
 *
 * 아직 음성(TTS)이 연결되지 않아 소리는 나지 않고 화면 동작만 미리 보여 준다.
 * 음성 연결 시: 이 파일의 timer 부분을 TTS 재생 시작/문장 끝 이벤트로 바꾼다.
 */
export default function ReadScreen() {
  const { planId, scope } = useLocalSearchParams<{ planId: string; scope?: string }>();
  const { status, view, errorMessage, retry } = usePlanView(planId);

  const [playing, setPlaying] = useState(false);
  const [active, setActive] = useState(-1);
  const [speed, setSpeed] = useState<Speed>('slow');

  const content = useMemo(
    () => (view ? buildReadContent(view, scope ?? 'all') : { title: '듣기', lines: [] }),
    [view, scope],
  );

  useEffect(() => {
    if (!playing) return;
    if (active >= content.lines.length) {
      setPlaying(false);
      setActive(-1);
      return;
    }
    const timer = setTimeout(() => setActive((i) => i + 1), LINE_MS[speed]);
    return () => clearTimeout(timer);
  }, [playing, active, speed, content.lines.length]);

  if (status !== 'ready' || !view) {
    return (
      <PlanLoadState
        status={status === 'error' ? 'error' : 'loading'}
        errorMessage={errorMessage}
        onRetry={retry}
      />
    );
  }

  const start = () => {
    setActive(0);
    setPlaying(true);
  };
  const stop = () => {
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
                  onPress={() => setSpeed(s.value)}
                  style={({ pressed }) => [styles.speed, selected && styles.speedOn, pressed && styles.pressed]}
                >
                  <Text style={[styles.speedText, selected && styles.speedTextOn]}>{s.label}</Text>
                </Pressable>
              );
            })}
          </View>
        </>
      }
    >
      <Stack.Screen options={{ title: '듣기' }} />
      <PageTitle title={'눈이 피곤하시면\n읽어 드릴게요'} subtitle={content.title} />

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

      <Text style={styles.note}>소리는 아직 나오지 않아요. 음성 안내가 연결되면 이 화면에서 읽어 드려요.</Text>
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
  lineActive: { backgroundColor: HIGHLIGHT, fontWeight: '800' },
  note: { paddingHorizontal: 4, fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  speedRow: { flexDirection: 'row', gap: 8 },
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
