import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Card } from '../../components/Card';
import { Icon } from '../../components/Icon';
import { colors, spacing, typo } from '../../theme';
import { Button } from '../../components/Button';
import type { FaqItem } from './faq';

/**
 * 자주 묻는 질문. 질문을 누르면 답이 펼쳐지고, 한 번에 하나만 열려 있다.
 * 질문 줄 전체가 버튼이라 누를 곳이 넓다. 앞의 visibleCount개만 먼저 보여 주고 나머지는 ‘질문 더 보기’를 눌러야 나온다.
 */
export function FaqList({ items, visibleCount }: { items: readonly FaqItem[]; visibleCount: number }) {
  const [openId, setOpenId] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  const shown = showAll ? items : items.slice(0, visibleCount);
  const hidden = items.length - shown.length;
  // 다른 탭에 다녀오면 펼쳐 둔 답을 접고 처음 모습으로 돌아온다.
  useFocusEffect(useCallback(() => () => { setOpenId(null); setShowAll(false); }, []));
  return (
    <>
    <Card style={styles.card}>
      {shown.map((item, index) => {
        const open = item.id === openId;
        return (
          <View key={item.id} style={[styles.item, index > 0 && styles.divider, open && styles.itemOpen]}>
            <Pressable
              accessibilityRole="button"
              accessibilityState={{ expanded: open }}
              accessibilityLabel={`질문 ${item.question}`}
              onPress={() => setOpenId(open ? null : item.id)}
              style={({ pressed }) => [styles.question, pressed && styles.pressed]}
            >
              <Text style={styles.q}>Q</Text>
              <Text style={styles.questionText}>{item.question}</Text>
              <Icon name={open ? 'expand-less' : 'expand-more'} size={28} />
            </Pressable>
            {open ? (
              <View style={styles.answer}>
                {item.answer.split('\n\n').map(paragraph => (
                  <Text key={paragraph} style={styles.answerText}>{paragraph}</Text>
                ))}
                <Button label="닫기" icon="expand-less" variant="secondary" onPress={() => setOpenId(null)} />
              </View>
            ) : null}
          </View>
        );
      })}
    </Card>
    {hidden > 0 ? <Button label="질문 더 보기" icon="expand-more" variant="outline" onPress={() => setShowAll(true)} /> : null}
    </>
  );
}

const styles = StyleSheet.create({
  card: { paddingVertical: spacing.xs },
  item: { gap: spacing.xs },
  itemOpen: { backgroundColor: colors.primarySoft, borderRadius: 16, paddingHorizontal: spacing.sm },
  divider: { borderTopWidth: 1, borderTopColor: colors.border },
  question: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, minHeight: 64, paddingVertical: spacing.sm },
  pressed: { opacity: 0.8 },
  q: { fontSize: typo.heading.fontSize, fontWeight: '800', color: colors.primary },
  questionText: { flex: 1, fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.text },
  answer: { gap: spacing.sm, paddingBottom: spacing.md, paddingLeft: spacing.xl },
  answerText: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
});
