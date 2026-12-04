import { type ComponentRef, useRef, useState } from 'react';
import { type GestureResponderEvent, Image, Modal, Pressable, ScrollView, type StyleProp, StyleSheet, View, type ViewStyle, useWindowDimensions } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppText as Text } from '../../components/AppText';
import { Button } from '../../components/Button';
import { Icon, type IconName } from '../../components/Icon';
import { colors, contentMaxWidth, minTouchSize, radius, spacing, typo } from '../../theme';
import type { BrushPoint, LocalImage, RedactionMask } from './types';
import { brushStroke, rectFromPoints } from './brush';
import { clampOffset, pinchOffset, pinchZoom } from './pinch';
import { MaskLayer } from './MaskLayer';

type Props = {
    image: LocalImage;
    masks: RedactionMask[];
    onChange: (masks: RedactionMask[]) => void;
    onDrawingChange?: (drawing: boolean) => void;
};

/** box: 네모 상자로 감싸 가리기 · pen: 손가락으로 칠해 가리기 */
type Tool = 'box' | 'pen';

const BRUSH_WIDTH = 18;
const TAP_SLOP = 4;
/** 이보다 작은 네모는 실수로 보고 만들지 않는다(화면 기준 px). */
const MIN_BOX = 12;
const MIN_ZOOM = 1;
const MAX_ZOOM = 4;
const DARK = '#101C18';

function clamp01(value: number) {
    return Math.max(0, Math.min(1, value));
}

/** 두 손가락 확대 동작. mid는 화면 좌표, nx·ny는 두 손가락 가운데가 사진의 어디(0~1)인지. */
type PinchEvent =
    | { phase: 'start' | 'move'; distance: number; midX: number; midY: number; nx: number; ny: number }
    | { phase: 'end' };

/** 사진 위에 네모 상자·펜으로 가림을 그리는 면. 크기(width)만 받아 작은 화면과 전체화면에서 함께 쓴다. */
function DrawSurface({ image, masks, width, tool, onCommit, onDrawingChange, onPinch }: {
    image: LocalImage;
    masks: RedactionMask[];
    width: number;
    tool: Tool;
    onCommit: (next: RedactionMask[]) => void;
    onDrawingChange?: (drawing: boolean) => void;
    onPinch?: (event: PinchEvent) => void;
}) {
    const height = width * (image.height / image.width);
    const [draft, setDraft] = useState<RedactionMask | null>(null);
    const gesture = useRef<{ points: BrushPoint[]; pageX: number; pageY: number } | null>(null);
    const pinching = useRef(false);

    const draftOf = (points: BrushPoint[], id: string): RedactionMask | null => tool === 'pen'
        ? brushStroke(points, BRUSH_WIDTH / width, id)
        : rectFromPoints(points[0], points[points.length - 1], id, MIN_BOX / width, MIN_BOX / height);

    const start = ({ nativeEvent: e }: GestureResponderEvent) => {
        const first = { x: clamp01(e.locationX / width), y: clamp01(e.locationY / height) };
        gesture.current = { points: [first], pageX: e.pageX, pageY: e.pageY };
        onDrawingChange?.(true);
        if (tool === 'pen') setDraft(draftOf([first], 'draft'));
        return true;
    };
    const sample = (event: GestureResponderEvent, final = false) => {
        const e = event.nativeEvent;
        // 손가락이 둘이면 그리지 않고 확대로 본다. 그리던 선은 버린다.
        if (onPinch && e.touches.length >= 2) {
            const [a, b] = e.touches;
            const info = {
                distance: Math.hypot(a.pageX - b.pageX, a.pageY - b.pageY),
                midX: (a.pageX + b.pageX) / 2, midY: (a.pageY + b.pageY) / 2,
                nx: clamp01((a.locationX + b.locationX) / 2 / width), ny: clamp01((a.locationY + b.locationY) / 2 / height),
            };
            if (!pinching.current) {
                pinching.current = true;
                gesture.current = null;
                setDraft(null);
                onPinch({ phase: 'start', ...info });
            } else {
                onPinch({ phase: 'move', ...info });
            }
            return;
        }
        if (pinching.current) return;
        const current = gesture.current;
        if (!current) return;
        const first = current.points[0];
        const next = {
            x: clamp01(first.x + (e.pageX - current.pageX) / width),
            y: clamp01(first.y + (e.pageY - current.pageY) / height),
        };
        const last = current.points[current.points.length - 1];
        const distance = Math.hypot((next.x - last.x) * width, (next.y - last.y) * height);
        if (distance === 0 || (!final && distance < 2)) return;
        current.points.push(next);
        if (!final) setDraft(draftOf(current.points, 'draft'));
    };
    const stop = () => {
        if (pinching.current) onPinch?.({ phase: 'end' });
        pinching.current = false;
        gesture.current = null;
        setDraft(null);
        onDrawingChange?.(false);
    };
    const finish = (event: GestureResponderEvent) => {
        if (pinching.current) { stop(); return; }
        const current = gesture.current;
        if (!current) return;
        sample(event, true);
        const made = draftOf(current.points, `${tool === 'pen' ? 'stroke' : 'box'}-${Date.now()}`);
        if (made) onCommit([...masks, made]);
        stop();
    };

    return (<View style={{ width, height }}
      onStartShouldSetResponder={() => true}
      onResponderGrant={start} onResponderMove={sample} onResponderRelease={finish}
      onResponderTerminationRequest={() => false} onResponderTerminate={stop}>
      <View pointerEvents="none" style={[StyleSheet.absoluteFill, styles.clip]}>
        <Image source={{ uri: image.uri }} style={StyleSheet.absoluteFill} resizeMode="stretch"/>
        <MaskLayer masks={masks} width={width} height={height}/>
        {draft && <MaskLayer masks={[draft]} width={width} height={height} variant={tool === 'box' ? 'highlight' : 'black'}/>}
      </View>
    </View>);
}

function ToolButton({ icon, label, selected, disabled, dark, onPress }: {
    icon: IconName;
    label: string;
    selected?: boolean;
    disabled?: boolean;
    dark?: boolean;
    onPress: () => void;
}) {
    const color = selected ? colors.onPrimary : dark ? '#FFFFFF' : colors.text;
    return (<Pressable accessibilityRole="button" accessibilityLabel={label}
      accessibilityState={{ selected: !!selected, disabled: !!disabled }} disabled={disabled} onPress={onPress}
      style={[styles.tool, dark && styles.toolDark, selected && styles.selected, disabled && styles.disabled]}>
      <Icon name={icon} size={26} color={color}/>
      <Text style={[styles.toolText, { color }]}>{label}</Text>
    </Pressable>);
}

export function RedactionCanvas({ image, masks, onChange, onDrawingChange }: Props) {
    const { width: windowWidth, height: windowHeight } = useWindowDimensions();
    const [tool, setTool] = useState<Tool>('box');
    const [history, setHistory] = useState<RedactionMask[][]>([]);
    const [full, setFull] = useState(false);
    const [zoom, setZoom] = useState(MIN_ZOOM);

    const viewportWidth = Math.min(windowWidth, contentMaxWidth) - (windowWidth < 380 ? spacing.md : 20) * 2;
    const aspect = image.height / image.width;
    const baseWidth = Math.min(viewportWidth, (windowHeight * 0.45) / aspect);

    const commit = (next: RedactionMask[]) => {
        setHistory((items) => [...items, masks]);
        onChange(next);
    };
    const undo = () => {
        const previous = history.at(-1);
        if (!previous) return;
        setHistory((items) => items.slice(0, -1));
        onChange(previous);
    };
    const canUndo = history.length > 0;
    const drawTool = tool;
    const manual = masks.filter((mask) => mask.source === 'manual');
    const closeFull = () => setFull(false);

    return (<View style={styles.wrapper}>
      <View style={styles.toolbar}>
        <ToolButton icon="crop-square" label="네모 상자" selected={drawTool === 'box'} onPress={() => setTool('box')}/>
        <ToolButton icon="brush" label="펜으로 칠하기" selected={drawTool === 'pen'} onPress={() => setTool('pen')}/>
        <ToolButton icon="undo" label="되돌리기" disabled={!canUndo} onPress={undo}/>
      </View>
      <Text style={styles.modeHint} accessibilityLiveRegion="polite">
        {drawTool === 'box' ? '가릴 곳을 손가락으로 끌어서 네모로 감싸 주세요.' : '가릴 곳 위를 손가락으로 문질러 주세요.'}
        {' 두 손가락을 벌리면 사진이 커져요.'}
      </Text>
      <Pressable accessibilityRole="button" accessibilityLabel="전체화면으로 가리기" onPress={() => setFull(true)} style={styles.fullButton}>
        <Icon name="open-in-full" size={18} color={colors.primary}/>
        <Text style={styles.fullText}>눌러서 전체화면으로 가리기</Text>
      </Pressable>
      <ZoomView image={image} masks={masks} tool={drawTool} zoom={zoom} setZoom={setZoom} baseWidth={baseWidth}
        style={[styles.viewport, { width: viewportWidth, height: baseWidth * aspect }]} onCommit={commit} onDrawingChange={onDrawingChange}/>
      {zoom > MIN_ZOOM ? (
        <Pressable accessibilityRole="button" accessibilityLabel="사진을 원래 크기로" hitSlop={8} onPress={() => setZoom(MIN_ZOOM)} style={styles.resetZoom}>
          <Icon name="zoom-out-map" size={18} color={colors.primary}/>
          <Text style={styles.fullText}>원래 크기로 보기</Text>
        </Pressable>
      ) : null}

      <View style={styles.summary}>
        <View style={styles.summaryRow}>
          <Icon name="verified-user" size={22} color={colors.primary}/>
          <Text style={styles.summaryText}>{manual.length > 0 ? `${manual.length}곳을 추가로 가렸어요` : '추가로 가린 곳이 없어요'}</Text>
          {manual.length > 0 ? (
            <Pressable accessibilityRole="button" accessibilityLabel="직접 가린 곳 모두 지우기" hitSlop={8}
              onPress={() => commit(masks.filter((mask) => mask.source !== 'manual'))}>
              <Text style={styles.clearText}>가림 모두 지우기</Text>
            </Pressable>
          ) : null}
        </View>
        {manual.length > 0 ? (
          <View style={styles.chips}>
            {manual.map((mask, index) => (
              <Pressable key={mask.id} accessibilityRole="button" accessibilityLabel={`직접 가린 곳 ${index + 1} 지우기`}
                onPress={() => commit(masks.filter((item) => item.id !== mask.id))} style={styles.chip}>
                <Text style={styles.chipText}>직접 가린 곳 {index + 1}</Text>
                <Icon name="close" size={18} color={colors.caution}/>
              </Pressable>
            ))}
          </View>
        ) : null}
      </View>

      <Modal visible={full} animationType="slide" presentationStyle="fullScreen" statusBarTranslucent onRequestClose={closeFull}>
        <FullScreenRedaction image={image} masks={masks} tool={tool} setTool={setTool} canUndo={canUndo} undo={undo}
          onCommit={commit} onClose={closeFull}/>
      </Modal>
    </View>);
}

/** 두 손가락을 벌리고 오므려 확대·축소하고, 두 손가락을 옮겨 사진을 밀어 볼 수 있는 가림 면. 작은 화면과 전체화면에서 함께 쓴다. */
function ZoomView({ image, masks, tool, zoom, setZoom, baseWidth, style, onCommit, onDrawingChange }: {
    image: LocalImage;
    masks: RedactionMask[];
    tool: Tool;
    zoom: number;
    setZoom: (zoom: number) => void;
    /** 배율 1일 때 사진의 너비. 없으면 이 면의 너비에 맞춘다. */
    baseWidth?: number;
    style: StyleProp<ViewStyle>;
    onCommit: (next: RedactionMask[]) => void;
    onDrawingChange?: (drawing: boolean) => void;
}) {
    const [view, setView] = useState({ width: 0, height: 0 });
    const aspect = image.height / image.width;
    const width = (baseWidth ?? view.width) * zoom;
    const horizontal = useRef<ComponentRef<typeof ScrollView>>(null);
    const vertical = useRef<ComponentRef<typeof ScrollView>>(null);
    const offset = useRef({ x: 0, y: 0 });
    const pending = useRef<{ x: number; y: number } | null>(null);
    const pinch = useRef<{ zoom: number; distance: number; midX: number; midY: number; nx: number; ny: number; vx: number; vy: number } | null>(null);

    // 사진이 면보다 작으면 가운데에 놓이므로, 사진 위 점이 화면 어디인지 계산할 때 그 여백을 더한다.
    const leftGap = (w: number) => Math.max(0, (view.width - w) / 2);
    const topGap = (w: number) => Math.max(0, (view.height - w * aspect) / 2);
    const applyPending = () => {
        const target = pending.current;
        if (!target) return;
        horizontal.current?.scrollTo({ x: target.x, animated: false });
        vertical.current?.scrollTo({ y: target.y, animated: false });
    };
    const onPinch = (event: PinchEvent) => {
        if (event.phase === 'end') { pinch.current = null; pending.current = null; return; }
        if (event.phase === 'start') {
            pinch.current = {
                zoom, distance: event.distance, midX: event.midX, midY: event.midY, nx: event.nx, ny: event.ny,
                vx: event.nx * width + leftGap(width) - offset.current.x,
                vy: event.ny * width * aspect + topGap(width) - offset.current.y,
            };
            return;
        }
        const start = pinch.current;
        if (!start) return;
        const next = pinchZoom(start.zoom, start.distance, event.distance, MIN_ZOOM, MAX_ZOOM);
        const w = (baseWidth ?? view.width) * next;
        const h = w * aspect;
        // 두 손가락 가운데 점이 손가락을 따라가도록(확대하면서 손가락을 옮기면 사진도 함께 움직이도록) 스크롤을 맞춘다.
        const x = clampOffset(pinchOffset(start.nx, w, start.vx + (event.midX - start.midX)) + leftGap(w), Math.max(w, view.width), view.width);
        const y = clampOffset(pinchOffset(start.ny, h, start.vy + (event.midY - start.midY)) + topGap(w), Math.max(h, view.height), view.height);
        pending.current = { x, y };
        setZoom(next);
        applyPending();
    };

    return (<View style={style} onLayout={(e) => setView(e.nativeEvent.layout)}>
      <ScrollView ref={horizontal} horizontal bounces={false} scrollEnabled={false}
        scrollEventThrottle={16} onScroll={(e) => { offset.current.x = e.nativeEvent.contentOffset.x; }}
        onContentSizeChange={applyPending} contentContainerStyle={styles.zoomCenter}>
        <ScrollView ref={vertical} bounces={false} scrollEnabled={false} nestedScrollEnabled
          scrollEventThrottle={16} onScroll={(e) => { offset.current.y = e.nativeEvent.contentOffset.y; }}
          onContentSizeChange={applyPending} style={{ width, height: view.height }} contentContainerStyle={styles.zoomCenter}>
          <DrawSurface image={image} masks={masks} width={width} tool={tool} onCommit={onCommit} onDrawingChange={onDrawingChange} onPinch={onPinch}/>
        </ScrollView>
      </ScrollView>
    </View>);
}

/**
 * 사진을 화면 가득 크게 보면서 가린다. 버튼은 꼭 필요한 것만 글자와 함께 크게 둔다:
 * 가리는 방법(네모 상자 · 펜) 고르기, 되돌리기, 가림 완료. 확대는 두 손가락으로 한다.
 */
function FullScreenRedaction({ image, masks, tool, setTool, canUndo, undo, onCommit, onClose }: {
    image: LocalImage;
    masks: RedactionMask[];
    tool: Tool;
    setTool: (tool: Tool) => void;
    canUndo: boolean;
    undo: () => void;
    onCommit: (next: RedactionMask[]) => void;
    onClose: () => void;
}) {
    const insets = useSafeAreaInsets();
    const [zoom, setZoom] = useState(MIN_ZOOM);
    const [drawing, setDrawing] = useState(false);
    const hint = tool === 'box' ? '가릴 곳을 손가락으로 끌어서 네모로 감싸 주세요.' : '가릴 곳 위를 손가락으로 문질러 주세요.';

    return (<View style={[styles.fullRoot, { paddingTop: insets.top, paddingBottom: Math.max(insets.bottom, spacing.sm) }]}>
      <View style={styles.fullHeader}>
        <Pressable accessibilityRole="button" accessibilityLabel="전체화면 닫기" hitSlop={12} onPress={onClose} style={styles.headerIcon}>
          <Icon name="close" size={28} color="#FFFFFF"/>
        </Pressable>
        <Text accessibilityRole="header" style={styles.fullTitle}>사진 크게 가리기</Text>
        <View style={styles.headerIcon}/>
      </View>
      <ZoomView image={image} masks={masks} tool={tool} zoom={zoom} setZoom={setZoom} style={styles.fullBody}
        onCommit={onCommit} onDrawingChange={setDrawing}/>
      <Text style={styles.fullHint} accessibilityLiveRegion="polite">{hint}{'\n'}두 손가락을 벌리면 사진이 커져요.</Text>
      <View style={styles.fullTools}>
        <ToolButton dark icon="crop-square" label="네모 상자" selected={tool === 'box'} onPress={() => setTool('box')}/>
        <ToolButton dark icon="brush" label="펜으로 칠하기" selected={tool === 'pen'} onPress={() => setTool('pen')}/>
        <ToolButton dark icon="undo" label="되돌리기" disabled={!canUndo} onPress={undo}/>
      </View>
      <View style={styles.fullDone}>
        <Button label="가림 완료" icon="check-circle" size="large" disabled={drawing} onPress={onClose}/>
      </View>
    </View>);
}

const styles = StyleSheet.create({
    wrapper: { gap: spacing.sm },
    viewport: { alignSelf: 'center', backgroundColor: '#DDE2E8', borderRadius: radius.button, overflow: 'hidden' },
    zoomCenter: { flexGrow: 1, justifyContent: 'center', alignItems: 'center' },
    resetZoom: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, minHeight: 40 },
    clip: { overflow: 'hidden' },
    toolbar: { flexDirection: 'row', gap: spacing.xs },
    modeHint: { ...typo.body, color: colors.text },
    fullButton: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, minHeight: minTouchSize, borderRadius: radius.button, backgroundColor: colors.primarySoft },
    fullText: { ...typo.small, fontWeight: '700', color: colors.primary },
    summary: { gap: spacing.sm, paddingTop: spacing.xs },
    summaryRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
    summaryText: { flex: 1, ...typo.body, fontWeight: '700', color: colors.text },
    clearText: { ...typo.small, fontWeight: '700', color: colors.primary, textDecorationLine: 'underline' },
    chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
    chip: { flexDirection: 'row', alignItems: 'center', gap: 4, minHeight: 40, paddingLeft: 12, paddingRight: 10, borderRadius: radius.chip, backgroundColor: colors.cautionBg, borderWidth: 1, borderColor: colors.cautionBorder },
    chipText: { ...typo.small, fontWeight: '700', color: colors.caution },
    selected: { backgroundColor: colors.primary, borderColor: colors.primary },
    tool: {
        flex: 1,
        minHeight: 68,
        borderRadius: radius.button,
        borderWidth: 1,
        borderColor: colors.border,
        backgroundColor: colors.card,
        alignItems: 'center',
        justifyContent: 'center',
        gap: 2,
        paddingVertical: 6,
    },
    toolDark: { backgroundColor: '#1C2B26', borderColor: '#2E403A' },
    toolText: { fontSize: typo.small.fontSize, lineHeight: 20, fontWeight: '700', textAlign: 'center' },
    disabled: { opacity: 0.4 },
    fullRoot: { flex: 1, backgroundColor: DARK },
    fullHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: spacing.md, paddingVertical: spacing.xs },
    headerIcon: { width: minTouchSize, height: minTouchSize, alignItems: 'center', justifyContent: 'center' },
    fullTitle: { ...typo.heading, fontWeight: '700', color: '#FFFFFF' },
    fullBody: { flex: 1 },
    fullHint: { ...typo.small, color: '#C9D8D2', textAlign: 'center', paddingHorizontal: spacing.md, paddingTop: spacing.sm },
    fullTools: { flexDirection: 'row', gap: spacing.xs, paddingHorizontal: spacing.sm, paddingTop: spacing.sm },
    fullDone: { paddingHorizontal: spacing.md, paddingTop: spacing.sm },
});
