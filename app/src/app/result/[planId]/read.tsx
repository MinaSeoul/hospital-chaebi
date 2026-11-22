import { Stack, useLocalSearchParams } from 'expo-router';
import * as Speech from 'expo-speech';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { Button } from '../../../components/Button';
import { Card } from '../../../components/Card';
import { Notice } from '../../../components/Notice';
import { PageTitle } from '../../../components/PageTitle';
import { Screen } from '../../../components/Screen';
import { PlanLoadState } from '../../../features/plan/PlanLoadState';
import { buildReadContent } from '../../../features/plan/readLines';
import { usePlanView } from '../../../features/plan/usePlanView';
import { colors, radius, typo } from '../../../theme';

type Speed = 'fast' | 'slow' | 'normal';

/** 읽는 속도. 1.0이 기본이고, 어르신이 듣기 편하도록 "천천히"를 기본으로 한다. */
const RATE: Record<Speed, number> = { fast: 1.2, slow: 0.8, normal: 1.0 };
const SPEEDS: { value: Speed; label: string }[] = [
  { value: 'fast', label: '빠르게' },
  { value: 'slow', label: '천천히' },
  { value: 'normal', label: '보통' },
];

const HIGHLIGHT = '#FFF1A6';

/**
 * 듣기 화면: 안내를 짧은 문장으로 보여 주고, 한 문장씩 소리 내어 읽으며 읽는 문장을 노란색으로 강조한다.
 *
 * 소리는 기기에 들어 있는 한국어 음성(expo-speech)을 쓴다. 서버 음성(Azure AI Speech)이 준비되면
 * speakLine() 한 곳만 바꾸면 된다.
 */
export default function ReadScreen() {
  const { planId, scope } = useLocalSearchParams<{ planId: string; scope?: string }>();
  const { status, view, errorMessage, retry } = usePlanView(planId);

  const [playing, setPlaying] = useState(false);
  const [active, setActive] = useState(-1);
  const [speed, setSpeed] = useState<Speed>('slow');
  const [failed, setFailed] = useState(false);

  // 오래된 읽기(멈춘 뒤 늦게 도착한 콜백)가 화면을 바꾸지 않도록 읽기마다 번호를 붙인다.
  const session = useRef(0);
  const spoken = useRef('');
  const speedRef = useRef(speed);
  speedRef.current = speed;

  const content = useMemo(
    () => (view ? buildReadContent(view, scope ?? 'all') : { title: '듣기', lines: [] }),
    [view, scope],
  );

  /** 한 문장을 소리 내어 읽고, 다 읽으면 다음 문장으로 넘어간다. */
  const speakLine = (text: string, current: number) => {
    Speech.speak(text, {
      language: 'ko-KR',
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
    speakLine(content.lines[active], session.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, active, content.lines]);

  // 화면을 떠나면 읽기를 멈춘다.
  useEffect(
    () => () => {
      session.current += 1;
      void Speech.stop();
    },
    [],
  );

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
    session.current += 1;
    spoken.current = '';
    setFailed(false);
    setActive(0);
    setPlaying(true);
  };
  const stop = () => {
    session.current += 1;
    void Speech.stop();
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

      <Text style={styles.note}>휴대폰에 들어 있는 음성으로 읽어요. 읽는 속도는 아래에서 바꿀 수 있어요.</Text>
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
