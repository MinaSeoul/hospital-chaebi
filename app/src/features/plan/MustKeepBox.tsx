import { StyleSheet, View, type StyleProp, type TextStyle } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { InfoBox } from '../../components/Blocks';
import { colors, radius, spacing, typo } from '../../theme';
import { emphasize, type EmphasisKind } from './emphasis';
import type { PlainGuide } from '../../api/plainGuides';
import { OriginalToggle, originalStyles, useOpenSet } from './OriginalToggle';
import { tidyText } from './tidyText';
import { ConditionLine } from './ConditionLine';
import { instructionPresentation } from './conditionText';

export interface MustKeepItem {
  key: string;
  text: string;
  /** 해당하는 경우에만 지키는 안내 (예: 당뇨약을 드시는 분) */
  condition?: string | null;
}

/**
 * 안내문 문장 그대로, 언제·금지 표현만 굵게.
 * `kindStyles`를 주면 종류(언제·금지·짚어 둘 말)마다 다른 모양을 쓴다. 값이 null이면 그 종류는 강조하지 않는다.
 */
export function EmphasizedText({ text, strongStyle, kindStyles }: {
  text: string;
  strongStyle?: StyleProp<TextStyle>;
  kindStyles?: Partial<Record<EmphasisKind, StyleProp<TextStyle> | null>>;
}) {
  return <>{emphasize(text).map((s, i) => {
    if (!s.strong) return s.text;
    const style = kindStyles && s.kind && s.kind in kindStyles ? kindStyles[s.kind] : strongStyle ?? styles.strong;
    return style ? <Text key={i} style={style}>{s.text}</Text> : s.text;
  })}</>;
}

/**
 * ‘꼭 지켜 주세요’ 상자 (홈·일정 상세 공통). 경고 아이콘 옆에 제목, 본문은 아이콘 왼쪽 끝에서 시작한다.
 * 항목이 여럿이면 하나씩 흰 칸에 나누고, 칸 왼쪽에 번호를 두고 그 오른쪽에 대상(있을 때)과 본문을 쓴다.
 */
export function MustKeepBox({ items, plain = null }: { items: MustKeepItem[]; plain?: ReadonlyMap<string, PlainGuide> | null }) {
  const original = useOpenSet();
  if (!items.length) return null;
  const view = (item: MustKeepItem) => {
    const guide = plain?.get(item.key);
    const easy = guide?.plainText ?? null;
    return {
      easy,
      ...instructionPresentation(easy ?? item.text, item.condition),
      extra: easy ? (
        <>
          <OriginalToggle open={original.isOpen(item.key)} onPress={() => original.toggle(item.key)} />
          {original.isOpen(item.key) ? <Text style={originalStyles.original}>{tidyText(item.text)}</Text> : null}
        </>
      ) : guide ? <Text style={originalStyles.kept}>원문 그대로예요</Text> : null,
    };
  };
  const many = items.length > 1;
  return (
    <InfoBox tone="caution" icon="warning" title={many ? `꼭 지켜 주세요 · ${items.length}가지` : '꼭 지켜 주세요'}>
      {items.map((item, index) => {
        const v = view(item);
        return many ? (
          <View key={item.key} style={styles.card}>
            <View style={[styles.number, v.condition ? styles.numberSmall : null]}><Text style={styles.numberText}>{index + 1}</Text></View>
            <View style={styles.cardBody}>
              {v.condition ? <ConditionLine condition={v.condition} /> : null}
              <Text style={styles.text} accessibilityLabel={`${index + 1}번째. ${v.text}`}>
                <EmphasizedText text={v.text} />
              </Text>
              {v.extra}
            </View>
          </View>
        ) : (
          <View key={item.key} style={styles.item}>
            {v.condition ? <ConditionLine condition={v.condition} /> : null}
            <Text style={styles.text}><EmphasizedText text={v.text} /></Text>
            {v.extra}
          </View>
        );
      })}
    </InfoBox>
  );
}

const styles = StyleSheet.create({
  item: { gap: spacing.xs },
  text: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.caution },
  strong: { fontWeight: '800' },
  card: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs, padding: spacing.sm, borderRadius: radius.button, backgroundColor: colors.card },
  numberSmall: { marginTop: -1 },
  cardBody: { flex: 1, gap: spacing.xs },
  // 번호 동그라미를 첫 줄(본문 29 / 대상 24) 가운데에 맞춘다
  number: { marginTop: 1.5, width: 26, height: 26, borderRadius: 13, backgroundColor: colors.caution, alignItems: 'center', justifyContent: 'center' },
  numberText: { fontSize: typo.small.fontSize, lineHeight: 21, fontWeight: '700', color: colors.onPrimary },
});
