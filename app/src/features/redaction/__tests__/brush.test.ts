import { test } from 'node:test';
import assert from 'node:assert/strict';
import { brushPoints, brushStroke, hitsMask } from '../brush';

test('a tap produces a mask even without a move event', () => {
    const point = { x: 0.4, y: 0.6 };
    const stroke = brushStroke([point], 0.05, 'tap');
    assert.deepEqual(brushPoints(stroke), [point, point]);
    assert.equal(hitsMask(stroke, point, 360, 500), true);
});

test('a stroke returning to its starting point keeps every turn as one erasable mask', () => {
    const points = [{ x: 0.1, y: 0.1 }, { x: 0.8, y: 0.1 }, { x: 0.8, y: 0.8 }, { x: 0.1, y: 0.1 }];
    const stroke = brushStroke(points, 0.05, 'loop');
    assert.deepEqual(brushPoints(stroke), points);
    assert.equal(hitsMask(stroke, { x: 0.8, y: 0.4 }, 360, 500), true);
    assert.equal(hitsMask(stroke, { x: 0.2, y: 0.8 }, 360, 500), false);
});
