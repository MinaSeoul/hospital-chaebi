import { test } from 'node:test';
import assert from 'node:assert/strict';
import { brushPoints, brushStroke, hitsMask, rectFromPoints } from '../brush';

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

test('a box is made from any two corners and marked as manual', () => {
    const box = rectFromPoints({ x: 0.6, y: 0.5 }, { x: 0.2, y: 0.3 }, 'box');
    assert.ok(box);
    assert.equal(box.source, 'manual');
    assert.equal(box.kind, 'rect');
    assert.ok(Math.abs(box.x - 0.2) < 1e-9 && Math.abs(box.y - 0.3) < 1e-9);
    assert.ok(Math.abs(box.width - 0.4) < 1e-9 && Math.abs(box.height - 0.2) < 1e-9);
    assert.equal(hitsMask(box, { x: 0.4, y: 0.4 }, 360, 500), true);
    assert.equal(hitsMask(box, { x: 0.7, y: 0.4 }, 360, 500), false);
});

test('a box too small to be intentional is not made', () => {
    assert.equal(rectFromPoints({ x: 0.5, y: 0.5 }, { x: 0.501, y: 0.7 }, 'tiny', 0.02, 0.02), null);
    assert.equal(rectFromPoints({ x: 0.5, y: 0.5 }, { x: 0.5, y: 0.5 }, 'dot', 0.02, 0.02), null);
});
