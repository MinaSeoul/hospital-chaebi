import { test } from 'node:test';
import assert from 'node:assert/strict';
import { clampOffset, clampZoom, pinchOffset, pinchZoom } from '../pinch';

test('spreading two fingers zooms in proportionally and stays within the limits', () => {
    assert.equal(pinchZoom(1, 100, 200, 1, 4), 2);
    assert.equal(pinchZoom(2, 100, 50, 1, 4), 1);
    assert.equal(pinchZoom(1, 100, 900, 1, 4), 4);
    assert.equal(pinchZoom(1.5, 0, 300, 1, 4), 1.5);
    assert.equal(clampZoom(0.2, 1, 4), 1);
});

test('the point between the fingers stays under them while zooming', () => {
    // 폭 360 화면에서 사진의 70% 지점이 화면 x=252에 있었다. 2배로 확대해도 같은 자리에 있어야 한다.
    const viewportX = 0.7 * 360;
    const offset = clampOffset(pinchOffset(0.7, 720, viewportX), 720, 360);
    assert.equal(0.7 * 720 - offset, viewportX);
});

test('scroll offsets never leave the photo', () => {
    assert.equal(clampOffset(-30, 720, 360), 0);
    assert.equal(clampOffset(900, 720, 360), 360);
    assert.equal(clampOffset(50, 300, 360), 0);
});
