import { router, Stack } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, Image, StyleSheet, View, useWindowDimensions } from 'react-native';
import { AppText as Text } from '../components/AppText';
import { Button } from '../components/Button';
import { Screen } from '../components/Screen';
import { albumCapture } from '../features/documentCapture/albumCapture';
import type { AlbumPreview } from '../features/documentCapture/albumWorkflow';
import { DocumentCorners } from '../features/documentCapture/DocumentCorners';
import { fullImageQuad } from '../features/documentCapture/documentGeometry';
import { acceptPreparedImage, getImageSession, getSessionGeneration, setPendingImage, useImageSession } from '../features/redaction/imageSession';
import { pickDocumentImage } from '../features/redaction/pickImage';
import { deleteWorkingCopy } from '../features/redaction/fileCleanup';
import type { LocalImage } from '../features/redaction/types';
import { colors, contentMaxWidth, fontSize, spacing } from '../theme';

function reportCleanup() { Alert.alert('사진 정리 확인', '임시 사진 일부를 삭제하지 못했어요.'); }

function AlbumReview({ image, pageNumber }: { image: LocalImage; pageNumber: number }) {
  const { width: windowWidth, height: windowHeight } = useWindowDimensions();
  const [quad, setQuad] = useState(fullImageQuad);
  const [preview, setPreview] = useState<AlbumPreview | null>(null);
  const [editing, setEditing] = useState(false);
  const [showOriginal, setShowOriginal] = useState(false);
  const [busy, setBusy] = useState(true);
  const [dragging, setDragging] = useState(false);
  const [loadedUri, setLoadedUri] = useState<string | null>(null);
  const [editorReady, setEditorReady] = useState(false);
  const mounted = useRef(true);
  const working = useRef(false);
  const output = useRef<LocalImage | null>(null);
  const generation = useRef(getSessionGeneration());
  const isCurrent = () => mounted.current && generation.current === getSessionGeneration()
    && getImageSession().pending?.image.uri === image.uri;

  useEffect(() => {
    mounted.current = true;
    let active = true;
    working.current = true;
    setBusy(true);
    void albumCapture.autoPreview(image, () => active && isCurrent()).then(async result => {
      if (!result) return;
      if (!active || !isCurrent()) {
        if (result.image.uri !== image.uri) await deleteWorkingCopy(result.image.uri);
        return;
      }
      output.current = result.image.uri !== image.uri ? result.image : null;
      setQuad(result.status === 'corrected' && result.corners ? result.corners : fullImageQuad());
      setPreview(result);
    }).catch(reportCleanup).finally(() => {
      if (active && isCurrent()) { working.current = false; setBusy(false); }
    });
    return () => {
      active = false;
      mounted.current = false;
      const uri = output.current?.uri;
      if (uri && !getImageSession().pages.some(page => page.source.uri === uri)) {
        void deleteWorkingCopy(uri).catch(reportCleanup);
      }
    };
  }, [image.uri]);

  const correct = async () => {
    if (working.current || !isCurrent()) return;
    working.current = true; setBusy(true);
    try {
      const corrected = await albumCapture.correct(image, quad, isCurrent);
      if (!corrected) return;
      if (!isCurrent()) { await deleteWorkingCopy(corrected.uri); return; }
      const previous = output.current;
      output.current = corrected;
      setLoadedUri(null);
      setPreview({ image: corrected, corners: quad, status: 'corrected' });
      setShowOriginal(false); setEditing(false);
      if (previous && previous.uri !== corrected.uri) await deleteWorkingCopy(previous.uri).catch(reportCleanup);
    } catch (error) {
      if (isCurrent()) Alert.alert('보정하지 못했어요', error instanceof Error ? error.message : '다시 시도해 주세요.');
    } finally {
      working.current = false;
      if (mounted.current) setBusy(false);
    }
  };
  const accept = (chosen: LocalImage) => {
    if (working.current || !isCurrent()) return;
    if (!acceptPreparedImage(image.uri, chosen)) {
      Alert.alert('사진 개수 확인', '한 번에 5장까지 추가할 수 있어요.'); return;
    }
    if (chosen.uri !== image.uri) void deleteWorkingCopy(image.uri).catch(reportCleanup);
    if (output.current?.uri === chosen.uri) output.current = null;
  };
  const rotate = async () => {
    if (working.current || !isCurrent() || !preview) return;
    working.current = true; setBusy(true);
    try {
      const rotated = await albumCapture.rotate(showOriginal ? image : preview.image, isCurrent);
      if (!rotated) return;
      const previous = output.current;
      output.current = rotated;
      setLoadedUri(null); setShowOriginal(false);
      setPreview({ ...preview, image: rotated });
      if (previous) await deleteWorkingCopy(previous.uri).catch(reportCleanup);
    } catch (error) {
      if (isCurrent()) Alert.alert('사진을 돌리지 못했어요', error instanceof Error ? error.message : '다시 시도해 주세요.');
    } finally { working.current = false; if (mounted.current) setBusy(false); }
  };
  const retake = async () => {
    if (working.current || !isCurrent()) return;
    working.current = true; setBusy(true);
    try {
      const selected = await pickDocumentImage();
      if (!selected) return;
      if (!isCurrent()) { await deleteWorkingCopy(selected.uri); return; }
      setPendingImage({ image: selected });
      await deleteWorkingCopy(image.uri).catch(reportCleanup);
    } catch { if (mounted.current) Alert.alert('사진을 열지 못했어요', '다시 선택해 주세요.'); }
    finally { working.current = false; if (mounted.current) setBusy(false); }
  };
  const display = editing || showOriginal ? image : preview?.image ?? image;
  const isOriginal = display.uri === image.uri;
  const message = editing ? '번호가 있는 점을 종이 모서리로 옮겨 주세요. 메모도 모두 들어가야 해요.'
    : !preview ? '문서 테두리·밝기·글자 방향을 확인하고 있어요.'
    : preview.status === 'no_boundary' || preview.status === 'uncertain_boundary'
      ? '문서 가장자리를 모두 확인하지 못해 사진 전체를 사용했어요. 날짜와 준비사항이 끝까지 보이는지 확인해 주세요.'
    : preview.image.orientation?.status === 'uncertain' ? '글자가 읽히는 방향인지 확인해 주세요. 옆으로 누워 있다면 사진을 돌릴 수 있어요.'
    : preview.image.orientation?.status === 'manual' ? '글자가 읽히는 방향인지 확인해 주세요. 한 번 누를 때마다 오른쪽으로 돌려요.'
    : preview.status === 'corrected' ? '손글씨·형광펜·체크표시가 남아 있는지 확인해 주세요.'
    : preview.status === 'failed' ? '자동 보정을 완료하지 못해 원본을 보여드려요. 필요한 경우 범위를 수정해 주세요.'
    : '사진 내용을 확인해 주세요.';
  const width = Math.min(Math.min(windowWidth, contentMaxWidth) - spacing.md * 2 - 48,
    windowHeight * 0.46 * display.width / display.height);
  const height = width * display.height / display.width;
  return <Screen scrollEnabled={!dragging && !busy}>
    <Stack.Screen options={{ title: String(pageNumber) + '장째 확인', gestureEnabled: !busy, headerBackVisible: !busy }}/>
    <Text style={styles.title}>{editing ? '문서 범위를\n맞춰 주세요'
      : !preview ? '사진을\n보정하고 있어요' : isOriginal ? '원본 사진을\n확인해 주세요' : '보정한 사진을\n확인해 주세요'}</Text>
    <Text style={styles.description}>{message}</Text>
    {busy ? <ActivityIndicator color={colors.primary}/> : null}
    {editing ? <DocumentCorners image={image} quad={quad} width={width} height={height} disabled={busy}
      onChange={setQuad} onDragging={setDragging}
      onLoad={() => setEditorReady(true)} onError={() => { setEditorReady(false); Alert.alert('사진을 열지 못했어요', '다른 사진을 골라 주세요.'); }}/>
      : <View style={styles.photo}>
        <Image key={display.uri} source={{ uri: display.uri }} style={{ width, height }} resizeMode="contain" fadeDuration={0}
          accessibilityLabel={isOriginal ? '원본 사진' : '보정한 사진'}
          onLoad={() => setLoadedUri(display.uri)}
          onError={() => { setLoadedUri(null); Alert.alert('사진을 열지 못했어요', '원본이나 다른 사진을 골라 주세요.'); }}/>
      </View>}
    {editing ? <>
      <Button label="이 범위로 보정" disabled={busy || dragging || !editorReady} onPress={() => void correct()}/>
      <Button label="사진 전체로 맞추기" variant="secondary" disabled={busy || dragging}
        onPress={() => setQuad(fullImageQuad())}/>
      <Button label="수정 취소" variant="outline" disabled={busy || dragging} onPress={() => {
        setQuad(preview?.status === 'corrected' && preview.corners ? preview.corners : fullImageQuad()); setLoadedUri(null); setEditing(false);
      }}/>
    </> : <>
      <Button label={isOriginal ? '원본으로 계속' : '이 사진 사용'} disabled={busy || !preview || loadedUri !== display.uri}
        onPress={() => accept(display)}/>
      <Button label="범위 수정" variant="secondary" disabled={busy} onPress={() => { setEditorReady(false); setEditing(true); }}/>
      <Button label="사진 돌리기" variant="outline" disabled={busy || !preview || loadedUri !== display.uri} onPress={() => void rotate()}/>
      {preview && preview.image.uri !== image.uri ? <Button label={showOriginal ? '보정본 보기' : '원본 보기'} variant="outline" disabled={busy}
        onPress={() => { setLoadedUri(null); setShowOriginal(!showOriginal); }}/> : null}
    </>}
    <Button label="다른 사진 고르기" variant="outline" disabled={busy || dragging} onPress={() => void retake()}/>
  </Screen>;
}

export default function Review() {
  const { pending, pages } = useImageSession();
  useEffect(() => { if (!pending) router.back(); }, [pending]);
  return pending ? <AlbumReview key={pending.image.uri} image={pending.image} pageNumber={pages.length + 1}/>
    : <View/>;
}

const styles = StyleSheet.create({
  title: { color: colors.text, fontSize: 28, lineHeight: 38, fontWeight: '800' },
  description: { color: colors.textSub, fontSize: fontSize.body, lineHeight: 24 },
  photo: { alignItems: 'center', padding: 24 },
});
