import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { ExtractionMeta, Instruction, VisitPlan } from '../../../types/visitPlan';
import { buildReadContent } from '../readLines';
import { toPlanView } from '../viewModel';

const meta: ExtractionMeta = {
  confidence: null, status: 'extracted', evidence_ids: [], needs_review: false, review_reason: null,
};

function instruction(id: string, text: string): Instruction {
  return { ...meta, instruction_id: id, category: 'caution', text, applies_to: ['event-1'], condition: null, timing: null };
}

function plan(instructions: Instruction[]): VisitPlan {
  return {
    schema_version: '1.0', document_id: 'read-test',
    document: {
      doc_type: 'exam_appointment', source_type: 'paper_photo', hospital: '가상병원',
      pages: [], completeness: 'complete', group_id: null,
    },
    events: [{
      event_id: 'event-1', kind: 'exam',
      fields: { date: { ...meta, value: '2026-12-08' }, exam_name: { ...meta, value: '수술' } },
      times: [{ ...meta, kind: 'arrive_by', start: '11:00', end: null }],
    }],
    instructions, contacts: [], evidence: [],
  };
}

test('read-aloud lines do not speak leading list marks', () => {
  const content = buildReadContent(toPlanView(plan([
    instruction('i1', '✔ 마스크 반드시 착용해주세요'),
    instruction('i2', '☆ 금식시간 : 오전 8시\n☆ 물도 드시면 안 됩니다'),
  ])), 'all');
  assert.ok(content.lines.includes('마스크 반드시 착용해주세요'));
  assert.ok(content.lines.some(line => line.startsWith('금식시간 : 오전 8시')));
  assert.ok(content.lines.every(line => !/[✔☆]/.test(line)));
});
