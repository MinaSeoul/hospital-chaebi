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
    const [moveMode, setMoveMode] = useState(false);
    const gesture = useRef<{
        points: BrushPoint[]; pageX: number; pageY: number; moved: boolean;
    } | null>(null);
    const viewportWidth = Math.min(windowWidth, contentMaxWidth) - (windowWidth < 380 ? spacing.md : spacing.lg) * 2;
    const aspect = image.height / image.width;
    const baseWidth = Math.min(viewportWidth, (windowHeight * 0.6) / aspect);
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
        setDraft(brushStroke([first], BRUSH_WIDTH / canvasWidth, 'draft'));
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
        if (!final) setDraft(brushStroke(current.points, BRUSH_WIDTH / canvasWidth, 'draft'));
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
        const tapped = !current.moved && [...masks].reverse().find(mask =>
            hitsMask(mask, current.points[0], canvasWidth, canvasHeight));
        if (tapped) commit(masks.filter(mask => mask.id !== tapped.id));
        else commit([...masks, brushStroke(current.points, BRUSH_WIDTH / canvasWidth, `stroke-${Date.now()}`)]);
        stop();
    };
    const canUndo = history.length > 0;
    return (<View style={styles.wrapper}>
      <ScrollView horizontal bounces={false} scrollEnabled={moveMode && zoom > MIN_ZOOM} style={[styles.viewport, { width: viewportWidth }]} contentContainerStyle={zoom === 1 && styles.centered}>
        <ScrollView bounces={false} scrollEnabled={moveMode && zoom > MIN_ZOOM} nestedScrollEnabled style={{ maxHeight: baseHeight }}>
          <View style={{ width: canvasWidth, height: canvasHeight }}
            onStartShouldSetResponder={() => !moveMode}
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

      {zoom > MIN_ZOOM && <Pressable accessibilityRole="button" accessibilityState={{ selected: moveMode }}
        onPress={() => setMoveMode(value => !value)} style={styles.tool}>
        <Text style={styles.toolText}>{moveMode ? '다시 그리기' : '확대한 사진 이동하기'}</Text>
      </Pressable>}
      <View style={styles.toolbar}>
        <Pressable accessibilityRole="button" accessibilityLabel="축소" disabled={zoom <= MIN_ZOOM} onPress={() => { if (zoom <= 1.5) setMoveMode(false); setZoom(value => Math.max(MIN_ZOOM, value - 0.5)); }} style={[styles.tool, zoom <= MIN_ZOOM && styles.disabled]}>
          <Text style={styles.toolIcon}>−</Text>
          <Text style={styles.toolText}>작게</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel="확대" disabled={zoom >= MAX_ZOOM} onPress={() => setZoom((value) => Math.min(MAX_ZOOM, value + 0.5))} style={[styles.tool, zoom >= MAX_ZOOM && styles.disabled]}>
          <Text style={styles.toolIcon}>＋</Text>
          <Text style={styles.toolText}>크게</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel="되돌리기" onPress={() => {
            const previous = history.at(-1);
            if (!previous)
                return;
            setHistory((items) => items.slice(0, -1));
            onChange(previous);
        }} disabled={!canUndo} style={[styles.tool, styles.undo, !canUndo && styles.disabled]}>
          <Text style={styles.toolIcon}>↩︎</Text>
          <Text style={styles.toolText}>되돌리기</Text>
        </Pressable>
      </View>
    </View>);
}
const styles = StyleSheet.create({
    wrapper: { gap: spacing.sm },
    viewport: { alignSelf: 'center', backgroundColor: '#DDE2E8', borderRadius: radius.button },
    centered: { flexGrow: 1, justifyContent: 'center' },
    clip: { overflow: 'hidden' },
    toolbar: { flexDirection: 'row', gap: spacing.xs },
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
    toolIcon: { color: colors.primary, fontSize: 22, fontWeight: '700', lineHeight: 26 },
    toolText: { color: colors.textSub, fontSize: fontSize.caption, fontWeight: '700' },
    undo: { marginLeft: spacing.xs },
    disabled: { opacity: 0.4 },
});
