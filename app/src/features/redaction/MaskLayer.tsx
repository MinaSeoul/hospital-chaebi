import { memo } from 'react';
import { StyleSheet, View } from 'react-native';
import { brushPoints } from './brush';
import type { RedactionMask } from './types';
type Variant = 'black' | 'highlight';
export const MaskLayer = memo(function MaskLayer({ masks, width, height, variant = 'black', }: {
    masks: RedactionMask[];
    width: number;
    height: number;
    variant?: Variant;
}) {
    return (<>
      {masks.map((mask) => {
            const style = styles[variant];
            if (mask.kind === 'stroke') {
                const points = brushPoints(mask);
                const size = mask.thickness * width;
                return points.slice(1).map((point, i) => {
                    const ax = points[i].x * width;
                    const ay = points[i].y * height;
                    const dx = point.x * width - ax;
                    const dy = point.y * height - ay;
                    // Existing two-endpoint masks use a square-ended strip.
                    const distance = Math.hypot(dx, dy);
                    const length = mask.via ? distance + size : Math.max(distance, size);
                    return <View key={`${mask.id}-${i}`} style={[styles.base, style, {
                        left: ax + dx / 2 - length / 2, top: ay + dy / 2 - size / 2,
                        width: length, height: size, borderRadius: mask.via ? size / 2 : 0,
                        transform: [{ rotate: `${Math.atan2(dy, dx)}rad` }],
                    }]}/>;
                });
            }
            return (<View key={mask.id} style={[
                    styles.base,
                    style,
                    { left: mask.x * width, top: mask.y * height, width: mask.width * width, height: mask.height * height },
                ]}/>);
        })}
    </>);
});
const styles = StyleSheet.create({
    base: { position: 'absolute' },
    black: { backgroundColor: '#000000' },
    highlight: {
        backgroundColor: 'rgba(236, 72, 153, 0.18)',
        borderWidth: 2,
        borderStyle: 'dashed',
        borderColor: '#A61B5B',
    },
});
