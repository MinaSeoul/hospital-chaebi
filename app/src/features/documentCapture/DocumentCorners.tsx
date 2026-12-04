import { useMemo, useRef } from 'react';
import { Image, PanResponder, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';
import type { LocalImage } from '../redaction/types';
import { moveDocumentCorner, type DocumentQuad } from './documentGeometry';
import { colors, typo } from '../../theme';

type Props = {
  image: LocalImage;
  quad: DocumentQuad;
  width: number;
  height: number;
  disabled?: boolean;
  onChange(quad: DocumentQuad): void;
  onDragging(value: boolean): void;
  onLoad(): void;
  onError(): void;
};

function Corner({ index, ...props }: Props & { index: number }) {
  const latest = useRef(props);
  latest.current = props;
  const start = useRef({ x: 0, y: 0 });
  const responder = useMemo(() => PanResponder.create({
    onStartShouldSetPanResponder: () => !latest.current.disabled,
    onMoveShouldSetPanResponder: () => !latest.current.disabled,
    onPanResponderTerminationRequest: () => false,
    onPanResponderGrant: () => {
      start.current = latest.current.quad[index];
      latest.current.onDragging(true);
    },
    onPanResponderMove: (_, gesture) => {
      const p = latest.current;
      p.onChange(moveDocumentCorner(p.quad, index, {
        x: start.current.x + gesture.dx / p.width, y: start.current.y + gesture.dy / p.height,
      }));
    },
    onPanResponderRelease: () => latest.current.onDragging(false),
    onPanResponderTerminate: () => latest.current.onDragging(false),
  }), [index]);
  const point = props.quad[index];
  return <View {...responder.panHandlers} accessible accessibilityRole="adjustable" accessibilityState={{ disabled: props.disabled }}
    accessibilityLabel={`${index + 1}번 문서 모서리`}
    accessibilityActions={[
      { name: 'left', label: '왼쪽' }, { name: 'right', label: '오른쪽' },
      { name: 'up', label: '위' }, { name: 'down', label: '아래' },
    ]}
    onAccessibilityAction={({ nativeEvent: { actionName } }) => {
      if (props.disabled) return;
      props.onChange(moveDocumentCorner(props.quad, index, {
        x: point.x + (actionName === 'left' ? -0.01 : actionName === 'right' ? 0.01 : 0),
        y: point.y + (actionName === 'up' ? -0.01 : actionName === 'down' ? 0.01 : 0),
      }));
    }} style={[styles.handle, { left: point.x * props.width + 2, top: point.y * props.height + 2 }]}>
    <View style={styles.dot}><Text style={styles.number}>{index + 1}</Text></View>
  </View>;
}

export function DocumentCorners(props: Props) {
  const { image, quad, width, height } = props;
  return <View style={styles.wrapper}>
    <View style={{ width: width + 48, height: height + 48 }}>
      <Image source={{ uri: image.uri }} resizeMode="stretch" style={{ position: 'absolute', left: 24, top: 24, width, height }}
        onLoad={props.onLoad} onError={props.onError}/>
      {quad.map((point, i) => {
        const next = quad[(i + 1) % 4];
        const dx = (next.x - point.x) * width, dy = (next.y - point.y) * height;
        const length = Math.hypot(dx, dy);
        return <View key={i} pointerEvents="none" style={[styles.edge, {
          width: length, left: 24 + (point.x + next.x) * width / 2 - length / 2,
          top: 24 + (point.y + next.y) * height / 2 - 1.5,
          transform: [{ rotate: `${Math.atan2(dy, dx)}rad` }],
        }]}/>;
      })}
      {quad.map((_, i) => <Corner key={i} {...props} index={i}/>)}
    </View>
  </View>;
}

const styles = StyleSheet.create({
  wrapper: { alignItems: 'center' },
  edge: { position: 'absolute', height: 3, backgroundColor: colors.primary },
  handle: { position: 'absolute', width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  dot: { width: 28, height: 28, borderRadius: 14, backgroundColor: colors.primary, borderWidth: 2,
    borderColor: 'white', alignItems: 'center', justifyContent: 'center' },
  number: { color: 'white', fontWeight: '700', fontSize: typo.small.fontSize },
});
