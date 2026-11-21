import { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator, AppState, Image, Pressable, ScrollView, StyleSheet, Text, View,
} from 'react-native';
import { documentCapture } from './nativeCapture';
import { CaptureError, toPixelRect } from './captureWorkflow';
import { createSamplePage } from './sample';
import type { CaptureAvailability, LocalOcrPage } from './types';

interface Props {
  onReviewPrivacy?: (pages: LocalOcrPage[]) => void | Promise<void>;
}

export function DocumentCaptureScreen({ onReviewPrivacy }: Props) {
  const [availability, setAvailability] = useState<CaptureAvailability>({ available: false, message: '기기 확인 중…' });
  const [pages, setPages] = useState<LocalOcrPage[]>([]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const mounted = useRef(true);
  const currentPages = useRef<LocalOcrPage[]>([]);
  const handedOff = useRef(false);
  const operationInFlight = useRef(false);

  const refreshAvailability = useCallback(async () => {
    try {
      const result = await documentCapture.checkAvailability();
      if (mounted.current) setAvailability(result);
    } catch {
      if (mounted.current) setAvailability({ available: false, message: '기기 확인에 실패했습니다. 앱을 다시 실행해 주세요.' });
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    void refreshAvailability();
    const subscription = AppState.addEventListener('change', state => {
      if (state === 'active' && !operationInFlight.current) void refreshAvailability();
    });
    return () => {
      mounted.current = false;
      subscription.remove();
      if (!handedOff.current) void documentCapture.releasePages(currentPages.current);
    };
  }, [refreshAvailability]);

  async function replacePages(next: LocalOcrPage[]) {
    const cleanupFailures = await documentCapture.releasePages(currentPages.current);
    if (!mounted.current) {
      await documentCapture.releasePages(next);
      return cleanupFailures;
    }
    currentPages.current = next;
    setPages(next);
    return cleanupFailures;
  }

  async function scan() {
    if (operationInFlight.current) return;
    operationInFlight.current = true;
    setBusy(true);
    setNotice('스캔을 마치면 글자를 읽습니다.');
    try {
      const result = await documentCapture.capture();
      if (!mounted.current) {
        await documentCapture.releasePages(result.pages);
        return;
      }
      if (result.status === 'cancelled') {
        setNotice(result.cleanupFailures ? '촬영을 취소했지만 일부 임시 사진을 삭제하지 못했습니다.' : '촬영을 취소했습니다.');
        return;
      }
      const cleanupFailures = result.cleanupFailures
        + (result.pages.length ? await replacePages(result.pages) : 0);
      const messages = result.pages.length
        ? [`${result.pages.length}장의 인식 결과를 확인해 주세요.`]
        : ['이번 촬영의 문서를 읽지 못했습니다. 기존 결과는 유지됩니다.'];
      if (result.failedPages.length) messages.push(`${result.failedPages.join(', ')}번째 페이지를 읽지 못했습니다. 다시 촬영해 주세요.`);
      if (result.pages.some(page => page.lines.length === 0)) messages.push('글자가 인식되지 않은 페이지는 다시 촬영해 주세요.');
      if (cleanupFailures) messages.push('일부 임시 사진을 삭제하지 못했습니다. 앱 저장소를 확인해 주세요.');
      if (mounted.current) setNotice(messages.join(' '));
    } catch (error) {
      const message = error instanceof Error ? error.message : '촬영에 실패했습니다. 다시 시도해 주세요.';
      const cleanupNotice = error instanceof CaptureError && error.cleanupFailures
        ? ' 일부 임시 사진을 삭제하지 못했습니다.' : '';
      if (mounted.current) setNotice(message + cleanupNotice);
    } finally {
      operationInFlight.current = false;
      if (mounted.current) setBusy(false);
      if (mounted.current) void refreshAvailability();
    }
  }

  async function showSample() {
    if (operationInFlight.current) return;
    operationInFlight.current = true;
    setBusy(true);
    try {
      const failures = await replacePages([createSamplePage()]);
      if (mounted.current) setNotice(failures ? '일부 임시 사진을 삭제하지 못했습니다.' : '가상 문서와 미리 작성한 인식 결과입니다. 실제 OCR 결과가 아닙니다.');
    } catch {
      if (mounted.current) setNotice('샘플을 불러오지 못했습니다.');
    } finally {
      operationInFlight.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  async function clear() {
    if (operationInFlight.current) return;
    operationInFlight.current = true;
    setBusy(true);
    try {
      const failures = await replacePages([]);
      if (mounted.current) setNotice(failures ? '일부 임시 사진을 삭제하지 못했습니다.' : '결과를 지웠습니다.');
    } finally {
      operationInFlight.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  const canReview = !!onReviewPrivacy && pages.length > 0
    && pages.every(page => page.origin === 'device' && page.lines.length > 0);

  async function reviewPrivacy() {
    if (!onReviewPrivacy || !canReview || operationInFlight.current) return;
    operationInFlight.current = true;
    handedOff.current = true;
    setBusy(true);
    const input = currentPages.current;
    try {
      await onReviewPrivacy(input);
      currentPages.current = [];
      if (mounted.current) setPages([]);
    } catch {
      if (mounted.current) {
        setNotice('개인정보 확인 화면을 열지 못했습니다. 다시 시도해 주세요.');
      } else {
        await documentCapture.releasePages(input);
        currentPages.current = [];
      }
    } finally {
      handedOff.current = false;
      operationInFlight.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text style={styles.title}>안내문 스캔</Text>
      <Text style={styles.text}>안내문을 한 번에 5장까지 촬영해 주세요.</Text>
      <Text style={styles.note}>{availability.message}</Text>
      <Pressable accessibilityRole="button" disabled={busy || !availability.available}
        style={[styles.button, (busy || !availability.available) && styles.disabled]} onPress={() => void scan()}>
        <Text style={styles.buttonText}>문서 스캔하기</Text>
      </Pressable>
      {__DEV__ && <Pressable accessibilityRole="button" disabled={busy} style={styles.secondary} onPress={() => void showSample()}>
        <Text style={styles.text}>샘플로 연결 확인</Text>
      </Pressable>}
      {busy && <ActivityIndicator size="large" color="#2456a6" />}
      {!!notice && <Text accessibilityLiveRegion="polite" style={styles.notice}>{notice}</Text>}
      {pages.map((page, index) => <PagePreview key={page.pageId} page={page} index={index} />)}
      {pages.length > 0 && <>
        <Text style={styles.note}>아직 개인정보가 가려지지 않았습니다. 이 화면에서는 서버로 전송하지 않습니다.</Text>
        {onReviewPrivacy ? <Pressable accessibilityRole="button" disabled={busy || !canReview}
          style={[styles.button, (!canReview || busy) && styles.disabled]} onPress={() => void reviewPrivacy()}>
          <Text style={styles.buttonText}>개인정보 확인하기</Text>
        </Pressable> : <Text style={styles.note}>개인정보 확인 화면 연결 전입니다.</Text>}
        <Pressable accessibilityRole="button" disabled={busy} style={styles.secondary} onPress={() => void clear()}>
          <Text style={styles.text}>결과 지우기</Text>
        </Pressable>
      </>}
    </ScrollView>
  );
}

function PagePreview({ page, index }: { page: LocalOcrPage; index: number }) {
  const [width, setWidth] = useState(0);
  const height = width * page.image.height / page.image.width;
  return <View style={styles.card}>
    <Text style={styles.heading}>{page.sourcePageNumber ?? index + 1}번째 안내문{page.origin === 'synthetic' ? ' · 샘플' : ''}</Text>
    <View onLayout={event => setWidth(event.nativeEvent.layout.width)}
      style={{ width: '100%', aspectRatio: page.image.width / page.image.height }}>
      <Image source={{ uri: page.image.uri }} resizeMode="contain" style={StyleSheet.absoluteFill} accessibilityLabel="스캔한 안내문과 인식 영역" />
      {width > 0 && page.lines.map(line => {
        const rect = toPixelRect(line.box, width, height);
        return <View key={line.id} pointerEvents="none" style={[styles.box, { left: rect.x, top: rect.y, width: rect.width, height: rect.height }]} />;
      })}
    </View>
    <Text style={styles.note}>파란 테두리는 인식한 글자 위치입니다. 개인정보 가림 표시가 아닙니다.</Text>
    {page.lines.map(line => <View key={line.id} style={styles.line}>
      <Text selectable style={styles.text}>{line.text}</Text>
      <Text style={styles.note}>인식 신뢰도 {Math.round(line.confidence * 100)}%</Text>
    </View>)}
    {!page.lines.length && <Text style={styles.notice}>글자를 읽지 못했습니다. 밝은 곳에서 다시 촬영해 주세요.</Text>}
  </View>;
}

const styles = StyleSheet.create({
  content: { paddingHorizontal: 20, paddingTop: 64, paddingBottom: 40, gap: 16, backgroundColor: '#f5f7fb' },
  title: { fontSize: 30, fontWeight: '700', color: '#15253d' },
  heading: { fontSize: 22, fontWeight: '600', color: '#15253d' },
  text: { fontSize: 19, lineHeight: 29, color: '#1d2c40' },
  note: { fontSize: 16, lineHeight: 24, color: '#526176' },
  notice: { fontSize: 18, lineHeight: 28, color: '#744500' },
  button: { minHeight: 56, padding: 16, borderRadius: 12, backgroundColor: '#2456a6', alignItems: 'center' },
  buttonText: { fontSize: 20, fontWeight: '600', color: '#fff' },
  secondary: { minHeight: 52, padding: 12, borderRadius: 12, backgroundColor: '#e7edf6', alignItems: 'center' },
  disabled: { opacity: 0.45 },
  card: { backgroundColor: '#fff', borderRadius: 16, padding: 16, gap: 12 },
  box: { position: 'absolute', borderWidth: 1, borderColor: '#2456a6' },
  line: { paddingVertical: 8, borderBottomColor: '#e7edf6', borderBottomWidth: 1 },
});
