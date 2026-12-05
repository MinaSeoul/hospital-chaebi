import assert from 'node:assert/strict';
import { test } from 'node:test';
import { scheduleCategory } from '../scheduleCategory';

test('일정 이름의 낱말로 두 글자 종류를 고른다', () => {
  assert.equal(scheduleCategory('복부 CT'), '검사');
  assert.equal(scheduleCategory('위 내시경'), '검사');
  assert.equal(scheduleCategory('소화기내과 진료'), '진료');
  assert.equal(scheduleCategory('정형외과'), '진료');
  assert.equal(scheduleCategory('입원 수속'), '입원');
  assert.equal(scheduleCategory('퇴원'), '퇴원');
  assert.equal(scheduleCategory('백내장 수술'), '수술');
  assert.equal(scheduleCategory('항암 주사'), '치료');
});

test('앞의 규칙이 우선한다', () => {
  assert.equal(scheduleCategory('수술 전 검사'), '검사');
  assert.equal(scheduleCategory('수술 후 외래 진료'), '진료');
  assert.equal(scheduleCategory('입원 전 진료'), '진료');
});

test('이름으로 알 수 없으면 일정 종류, 그다음 ‘일정’을 쓴다', () => {
  assert.equal(scheduleCategory('다음 진료', 'next_visit'), '진료');
  assert.equal(scheduleCategory('병원 방문', 'next_visit'), '진료');
  assert.equal(scheduleCategory('병원 방문', 'exam'), '검사');
  assert.equal(scheduleCategory('132병동', 'admission'), '입원');
  assert.equal(scheduleCategory('병원 방문'), '일정');
});

test('화면용 종류 이름도 받는다', () => {
  assert.equal(scheduleCategory('병원 방문', '다음 진료'), '진료');
  assert.equal(scheduleCategory('병원 방문', '검사'), '검사');
  assert.equal(scheduleCategory('병원 방문', '입원'), '입원');
});
