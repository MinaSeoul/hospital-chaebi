import type { DocumentPage } from '../../types/visitPlan';

export type DocumentOfPage = (page: number | null) => string | null;

export function documentOfPage(pages: readonly DocumentPage[]): DocumentOfPage {
  const documents = new Map<string, number>();
  const byPage = new Map<number, number>();
  for (const page of pages) {
    const match = /^(.+)_p\d+$/i.exec(page.masked_image_id);
    const key = match ? match[1] : page.masked_image_id;
    if (!documents.has(key)) documents.set(key, documents.size + 1);
    byPage.set(page.number, documents.get(key)!);
  }
  if (documents.size < 2) return () => null;
  return (page) => {
    const n = page === null ? undefined : byPage.get(page);
    return n === undefined ? null : `안내문 ${n}`;
  };
}

export function candidateSourceLabel(markLabel: string | null, pages: readonly (number | null)[], docOf: DocumentOfPage): string {
  const docs = [...new Set(pages.map(docOf).filter((d): d is string => d !== null))];
  const doc = docs.length === 1 ? `${docs[0]}에서 읽음` : null;
  return [doc, markLabel].filter(Boolean).join(' · ');
}
