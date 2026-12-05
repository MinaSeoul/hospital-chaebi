import assert from 'node:assert/strict';
import { test } from 'node:test';
import { instructionEmoji } from '../categoryEmoji';

const pick = (category: string | undefined, text: string) => {
  const r = instructionEmoji(category, text);
  return r.prohibited ? `${r.emoji}❌` : r.emoji;
};

test('준비물은 내용에 맞는 이모지를 고른다', () => {
  assert.equal(pick('bring', '신분증을 지참해 주세요.'), '🪪');
  assert.equal(pick('bring', '건강보험증을 가져오세요.'), '💳');
  assert.equal(pick('bring', '다른 병원 영상 CD와 소견서'), '💿');
  assert.equal(pick('bring', '진료의뢰서를 꼭 챙겨 오세요.'), '📄');
  assert.equal(pick('bring', '복용 중인 약을 모두 가져오세요.'), '💊');
  assert.equal(pick('bring', '슬리퍼와 개인 물품'), '👕');
  assert.equal(pick('bring', '편하게 오세요.'), '🎒');
  assert.equal(pick('bring', '예약 확인 문자를 보여 주세요.'), '🎒');
});

test('금지 안내는 이모지 위에 빨간 X를 겹친다', () => {
  assert.equal(pick('fasting', '수술 전날 밤 12시부터 금식하세요.'), '🍚❌');
  assert.equal(pick('caution', '검사 전날부터 금주하세요.'), '🍺❌');
  assert.equal(pick('caution', '음주는 삼가 주세요.'), '🍺❌');
  assert.equal(pick('caution', '화장과 매니큐어는 지우고 오세요.'), '💄❌');
  assert.equal(pick('caution', '메이크업을 하지 마세요.'), '💄❌');
  assert.equal(pick('caution', '수면 내시경 후에는 운전하지 마세요.'), '🚗❌');
  assert.equal(pick('caution', '반지, 목걸이 등 장신구는 빼고 오세요.'), '💍❌');
  assert.equal(pick('caution', '흡연은 금지입니다.'), '🚭');
});

test('허용이거나 금지 표현이 멀리 있으면 X를 붙이지 않는다', () => {
  assert.equal(pick('caution', '운전은 가능하나 무리하지 마세요.'), '🚗');
  assert.equal(pick('caution', '샤워는 다음 날부터 하셔도 됩니다.'), '🛁');
  assert.equal(pick('caution', '보호자가 반드시 동반해야 합니다.'), '🧑‍🤝‍🧑');
  assert.equal(pick('caution', '화장실은 1층에 있습니다.'), '⚠️');
  assert.equal(pick('caution', '수술 후 상처를 만지지 마세요.'), '⚠️');
});

test('약에는 X를 붙이지 않고, 접수·도착은 시각이 있으면 시계', () => {
  assert.equal(pick('medication', '약은 임의로 중단하거나 복용하지 마세요.'), '💊');
  assert.equal(pick('medication', '인슐린은 맞지 마세요.'), '💉');
  assert.equal(pick('arrival', '08:30까지 도착해 주세요.'), '⏰');
  assert.equal(pick('arrival', '본관 1층 원무과에서 접수하세요.'), '🏥');
  assert.equal(pick(undefined, '기타 안내'), '📌');
});
