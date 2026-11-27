import { useEffect, useMemo, useRef, useState } from 'react';
import { Image, PanResponder, Pressable, ScrollView, StyleSheet, View, useWindowDimensions,  } from 'react-native';
import { AppText as Text } from '../../components/AppText';
import { colors, contentMaxWidth, fontSize, minTouchSize, radius, spacing } from '../../theme';
import type { BrushStroke, LocalImage, RedactionMask } from './types';
import { MaskLayer } from './MaskLayer';
type Props = {
    image: LocalImage;
    masks: RedactionMask[];
    onChange: (masks: RedactionMask[]) => void;
    onDrawingChange?: (drawing: boolean) => void;
};
const TAPE_THICKNESS = 0.025;
const LONG_PRESS_MS = 350;
const MOVE_TOLERANCE = 8;
const MIN_STROKE_LENGTH = 12;
const TAP_SLOP = 10;
const MIN_ZOOM = 1;
const MAX_ZOOM = 3;
function clamp01(value: number) {
    return Math.max(0, Math.min(1, value));
}
function distanceToSegment(px: number, py: number, ax: number, ay: number, bx: number, by: number) {
    const dx = bx - ax;
    const dy = by - ay;
    const lengthSquared = dx * dx + dy * dy;
    const t = lengthSquared ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / lengthSquared)) : 0;
    return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
}
export function RedactionCanvas({ image, masks, onChange, onDrawingChange }: Props) {
    const { width: windowWidth, height: windowHeight } = useWindowDimensions();
    const [zoom, setZoom] = useState(1);
    const [drawing, setDrawing] = useState(false);
    const [draft, setDraft] = useState<BrushStroke | null>(null);
    const [history, setHistory] = useState<RedactionMask[][]>([]);
    const start = useRef({ x: 0, y: 0 });
    const drawingRef = useRef(false);
    const movedRef = useRef(false);
    const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const viewportWidth = Math.max(240, Math.min(windowWidth, contentMaxWidth) - spacing.md * 2);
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
        drawingRef.current = value;
        setDrawing(value);
        onDrawingChange?.(value);
    };
    const clearTimer = () => {
        if (timerRef.current)
            clearTimeout(timerRef.current);
        timerRef.current = null;
    };
    useEffect(() => clearTimer, []);
    const panResponder = useMemo(() => {
        const pointOf = (locationX: number, locationY: number) => ({
            x: clamp01(locationX / canvasWidth),
            y: clamp01(locationY / canvasHeight),
        });
        const strokeTo = (x: number, y: number, id: string): BrushStroke => ({
            kind: 'stroke',
            id,
            x1: start.current.x,
            y1: start.current.y,
            x2: x,
            y2: y,
            thickness: TAPE_THICKNESS,
            source: 'manual',
        });
        const stop = () => {
            clearTimer();
            setDraft(null);
            if (drawingRef.current)
                setDrawingState(false);
        };
        return PanResponder.create({
            onStartShouldSetPanResponder: () => true,
            onPanResponderTerminationRequest: () => !drawingRef.current,
            onPanResponderGrant: (event) => {
                start.current = pointOf(event.nativeEvent.locationX, event.nativeEvent.locationY);
                movedRef.current = false;
                clearTimer();
                timerRef.current = setTimeout(() => {
                    timerRef.current = null;
                    if (movedRef.current)
                        return;
                    setDrawingState(true);
                    setDraft(strokeTo(start.current.x, start.current.y, 'draft'));
                }, LONG_PRESS_MS);
            },
            onPanResponderMove: (event, gesture) => {
                if (!drawingRef.current) {
                    if (Math.abs(gesture.dx) + Math.abs(gesture.dy) > MOVE_TOLERANCE) {
                        movedRef.current = true;
                        clearTimer();
                    }
                    return;
                }
                const { x, y } = pointOf(event.nativeEvent.locationX, event.nativeEvent.locationY);
                setDraft(strokeTo(x, y, 'draft'));
            },
            onPanResponderRelease: (event) => {
                const wasDrawing = drawingRef.current;
                const wasTap = !wasDrawing && !movedRef.current && timerRef.current !== null;
                stop();
                const { x, y } = pointOf(event.nativeEvent.locationX, event.nativeEvent.locationY);
                if (wasDrawing) {
                    const length = Math.hypot((x - start.current.x) * canvasWidth, (y - start.current.y) * canvasHeight);
                    if (length >= MIN_STROKE_LENGTH)
                        commit([...masks, strokeTo(x, y, `stroke-${Date.now()}`)]);
                    return;
                }
                if (!wasTap)
                    return;
                const px = x * canvasWidth;
                const py = y * canvasHeight;
                const tapped = [...masks].reverse().find((mask) => {
                    if (mask.kind === 'stroke') {
                        const distance = distanceToSegment(px, py, mask.x1 * canvasWidth, mask.y1 * canvasHeight, mask.x2 * canvasWidth, mask.y2 * canvasHeight);
                        return distance <= (mask.thickness * canvasWidth) / 2 + TAP_SLOP;
                    }
                    return x >= mask.x && x <= mask.x + mask.width && y >= mask.y && y <= mask.y + mask.height;
                });
                if (tapped)
                    commit(masks.filter((mask) => mask.id !== tapped.id));
            },
            onPanResponderTerminate: stop,
        });
    }, [canvasHeight, canvasWidth, masks, onChange, onDrawingChange]);
    const visibleMasks = draft ? [...masks, draft] : masks;
    const canUndo = history.length > 0;
    return (<View style={styles.wrapper}>
      <ScrollView horizontal bounces={false} scrollEnabled={!drawing && zoom > MIN_ZOOM} style={[styles.viewport, { width: viewportWidth }]} contentContainerStyle={zoom === 1 && styles.centered}>
        <ScrollView bounces={false} scrollEnabled={!drawing && zoom > MIN_ZOOM} nestedScrollEnabled style={{ maxHeight: baseHeight }}>
          <View style={{ width: canvasWidth, height: canvasHeight }} {...panResponder.panHandlers}>
            
            <View pointerEvents="none" style={[StyleSheet.absoluteFill, styles.clip]}>
              <Image source={{ uri: image.uri }} style={StyleSheet.absoluteFill} resizeMode="stretch"/>
              <MaskLayer masks={visibleMasks} width={canvasWidth} height={canvasHeight}/>
            </View>
          </View>
        </ScrollView>
      </ScrollView>

      <View style={styles.toolbar}>
        <Pressable accessibilityRole="button" accessibilityLabel="축소" disabled={zoom <= MIN_ZOOM} onPress={() => setZoom((value) => Math.max(MIN_ZOOM, value - 0.5))} style={[styles.tool, zoom <= MIN_ZOOM && styles.disabled]}>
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
