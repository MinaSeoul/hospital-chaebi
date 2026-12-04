import { tidyText } from './tidyText';
import { useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator, Image, Modal, PanResponder, Pressable, ScrollView, StyleSheet, View, useWindowDimensions,
} from 'react-native';
import * as FileSystem from 'expo-file-system/legacy';
import { SafeAreaView } from 'react-native-safe-area-context';
import { AppText as Text } from '../../components/AppText';

import { DocumentImageError, documentImageMessage } from '../../api/documentImages';
import { getDocumentImage } from '../../api/plans';
import { Button } from '../../components/Button';
import { colors, contentMaxWidth, radius, spacing, typo } from '../../theme';
import { evidenceFocus, evidenceHighlightRect, type EvidenceImageRef } from './evidenceImage';
import type { EvidenceView } from './viewModel';
import { expiresAt, type GuidePhotoEntry } from '../archive/guidePhotoRules';
import { evidencePhotoGroups, loadEvidencePhoto, localEvidencePhoto } from './evidencePhotos';

export function EvidencePhotoViewer({ evidence, photos, onClose }: {
  evidence: EvidenceView[];
  photos?: GuidePhotoEntry;
  onClose: () => void;
}) {
  const groups = evidencePhotoGroups(evidence);
  const [movingPhoto, setMovingPhoto] = useState(false);
  return (
    <Modal visible animationType="slide" onRequestClose={onClose}>
      <SafeAreaView style={styles.screen} accessibilityViewIsModal>
        <View style={styles.header}>
          <Text accessibilityRole="header" style={[styles.title, styles.flex]}>안내문 사진·내용</Text>
          <View style={styles.close}><PhotoControl label="닫기" onPress={onClose} /></View>
        </View>
        <ScrollView scrollEnabled={!movingPhoto} contentContainerStyle={styles.body}>
          <Text style={styles.bodyText}>사진에 표시된 부분과 아래 내용을 함께 확인해 주세요.</Text>
          {groups.length > 1 ? <Text style={styles.small}>아래로 내리면 다른 사진의 내용도 볼 수 있어요.</Text> : null}
          {groups.map(group => <View key={group[0].image?.maskedImageId ?? group[0].id} style={styles.section}>
            <Text accessibilityRole="header" style={styles.title}>{group[0].image ? `안내문 ${group[0].image.planPage}장째` : '사진 정보가 없는 내용'}</Text>
            <EvidencePhoto image={group[0].image ?? null} evidence={group} photos={photos} onInteractionChange={setMovingPhoto} />
            <View style={styles.quote}>
              <Text style={styles.label}>안내문에 적힌 내용</Text>
              {group.map(item => <View key={item.id} style={styles.quoteItem}>
                <Text selectable style={styles.bodyText}>{tidyText(item.text)}</Text>
                {!item.image?.bbox ? <Text style={styles.small}>사진의 정확한 위치는 표시하지 못했어요.</Text> : null}
              </View>)}
            </View>
          </View>)}
          {!groups.length ? <Text style={styles.bodyText}>안내문에서 이 내용을 찾지 못했어요.</Text> : null}
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

type PhotoState = { status: 'loading' } | { status: 'ready'; uri: string; source: 'local' | 'server' } | { status: 'error'; error: unknown };

function PhotoControl({ label, disabled = false, onPress }: { label: string; disabled?: boolean; onPress: () => void }) {
  return <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled }}
    disabled={disabled} onPress={onPress}
    style={({ pressed }) => [styles.control, disabled && styles.controlDisabled, pressed && { opacity: 0.8 }]}>
    <Text style={[styles.controlText, disabled && { color: colors.textSub }]}>{label}</Text>
  </Pressable>;
}

function EvidencePhoto({ image, evidence, photos, onInteractionChange }: {
  image: EvidenceImageRef | null; evidence: EvidenceView[]; photos?: GuidePhotoEntry; onInteractionChange: (active: boolean) => void;
}) {
  const [state, setState] = useState<PhotoState>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);
  const [skipLocal, setSkipLocal] = useState(false);
  const documentId = image?.sourceDocumentId;
  const page = image?.sourcePage;
  const localUri = skipLocal ? null : localEvidencePhoto(image, photos);
  useEffect(() => {
    if (!documentId || !page) {
      setState({ status: 'error', error: new DocumentImageError('missing') });
      return;
    }
    const controller = new AbortController();
    setState({ status: 'loading' });
    loadEvidencePhoto(image, localUri, {
      exists: async uri => (await FileSystem.getInfoAsync(uri)).exists,
      remote: getDocumentImage,
    }, controller.signal)
      .then(result => { if (!controller.signal.aborted) setState({ status: 'ready', ...result }); })
      .catch(error => { if (!controller.signal.aborted) setState({ status: 'error', error }); });
    return () => controller.abort();
  }, [documentId, page, localUri, attempt]);
  useEffect(() => {
    if (!localUri || !photos) return;
    let timer: ReturnType<typeof setTimeout>;
    const checkExpiry = () => {
      const remaining = expiresAt(photos) - Date.now();
      if (remaining <= 0) setSkipLocal(true);
      else timer = setTimeout(checkExpiry, Math.min(2147483647, remaining));
    };
    checkExpiry();
    return () => clearTimeout(timer);
  }, [localUri, photos]);

  if (state.status === 'loading') return <View style={styles.notice} accessibilityLiveRegion="polite">
    <ActivityIndicator color={colors.primary} />
    <Text style={styles.bodyText}>가린 안내문 사진을 불러오고 있어요.</Text>
  </View>;
  if (state.status === 'error') {
    const info = documentImageMessage(state.error);
    return <View style={styles.notice} accessibilityLiveRegion="polite">
      <Text style={styles.bodyText}>{info.message}</Text>
      {info.retryable ? <Button label="사진 다시 불러오기" variant="outline" onPress={() => setAttempt(value => value + 1)} /> : null}
    </View>;
  }
  return <PhotoCanvas uri={state.uri} image={image!} evidence={evidence} onInteractionChange={onInteractionChange}
    onError={() => {
      if (state.source === 'local') setSkipLocal(true);
      else setState({ status: 'error', error: new DocumentImageError('invalid') });
    }} />;
}

type Transform = { scale: number; x: number; y: number };
const INITIAL: Transform = { scale: 1, x: 0, y: 0 };

function PhotoCanvas({ uri, image, evidence, onError, onInteractionChange }: {
  uri: string; image: EvidenceImageRef; evidence: EvidenceView[]; onError: () => void; onInteractionChange: (active: boolean) => void;
}) {
  const { height } = useWindowDimensions();
  const [width, setWidth] = useState(0);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const imageError = useRef(onError);
  imageError.current = onError;
  const [transform, setTransform] = useState(INITIAL);
  const current = useRef(transform);
  useEffect(() => () => onInteractionChange(false), [onInteractionChange]);
  useEffect(() => {
    let active = true;
    Image.getSize(uri, (w, h) => {
      if (!active) return;
      if (w > 0 && h > 0) setSize({ width: w, height: h }); else imageError.current();
    }, () => { if (active) imageError.current(); });
    return () => { active = false; };
  }, [uri]);
  const viewportHeight = Math.max(180, Math.min(480, height * 0.48));
  const change = (next: Transform) => {
    const scale = Math.max(1, Math.min(4, next.scale));
    const limitX = width * (scale - 1) / 2;
    const limitY = viewportHeight * (scale - 1) / 2;
    const value = { scale, x: Math.max(-limitX, Math.min(limitX, next.x)), y: Math.max(-limitY, Math.min(limitY, next.y)) };
    current.current = value;
    setTransform(value);
  };
  const focusBoxes = JSON.stringify(evidence.map(item => item.image?.bbox ?? null));
  useEffect(() => {
    const next = evidenceFocus(JSON.parse(focusBoxes), size.width, size.height, width, viewportHeight);
    current.current = next;
    setTransform(next);
  }, [uri, width, viewportHeight, size.width, size.height, focusBoxes]);
  const responder = useMemo(() => {
    let start = INITIAL;
    let origin = { x: 0, y: 0, distance: 0, count: 0 };
    const position = (touches: readonly { pageX: number; pageY: number }[]) => ({
      x: touches.length > 1 ? (touches[0].pageX + touches[1].pageX) / 2 : touches[0]?.pageX ?? 0,
      y: touches.length > 1 ? (touches[0].pageY + touches[1].pageY) / 2 : touches[0]?.pageY ?? 0,
      distance: touches.length > 1 ? Math.hypot(touches[1].pageX - touches[0].pageX, touches[1].pageY - touches[0].pageY) : 0,
      count: touches.length,
    });
    return PanResponder.create({
      onStartShouldSetPanResponder: e => e.nativeEvent.touches.length > 1 || current.current.scale > 1,
      onMoveShouldSetPanResponder: e => e.nativeEvent.touches.length > 1 || current.current.scale > 1,
      onStartShouldSetPanResponderCapture: e => e.nativeEvent.touches.length > 1 || current.current.scale > 1,
      onMoveShouldSetPanResponderCapture: e => e.nativeEvent.touches.length > 1 || current.current.scale > 1,
      onPanResponderTerminationRequest: () => false,
      onPanResponderGrant: e => { onInteractionChange(true); start = current.current; origin = position(e.nativeEvent.touches); },
      onPanResponderRelease: () => onInteractionChange(false),
      onPanResponderTerminate: () => onInteractionChange(false),
      onPanResponderMove: e => {
        const point = position(e.nativeEvent.touches);
        if (point.count !== origin.count) { start = current.current; origin = point; }
        change({ scale: origin.distance > 0 ? start.scale * point.distance / origin.distance : start.scale,
          x: start.x + point.x - origin.x, y: start.y + point.y - origin.y });
      },
    });
  }, [width, viewportHeight, onInteractionChange]);
  const boxes = [...new Map(evidence.filter(item => item.image?.bbox)
    .map(item => [JSON.stringify(item.image!.bbox), item.image!.bbox])).values()];
  const rects = boxes.flatMap(box => {
    const rect = evidenceHighlightRect(box, size.width, size.height, width, viewportHeight);
    return rect ? [rect] : [];
  });
  const strokeWidth = 2 / transform.scale;
  const ready = width > 0 && size.width > 0 && size.height > 0;
  const zoomTo = (scale: number) => change({ ...current.current, scale });
  return <View style={styles.photo}>
    <View style={styles.row}>
      <View style={styles.flex}><PhotoControl label="작게" disabled={!ready || transform.scale <= 1}
        onPress={() => zoomTo(transform.scale - 0.5)} /></View>
      <View style={styles.flex}><PhotoControl label="크게" disabled={!ready || transform.scale >= 4}
        onPress={() => zoomTo(transform.scale + 0.5)} /></View>
      <View style={styles.flex}><PhotoControl label="전체" disabled={!ready || transform.scale === 1}
        onPress={() => change(INITIAL)} /></View>
    </View>
    <View style={[styles.viewport, { height: viewportHeight }]} onLayout={e => setWidth(e.nativeEvent.layout.width)} {...responder.panHandlers}>
      <View pointerEvents="none" style={[StyleSheet.absoluteFill, { transform: [
        { translateX: transform.x }, { translateY: transform.y }, { scale: transform.scale },
      ] }]}>
        <Image source={{ uri }} resizeMode="contain" style={StyleSheet.absoluteFill}
          accessibilityLabel={`개인정보를 가린 안내문 ${image.sourcePage}쪽`}
          onError={onError} />
        {rects.map((rect, index) => <View key={index} testID="evidence-highlight" style={[styles.highlight, {
          left: rect.left - strokeWidth, top: rect.top - strokeWidth,
          width: rect.width + strokeWidth * 2, height: rect.height + strokeWidth * 2, borderWidth: strokeWidth,
        }]} />)}
      </View>
    </View>
    <Text style={styles.bodyText}>{rects.length ? '초록 테두리가 아래 내용을 읽은 위치예요.' : ready ? '정확한 위치를 찾지 못해 사진 전체를 보여드려요.' : '사진을 표시하고 있어요.'}</Text>
    <Text style={styles.small}>{rects.length ? '표시된 부분을 확대했어요. ' : ''}사진을 확대해 밀어서 살펴보거나 ‘전체’를 눌러 안내문 전체를 볼 수 있어요.</Text>
  </View>;
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  header: { padding: spacing.md, gap: spacing.sm, backgroundColor: colors.card, flexDirection: 'row', alignItems: 'center' },
  close: { width: 100 },
  control: { minHeight: 56, paddingHorizontal: 8, paddingVertical: spacing.sm, alignItems: 'center', justifyContent: 'center',
    backgroundColor: colors.card, borderWidth: 1.5, borderColor: colors.border, borderRadius: radius.button },
  controlDisabled: { backgroundColor: colors.border },
  controlText: { color: colors.primary, fontSize: typo.heading.fontSize, fontWeight: '700', textAlign: 'center' },
  title: { ...typo.title, color: colors.text, fontWeight: '700' },
  body: { padding: spacing.md, gap: spacing.md, width: '100%', maxWidth: contentMaxWidth, alignSelf: 'center' },
  bodyText: { ...typo.body, color: colors.text },
  small: { ...typo.small, color: colors.textSub },
  label: { ...typo.small, color: colors.textSub, fontWeight: '600' },
  quote: { padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.card, gap: spacing.xs },
  quoteItem: { paddingVertical: spacing.sm, gap: spacing.xs },
  section: { gap: spacing.md, paddingBottom: spacing.lg, borderBottomWidth: 1, borderBottomColor: colors.border },
  notice: { padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.card, gap: spacing.md },
  row: { flexDirection: 'row', gap: spacing.xs },
  flex: { flex: 1 },
  photo: { gap: spacing.sm },
  viewport: { overflow: 'hidden', backgroundColor: colors.border, borderRadius: radius.button },
  highlight: { position: 'absolute', borderColor: colors.primary },
});
