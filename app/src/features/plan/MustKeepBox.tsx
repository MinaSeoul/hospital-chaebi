import { StyleSheet, View, type StyleProp, type TextStyle } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { InfoBox } from '../../components/Blocks';
import { colors, radius, spacing, typo } from '../../theme';
import { emphasize } from './emphasis';

export interface MustKeepItem {
  key: string;
  text: string;
  /** 해당하는 경우에만 지키는 안내 (예: 당뇨약을 드시는 분) */
  condition?: string | null;
}

/** 안내문 문장 그대로, 언제·금지 표현만 굵게 */
export function EmphasizedText({ text, strongStyle }: { text: string; strongStyle?: StyleProp<TextStyle> }) {
  return <>{emphasize(text).map((s, i) => (s.strong ? <Text key={i} style={strongStyle ?? styles.strong}>{s.text}</Text> : s.text))}</>;
}

/**
 * ‘꼭 지켜 주세요’ 상자 (홈·일정 상세 공통). 경고 아이콘 옆에 제목, 본문은 아이콘 왼쪽 끝에서 시작한다.
 * 항목이 여럿이면 하나씩 흰 칸에 나누고, 칸 왼쪽에 번호를 두고 그 오른쪽에 대상(있을 때)과 본문을 쓴다.
 */
export function MustKeepBox({ items }: { items: MustKeepItem[] }) {
  if (!items.length) return null;
  const many = items.length > 1;
  return (
    <InfoBox tone="caution" icon="warning" title={many ? `꼭 지켜 주세요 · ${items.length}가지` : '꼭 지켜 주세요'}>
      {items.map((item, index) => many ? (
        <View key={item.key} style={styles.card} accessible
          accessibilityLabel={`${index + 1}번째. ${item.condition ? `해당하는 경우 ${item.condition}. ` : ''}${item.text}`}>
          <View style={[styles.number, item.condition ? styles.numberSmall : null]}><Text style={styles.numberText}>{index + 1}</Text></View>
          <View style={styles.cardBody}>
            {item.condition ? <Text style={styles.cardCondition}>{item.condition}</Text> : null}
            <Text style={styles.text}><EmphasizedText text={item.text} /></Text>
          </View>
        </View>
      ) : (
        <View key={item.key} style={styles.item}>
          <Text style={styles.text}><EmphasizedText text={item.text} /></Text>
          {item.condition ? <Text style={styles.condition}>해당하는 경우 · {item.condition}</Text> : null}
        </View>
      ))}
    </InfoBox>
  );
}

const styles = StyleSheet.create({
  item: { gap: 2 },
  text: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.caution },
  strong: { fontWeight: '800' },
  card: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs, padding: spacing.sm, borderRadius: radius.button, backgroundColor: colors.card },
  numberSmall: { marginTop: -1 },
  cardBody: { flex: 1, gap: 2 },
  // 번호 동그라미를 첫 줄(본문 29 / 대상 24) 가운데에 맞춘다
  number: { marginTop: 1.5, width: 26, height: 26, borderRadius: 13, backgroundColor: colors.caution, alignItems: 'center', justifyContent: 'center' },
  numberText: { fontSize: typo.small.fontSize, lineHeight: 20, fontWeight: '700', color: colors.onPrimary },
  cardCondition: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.text },
  condition: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.text },
});
