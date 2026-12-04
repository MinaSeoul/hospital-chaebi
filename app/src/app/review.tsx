import { router, Stack } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, Image, Pressable, StyleSheet, View, useWindowDimensions } from 'react-native';
import { AppText as Text } from '../components/AppText';
import { Badge } from '../components/Badge';
import { Button } from '../components/Button';
import { Icon, type IconName } from '../components/Icon';
import { Screen } from '../components/Screen';
import { albumCapture } from '../features/documentCapture/albumCapture';
import type { AlbumPreview } from '../features/documentCapture/albumWorkflow';
import { DocumentCorners } from '../features/documentCapture/DocumentCorners';
import { fullImageQuad } from '../features/documentCapture/documentGeometry';
import { acceptPreparedImage, getImageSession, getSessionGeneration, setPendingImage, useImageSession } from '../features/redaction/imageSession';
import { pickDocumentImage } from '../features/redaction/pickImage';
import { deleteWorkingCopy } from '../features/redaction/fileCleanup';
import type { LocalImage } from '../features/redaction/types';
import { colors, contentMaxWidth, fontSize, radius, spacing, typo } from '../theme';

// 안내 문구는 휴대폰 폭에서 한 줄이 어색하게 끊기지 않도록 줄바꿈 위치를 직접 정한다.
const CROP_HINT = '안내문이 잘렸다면 ‘범위 수정’을 눌러 주세요.';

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
  const message = editing ? '네 모서리의 점을 안내문 테두리에 맞춰 주세요.'
    : !preview ? '문서 테두리·밝기·글자 방향을 확인하고 있어요.'
    : preview.status === 'no_boundary' || preview.status === 'uncertain_boundary'
      ? CROP_HINT
    : preview.image.orientation?.status === 'uncertain' ? '글자가 옆으로 누워 있다면\n‘오른쪽으로 돌리기’를 눌러 주세요.'
    : preview.image.orientation?.status === 'manual' ? '글자가 바로 읽힐 때까지\n‘오른쪽으로 돌리기’를 눌러 주세요.'
    : preview.status === 'corrected' ? CROP_HINT
    : preview.status === 'failed' ? '원본을 그대로 보여 드려요.\n필요하면 ‘범위 수정’으로 조정해 주세요.'
    : '사진 내용을 확인해 주세요.';
  const width = Math.min(Math.min(windowWidth, contentMaxWidth) - spacing.md * 2 - 48,
    windowHeight * 0.46 * display.width / display.height);
  const height = width * display.height / display.width;
  const footer = editing ? <>
      <Button label="이 범위로 보정" icon="crop" size="large" disabled={busy || dragging || !editorReady} onPress={() => void correct()}/>
      <Button label="사진 전체로 맞추기" variant="secondary" disabled={busy || dragging}
        onPress={() => setQuad(fullImageQuad())}/>
      <Button label="수정 취소" variant="link" disabled={busy || dragging} onPress={() => {
        setQuad(preview?.status === 'corrected' && preview.corners ? preview.corners : fullImageQuad()); setLoadedUri(null); setEditing(false);
      }}/>
    </> : <>
      <Button label="이 사진 사용" trailingIcon="arrow-forward" size="large"
        disabled={busy || !preview || loadedUri !== display.uri} onPress={() => accept(display)}/>
      <Button label="다른 사진 고르기" variant="link" disabled={busy || dragging} onPress={() => void retake()}/>
    </>;
  return <Screen scrollEnabled={!dragging && !busy} footer={footer}>
    <Stack.Screen options={{ title: String(pageNumber) + '장째 확인', gestureEnabled: !busy, headerBackVisible: !busy }}/>
    <Text accessibilityRole="header" style={styles.title}>{editing ? '문서 범위를 맞춰 주세요'
      : !preview ? '사진을 보정하고 있어요' : isOriginal ? '원본 사진을 확인해 주세요' : '안내문 전체가 잘 보이나요?'}</Text>
    {/* 안내 문구는 제목 바로 아래에 둔다. 도구 버튼은 그 아래, 사진 위에 두어 사진 높이가 바뀌어도 버튼은 제자리에 있다.
        문구는 모두 두 줄 이내이고, 줄 수가 바뀌어도 버튼이 움직이지 않도록 보기 화면에서는 문구 칸의 높이를 두 줄로 고정한다. */}
    {/* 범위 안내는 줄바꿈 없이 한 줄로 보여 주고, 좁은 화면에서는 16 아래로 내려가지 않는 선에서 글자를 줄여 맞춘다. */}
    <Text style={[styles.description, !editing && styles.descriptionFixed]}
      {...(message === CROP_HINT ? { numberOfLines: 1, adjustsFontSizeToFit: true, minimumFontScale: 0.89 } : {})}>{message}</Text>
    {!editing ? <View style={styles.tools}>
      <Tool icon="crop" label="범위 수정" disabled={busy} onPress={() => { setEditorReady(false); setEditing(true); }}/>
      <Tool icon="rotate-right" label="오른쪽으로 돌리기" disabled={busy || !preview || loadedUri !== display.uri} onPress={() => void rotate()}/>
      {preview && preview.image.uri !== image.uri ? <Tool icon="photo-library" label={showOriginal ? '보정본 보기' : '원본 보기'} disabled={busy}
        onPress={() => { setLoadedUri(null); setShowOriginal(!showOriginal); }}/> : null}
    </View> : null}
    {editing ? <DocumentCorners image={image} quad={quad} width={width} height={height} disabled={busy}
      onChange={setQuad} onDragging={setDragging}
      onLoad={() => setEditorReady(true)} onError={() => { setEditorReady(false); Alert.alert('사진을 열지 못했어요', '다른 사진을 골라 주세요.'); }}/>
      : <View style={styles.photo}>
        <Image key={display.uri} source={{ uri: display.uri }} style={{ width, height }} resizeMode="contain" fadeDuration={0}
          accessibilityLabel={isOriginal ? '원본 사진' : '보정한 사진'}
          onLoad={() => setLoadedUri(display.uri)}
          onError={() => { setLoadedUri(null); Alert.alert('사진을 열지 못했어요', '원본이나 다른 사진을 골라 주세요.'); }}/>
        {preview && !isOriginal && preview.status === 'corrected' ? <View style={styles.overlayLeft}>
          <Badge label="자동 보정 완료" icon="auto-fix-high" tone="neutral"/>
        </View> : null}
        <View style={styles.overlayRight}><Badge label={`${pageNumber}장째`} tone="neutral"/></View>
        {busy ? <View style={styles.busy}><ActivityIndicator size="large" color={colors.primary}/></View> : null}
      </View>}
    {editing && busy ? <ActivityIndicator color={colors.primary}/> : null}
  </Screen>;
}

function Tool({ icon, label, disabled, onPress }: { icon: IconName; label: string; disabled: boolean; onPress: () => void }) {
  return <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled }} disabled={disabled}
    onPress={onPress} style={({ pressed }) => [styles.tool, pressed && styles.pressed, disabled && styles.toolDisabled]}>
    <Icon name={icon} size={24} color={disabled ? colors.textSub : colors.primary}/>
    <Text style={[styles.toolText, disabled && styles.toolTextDisabled]}>{label}</Text>
  </Pressable>;
}

export default function Review() {
  const { pending, pages } = useImageSession();
  useEffect(() => { if (!pending) router.back(); }, [pending]);
  return pending ? <AlbumReview key={pending.image.uri} image={pending.image} pageNumber={pages.length + 1}/>
    : <View/>;
}

const styles = StyleSheet.create({
  title: { color: colors.text, ...typo.headline },
  description: { color: colors.textSub, fontSize: fontSize.body, lineHeight: 26 },
  descriptionFixed: { minHeight: 26 * 2 },
  photo: { alignItems: 'center', padding: spacing.lg, paddingTop: 64, borderRadius: 20, backgroundColor: colors.surface },
  overlayLeft: { position: 'absolute', top: spacing.sm, left: spacing.sm },
  overlayRight: { position: 'absolute', top: spacing.sm, right: spacing.sm },
  busy: { ...StyleSheet.absoluteFill, alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(242,255,249,0.6)', borderRadius: 20 },
  tools: { flexDirection: 'row', gap: spacing.xs },
  tool: { flex: 1, minHeight: 64, gap: 4, paddingHorizontal: 4, borderRadius: radius.button, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  toolDisabled: { opacity: 0.6 },
  pressed: { opacity: 0.85 },
  toolText: { color: colors.primary, fontSize: fontSize.caption, fontWeight: '700', textAlign: 'center' },
  toolTextDisabled: { color: colors.textSub },
});
