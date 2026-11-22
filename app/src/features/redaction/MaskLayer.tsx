import { StyleSheet, View } from 'react-native';
import type { RedactionMask } from './types';
type Variant = 'black' | 'highlight' | 'draft';
export function MaskLayer({ masks, width, height, variant = 'black', }: {
    masks: RedactionMask[];
    width: number;
    height: number;
    variant?: Variant;
}) {
    return (<>
      {masks.map((mask) => {
            const style = mask.id === 'draft' ? styles.draft : styles[variant];
            if (mask.kind === 'stroke') {
                const ax = mask.x1 * width;
                const ay = mask.y1 * height;
                const bx = mask.x2 * width;
                const by = mask.y2 * height;
                const size = mask.thickness * width;
                const length = Math.max(Math.hypot(bx - ax, by - ay), mask.id === 'draft' ? size : 0);
                return (<View key={mask.id} style={[
                        styles.base,
                        style,
                        {
                            left: (ax + bx) / 2 - length / 2,
                            top: (ay + by) / 2 - size / 2,
                            width: length,
                            height: size,
                            transform: [{ rotate: `${Math.atan2(by - ay, bx - ax)}rad` }],
                        },
                    ]}/>);
            }
            return (<View key={mask.id} style={[
                    styles.base,
                    style,
                    { left: mask.x * width, top: mask.y * height, width: mask.width * width, height: mask.height * height },
                ]}/>);
        })}
    </>);
}
const styles = StyleSheet.create({
    base: { position: 'absolute' },
    black: { backgroundColor: '#000000' },
    highlight: {
        backgroundColor: 'rgba(255, 214, 0, 0.35)',
        borderWidth: 2,
        borderStyle: 'dashed',
        borderColor: '#D98E00',
    },
    draft: { backgroundColor: 'rgba(0, 0, 0, 0.6)' },
});
