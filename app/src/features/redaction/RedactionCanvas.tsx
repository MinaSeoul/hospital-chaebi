import { useRef, useState } from 'react';
import { type GestureResponderEvent, Image, Pressable, ScrollView, StyleSheet, View, useWindowDimensions } from 'react-native';
import { AppText as Text } from '../../components/AppText';
import { colors, contentMaxWidth, fontSize, minTouchSize, radius, spacing } from '../../theme';
import type { BrushPoint, BrushStroke, LocalImage, RedactionMask } from './types';
import { brushStroke, hitsMask } from './brush';
import { MaskLayer } from './MaskLayer';
type Props = {
    image: LocalImage;
    masks: RedactionMask[];
    onChange: (masks: RedactionMask[]) => void;
    onDrawingChange?: (drawing: boolean) => void;
};
const BRUSH_WIDTH = 18;
const TAP_SLOP = 4;
const MIN_ZOOM = 1;
const MAX_ZOOM = 3;
function clamp01(value: number) {
    return Math.max(0, Math.min(1, value));
}
export function RedactionCanvas({ image, masks, onChange, onDrawingChange }: Props) {
    const { width: windowWidth, height: windowHeight } = useWindowDimensions();
    const [zoom, setZoom] = useState(1);
    const [draft, setDraft] = useState<BrushStroke | null>(null);
    const [history, setHistory] = useState<RedactionMask[][]>([]);
    const [mode, setMode] = useState<'draw' | 'erase' | 'move'>('draw');
    const gesture = useRef<{
        points: BrushPoint[]; pageX: number; pageY: number; moved: boolean;
    } | null>(null);
    const viewportWidth = Math.min(windowWidth, contentMaxWidth) - (windowWidth < 380 ? spacing.md : spacing.lg) * 2;
    const aspect = image.height / image.width;
    const baseWidth = Math.min(viewportWidth, (windowHeight * 0.38) / aspect);
    const baseHeight = baseWidth * aspect;
    const canvasWidth = baseWidth * zoom;
    const canvasHeight = baseHeight * zoom;
    const commit = (next: RedactionMask[]) => {
        setHistory((items) => [...items, masks]);
        onChange(next);
    };
    const setDrawingState = (value: boolean) => {
        onDrawingChange?.(value);
    };
    const startStroke = ({ nativeEvent: e }: GestureResponderEvent) => {
        const first = { x: clamp01(e.locationX / canvasWidth), y: clamp01(e.locationY / canvasHeight) };
        gesture.current = { points: [first], pageX: e.pageX, pageY: e.pageY, moved: false };
        setDrawingState(true);
        if (mode === 'draw') setDraft(brushStroke([first], BRUSH_WIDTH / canvasWidth, 'draft'));
        return true;
    };
    const sample = ({ nativeEvent: e }: GestureResponderEvent, final = false) => {
        const current = gesture.current;
        if (!current) return;
        const dx = e.pageX - current.pageX;
        const dy = e.pageY - current.pageY;
        if (Math.hypot(dx, dy) > TAP_SLOP) current.moved = true;
        const first = current.points[0];
        const next = { x: clamp01(first.x + dx / canvasWidth), y: clamp01(first.y + dy / canvasHeight) };
        const last = current.points[current.points.length - 1];
        const distance = Math.hypot((next.x - last.x) * canvasWidth, (next.y - last.y) * canvasHeight);
        if (distance === 0 || (!final && distance < 2)) return;
        current.points.push(next);
        if (!final && mode === 'draw') setDraft(brushStroke(current.points, BRUSH_WIDTH / canvasWidth, 'draft'));
    };
    const stop = () => {
        gesture.current = null;
        setDraft(null);
        setDrawingState(false);
    };
    const finish = (event: GestureResponderEvent) => {
        const current = gesture.current;
        if (!current) return;
        sample(event, true);
        if (mode === 'erase' && !current.moved) {
            const tapped = [...masks].reverse().find(mask => hitsMask(mask, current.points[0], canvasWidth, canvasHeight));
            if (tapped) commit(masks.filter(mask => mask.id !== tapped.id));
        } else if (mode === 'draw') {
            commit([...masks, brushStroke(current.points, BRUSH_WIDTH / canvasWidth, `stroke-${Date.now()}`)]);
        }
        stop();
    };
    const canUndo = history.length > 0;
    return (<View style={styles.wrapper}>
      <View style={styles.toolbar}>
        {([['draw', '가리기'], ['erase', '가림 지우기'], ['move', '사진 이동']] as const).map(([value, label]) => (
          <Pressable key={value} accessibilityRole="button" accessibilityLabel={label}
            accessibilityState={{ selected: mode === value }} onPress={() => setMode(value)}
            style={[styles.tool, mode === value && styles.selected]}>
            <Text style={[styles.toolText, mode === value && styles.selectedText]}>{label}{mode === value ? ' ✓' : ''}</Text>
          </Pressable>
        ))}
      </View>
      <Text style={styles.modeHint} accessibilityLiveRegion="polite">{mode === 'draw' ? '가릴 곳에 손가락으로 선을 그어 주세요.'
        : mode === 'erase' ? '잘못 가린 곳을 한 번 눌러 지워 주세요.'
        : zoom > 1 ? '사진을 밀어서 보고 싶은 곳으로 옮겨 주세요.' : '아래의 크게 보기를 누르면 사진을 밀어서 볼 수 있어요.'}</Text>
      <View style={styles.toolbar}>
        <Pressable accessibilityRole="button" accessibilityLabel="작게 보기" accessibilityState={{ disabled: zoom <= MIN_ZOOM }} disabled={zoom <= MIN_ZOOM} onPress={() => setZoom(value => Math.max(MIN_ZOOM, value - 0.5))} style={[styles.tool, zoom <= MIN_ZOOM && styles.disabled]}>
          <Text style={styles.toolText}>작게 보기</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel="크게 보기" accessibilityState={{ disabled: zoom >= MAX_ZOOM }} disabled={zoom >= MAX_ZOOM} onPress={() => setZoom(value => Math.min(MAX_ZOOM, value + 0.5))} style={[styles.tool, zoom >= MAX_ZOOM && styles.disabled]}>
          <Text style={styles.toolText}>크게 보기</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel="되돌리기" accessibilityState={{ disabled: !canUndo }} onPress={() => {
            const previous = history.at(-1);
            if (!previous) return;
            setHistory(items => items.slice(0, -1));
            onChange(previous);
        }} disabled={!canUndo} style={[styles.tool, !canUndo && styles.disabled]}>
          <Text style={styles.toolText}>되돌리기</Text>
        </Pressable>
      </View>
      <ScrollView horizontal bounces={false} scrollEnabled={mode === 'move' && zoom > MIN_ZOOM} style={[styles.viewport, { width: viewportWidth }]} contentContainerStyle={zoom === 1 && styles.centered}>
        <ScrollView bounces={false} scrollEnabled={mode === 'move' && zoom > MIN_ZOOM} nestedScrollEnabled
          style={{ maxHeight: baseHeight, width: canvasWidth, flexGrow: 0, flexShrink: 0 }}>
          <View style={{ width: canvasWidth, height: canvasHeight }}
            onStartShouldSetResponder={() => mode !== 'move'}
            onResponderGrant={startStroke} onResponderMove={sample} onResponderRelease={finish}
            onResponderTerminationRequest={() => false} onResponderTerminate={stop}>
            
            <View pointerEvents="none" style={[StyleSheet.absoluteFill, styles.clip]}>
              <Image source={{ uri: image.uri }} style={StyleSheet.absoluteFill} resizeMode="stretch"/>
              <MaskLayer masks={masks} width={canvasWidth} height={canvasHeight}/>
              {draft && <MaskLayer masks={[draft]} width={canvasWidth} height={canvasHeight}/>}
            </View>
          </View>
        </ScrollView>
      </ScrollView>
    </View>);
}
const styles = StyleSheet.create({
    wrapper: { gap: spacing.sm },
    viewport: { alignSelf: 'center', backgroundColor: '#DDE2E8', borderRadius: radius.button },
    centered: { flexGrow: 1, justifyContent: 'center' },
    clip: { overflow: 'hidden' },
    toolbar: { flexDirection: 'row', gap: spacing.xs },
    modeHint: { color: colors.text, fontSize: fontSize.body, lineHeight: 25 },
    selected: { backgroundColor: colors.primary, borderColor: colors.primary },
    selectedText: { color: colors.onPrimary },
    tool: {
        flex: 1,
        minHeight: minTouchSize + 8,
        borderRadius: radius.button,
        borderWidth: 1,
        borderColor: colors.border,
        backgroundColor: colors.card,
        alignItems: 'center',
        justifyContent: 'center',
        gap: 2,
        paddingVertical: 6,
    },
    toolText: { color: colors.text, fontSize: fontSize.caption, fontWeight: '700', textAlign: 'center' },
    disabled: { opacity: 0.4 },
});
