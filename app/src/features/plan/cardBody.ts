import { leadingWhen } from './conditionText';
import { splitSentences, stripLeadingNumber, tidyText } from './tidyText';

/**
 * 카드 본문을 읽기 쉽게 나눈다. 글자는 바꾸지 않고 자리만 옮긴다.
 * 맨 앞 목록 번호는 떼고, 앞머리의 때·날짜는 카드 머리로 올리고, 문장마다 줄을 나눈다.
 */
export function cardBody(text: string): { when: string | null; body: string } {
  const plain = stripLeadingNumber(text);
  const head = leadingWhen(plain);
  return { when: head?.when ?? null, body: splitSentences(head ? head.rest : plain).join('\n') };
}

/**
 * 안내 원문 앞머리의 때·날짜(‘수술 당일 (12 월 4 일 금요일)’). 안내를 여러 조각으로 자르면 첫 조각에만 있으므로,
 * 뒤 조각에도 언제 할 일인지 보이도록 원문에서 떼어 낸 이 글자를 그대로 붙여 보여 준다.
 */
export function itemWhen(text: string): string | null {
  return leadingWhen(stripLeadingNumber(tidyText(text)))?.when ?? null;
}

/** AI가 고른 키워드가 보여 주는 문장에 있으면 그것만 칠하고, 없으면(쉬운 말 등) null을 돌려 기존 강조 규칙을 쓰게 한다. */
export function usableKeywords(keywords: readonly string[] | null, shown: string): readonly string[] | null {
  const squash = (t: string) => t.replace(/\s+/g, ' ');
  return keywords && keywords.some((k) => squash(shown).includes(squash(k).trim())) ? keywords : null;
}

/** 한 상자 안에서 때·날짜 줄이 같은 줄 묶음. 때 줄은 묶음 위에 한 번만 쓰고, 안내는 그 아래 글머리 기호로 나열한다. */
export interface WhenRun<T> {
  when: string | null;
  entries: T[];
}

/** 이어지는 줄 중 때·날짜가 같은 것(띄어쓰기 차이는 같게 본다)을 하나로 모은다. 순서는 바꾸지 않는다. */
export function whenRuns<T>(entries: readonly T[], whenOf: (entry: T) => string | null): WhenRun<T>[] {
  const same = (a: string | null, b: string | null) => (a ?? '').replace(/\s+/g, '') === (b ?? '').replace(/\s+/g, '');
  const runs: WhenRun<T>[] = [];
  for (const entry of entries) {
    const when = whenOf(entry);
    const last = runs[runs.length - 1];
    if (last && when && same(last.when, when)) last.entries.push(entry);
    else runs.push({ when, entries: [entry] });
  }
  return runs;
}
