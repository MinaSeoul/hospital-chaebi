import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import test from 'node:test';
import type { Evidence, VisitPlan } from '../../../types/visitPlan';
import { documentImagePath, evidenceHighlightRect, resolveEvidenceImage } from '../evidenceImage';
import { toPlanView } from '../viewModel';

const FIRST = '11111111-1111-4111-8111-111111111111';
const SECOND = '22222222-2222-4222-8222-222222222222';

function plan(): VisitPlan {
  const result = JSON.parse(readFileSync(resolve(process.cwd(),
    '../schema/examples/EX_NORMAL_001_v1_final_evidence_review.json'), 'utf8')) as VisitPlan;
  result.document.pages = [
    { number: 1, masked_image_id: `${FIRST}_p01` },
    { number: 2, masked_image_id: `${FIRST}_p03` },
    { number: 3, masked_image_id: `${SECOND}_p01` },
  ];
  result.evidence = [1, 2, 3].map(page => ({
    id: `e${page}`, page, text: '가상 문서의 근거', bbox: [0.1, 0.2, 0.6, 0.4], source: 'printed',
  }));
  return result;
}

test('중간 페이지가 빠진 결과도 원래 문서의 3번 사진을 찾는다', () => {
  const result = resolveEvidenceImage(plan(), 'e2')!;
  assert.equal(result.sourceDocumentId, FIRST);
  assert.equal(result.sourcePage, 3);
  assert.equal(result.planPage, 2);
  assert.equal(documentImagePath(result.sourceDocumentId, result.sourcePage),
    `/api/documents/${FIRST}/pages/3/image`);
  assert.deepEqual(result.bbox, [0.1, 0.2, 0.6, 0.4]);
});

test('일정·날짜 없는 안내 화면 모델에 같은 사진 연결을 전달한다', () => {
  const input = plan();
  input.events[0].fields.date!.evidence_ids = ['e2'];
  input.instructions[0].evidence_ids = ['e3'];
  input.instructions[0].applies_to = null;
  const before = structuredClone(input);
  const view = toPlanView(input);
  assert.equal(view.events[0].dateEvidence[0].image?.sourcePage, 3);
  assert.equal(view.unlinkedInstructions[0].evidence[0].image?.sourceDocumentId, SECOND);
  assert.deepEqual(input, before);
});

test('합친 결과의 3번 페이지는 두 번째 문서의 1번 사진을 가리킨다', () => {
  const result = resolveEvidenceImage(plan(), 'e3')!;
  assert.equal(result.sourceDocumentId, SECOND);
  assert.equal(result.sourcePage, 1);
});

test('페이지 배열 순서 대신 number로 사진을 찾는다', () => {
  const input = plan();
  input.document.pages.reverse();
  assert.equal(resolveEvidenceImage(input, 'e2')!.sourcePage, 3);
});

test('근거나 페이지가 없거나 중복되면 임의로 사진을 선택하지 않는다', () => {
  assert.equal(resolveEvidenceImage(plan(), 'unknown'), null);
  const noPage = plan();
  noPage.document.pages = [];
  assert.equal(resolveEvidenceImage(noPage, 'e1'), null);
  const duplicatePage = plan();
  duplicatePage.document.pages.push({ number: 1, masked_image_id: `${SECOND}_p01` });
  assert.equal(resolveEvidenceImage(duplicatePage, 'e1'), null);
  const duplicateEvidence = plan();
  duplicateEvidence.evidence.push({ ...duplicateEvidence.evidence[0], page: 2 });
  assert.equal(resolveEvidenceImage(duplicateEvidence, 'e1'), null);
});

test('잘못된 사진 식별자와 로컬 예시는 서버 조회 주소를 만들지 않는다', () => {
  for (const id of ['image_01', `${FIRST}_p00`, `${FIRST}_p11`, `${FIRST}_p1`,
    `${FIRST}_p01/../../secret`, `https://example.invalid/${FIRST}_p01`, `${FIRST.toUpperCase()}X_p01`]) {
    const input = plan();
    input.document.pages[0].masked_image_id = id;
    assert.equal(resolveEvidenceImage(input, 'e1'), null, id);
  }
  for (const page of [-1, 0, 1.5, 11, NaN, Infinity]) assert.equal(documentImagePath(FIRST, page), null);
  assert.equal(documentImagePath('../document', 1), null);
});

test('좌표가 없거나 잘못됐으면 사진은 유지하고 영역 표시만 생략한다', () => {
  const boxes: unknown[] = [null, [0.1, 0.2], [-0.1, 0.1, 0.2, 0.3],
    [0, 0, 1.1, 1], [0.5, 0, 0.1, 1], [0, 0.5, 1, 0.5], [0, 0, NaN, 1]];
  for (const box of boxes) {
    const input = plan();
    input.evidence[0].bbox = box as Evidence['bbox'];
    const result = resolveEvidenceImage(input, 'e1')!;
    assert.equal(result.sourceDocumentId, FIRST);
    assert.equal(result.bbox, null);
  }
});

test('조회용 좌표를 수정해도 원래 결과의 좌표는 바뀌지 않는다', () => {
  const input = plan();
  const result = resolveEvidenceImage(input, 'e1')!;
  result.bbox![0] = 0.3;
  assert.equal(input.evidence[0].bbox![0], 0.1);
});

test('세로 사진의 좌우 여백과 가로 사진의 상하 여백을 좌표에 반영한다', () => {
  assert.deepEqual(evidenceHighlightRect([0, 0, 1, 1], 100, 200, 300, 300),
    { left: 75, top: 0, width: 150, height: 300 });
  assert.deepEqual(evidenceHighlightRect([0.25, 0.25, 0.75, 0.75], 200, 100, 300, 300),
    { left: 75, top: 112.5, width: 150, height: 75 });
  assert.equal(evidenceHighlightRect(null, 100, 200, 300, 300), null);
  assert.equal(evidenceHighlightRect([0, 0, 1, 1], 0, 200, 300, 300), null);
});
