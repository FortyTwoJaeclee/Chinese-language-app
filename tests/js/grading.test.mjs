import test from 'node:test';
import assert from 'node:assert/strict';
import { evaluateStroke, THRESHOLDS, polylineLength } from '../../pwa/js/grading.js';

const H = [[100, 500], [500, 500], [900, 500]]; // horizontal median, eLen 800

test('v1 thresholds are locked', () => {
  assert.deepEqual({ ...THRESHOLDS }, {
    minExpectedLen: 40, shortAbs: 45, shortRatio: 0.25, reverseDot: -0.35, reverseStart: 220,
    passStart: 235, passEnd: 260, passAvgDev: 165, passDot: 0.25, passLenRatio: 0.4,
  });
});

test('pass: tracing the median', () => {
  const r = evaluateStroke([[110, 505], [480, 498], [890, 502]], H);
  assert.equal(r.result, 'pass');
  assert.ok(r.metrics.dot > 0.99);
});

test('reverse: opposite direction starting near the end', () => {
  assert.equal(evaluateStroke([[900, 500], [100, 500]], H).result, 'reverse');
  // revStart must be < 220: an opposite stroke far from the end is a plain fail
  assert.equal(evaluateStroke([[900, 800], [100, 800]], H).result, 'fail');
  // dot must be < -0.35
  assert.equal(evaluateStroke([[880, 500], [800, 900]], H).result, 'fail');
});

test('short: uLen < min(45, 0.25 * eLen)', () => {
  assert.equal(evaluateStroke([[100, 500], [144, 500]], H).result, 'short'); // 44 < 45
  assert.notEqual(evaluateStroke([[100, 500], [146, 500]], H).result, 'short'); // 46
  const tiny = [[500, 500], [600, 500]]; // eLen 100 → threshold min(45, 25) = 25
  assert.equal(evaluateStroke([[500, 500], [524, 500]], tiny).result, 'short');
  assert.notEqual(evaluateStroke([[500, 500], [526, 500]], tiny).result, 'short');
  assert.equal(evaluateStroke([[500, 500]], H).result, 'short'); // a tap
});

test('expected length is clamped to at least 40', () => {
  const dot = [[500, 500], [505, 500]]; // real length 5
  // short threshold = min(45, 0.25*40=10) → 9 is short, 11 is not
  assert.equal(evaluateStroke([[500, 500], [509, 500]], dot).result, 'short');
  assert.equal(evaluateStroke([[500, 500], [516, 500]], dot).result, 'pass'); // 16 >= 0.4*40
});

test('pass boundaries: start < 235, end < 260, avgDev < 165, dot > 0.25, uLen >= 0.4 eLen', () => {
  const med = [[400, 500], [600, 500]]; // eLen 200
  // uLen >= 80 boundary
  assert.equal(evaluateStroke([[400, 500], [480, 500]], med).result, 'pass');
  assert.equal(evaluateStroke([[400, 500], [479, 500]], med).result, 'fail');
  // start distance boundary (shift whole stroke left, keep end near)
  const long = [[100, 500], [900, 500]];
  assert.equal(evaluateStroke([[100 - 234, 500], [900, 500]], long).result, 'pass');
  assert.equal(evaluateStroke([[100 - 235, 500], [900, 500]], long).result, 'fail');
  // end distance boundary
  assert.equal(evaluateStroke([[100, 500], [900 + 259, 500]], long).result, 'pass');
  assert.equal(evaluateStroke([[100, 500], [900 + 260, 500]], long).result, 'fail');
  // average deviation boundary: a stroke offset vertically by d has avgDev = d (start/end also ≈ d)
  assert.equal(evaluateStroke([[100, 664], [900, 664]], long).result, 'pass');
  assert.equal(evaluateStroke([[100, 665], [900, 665]], long).result, 'fail');
});

test('fail: wrong position', () => {
  assert.equal(evaluateStroke([[100, 900], [900, 900]], H).result, 'fail');
  assert.equal(evaluateStroke([[500, 100], [500, 900]], H).result, 'fail'); // perpendicular, dot 0
});

test('missing median → fail; polylineLength', () => {
  assert.equal(evaluateStroke([[0, 0], [100, 0]], undefined).result, 'fail');
  assert.equal(evaluateStroke([[0, 0], [100, 0]], [[1, 1]]).result, 'fail');
  assert.equal(polylineLength([[0, 0], [3, 4], [3, 10]]), 11);
});
