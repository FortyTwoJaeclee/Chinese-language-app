import test from 'node:test';
import assert from 'node:assert/strict';
import { parseRoute, formatRoute } from '../../pwa/js/router.js';

const ROUND_TRIP = [
  { view: 'h', chunk: 'hsk_1', char: null },
  { view: 'h', chunk: 'hsk_1', char: '爱' },
  { view: 'h', chunk: 'hsk_7_9_p2', char: '龘' },
  { view: 'h', chunk: 'ext_p01', char: '⺀' },
  { view: 'h', chunk: 'trad_p05', char: '髮' },
  { view: 'h', chunk: 'ext_p09', char: '𠀀' }, // astral plane (surrogate pair)
  { view: 'w', chunk: 'words_1', id: null },
  { view: 'w', chunk: 'words_7_9', id: 10940 },
  { view: 'w', chunk: 'words_7_9_p2', id: 7 },
  { view: 's', q: '爱' },
  { view: 's', q: 'ài' },
  { view: 's', q: '사랑 애' },
  { view: 's', q: '地__de5' },
  { view: 's', q: 'a/b?c#d%e' },
  { view: 's', q: '' },
];

test('route round trips', () => {
  for (const r of ROUND_TRIP) {
    const hash = formatRoute(r);
    assert.ok(hash.startsWith('#/'), hash);
    assert.deepEqual(parseRoute(hash), r, hash);
  }
});

test('formatRoute encodes CJK with encodeURIComponent', () => {
  assert.equal(formatRoute({ view: 'h', chunk: 'hsk_1', char: '爱' }), '#/h/hsk_1/%E7%88%B1');
  assert.equal(formatRoute({ view: 'w', chunk: 'words_1', id: 3 }), '#/w/words_1/3');
  assert.equal(formatRoute({ view: 's', q: '地__de5' }), '#/s/%E5%9C%B0__de5');
});

test('parseRoute accepts unencoded CJK (typed URLs)', () => {
  assert.deepEqual(parseRoute('#/h/hsk_1/爱'), { view: 'h', chunk: 'hsk_1', char: '爱' });
});

test('parseRoute rejects malformed hashes', () => {
  for (const bad of ['', '#', '#/', '#/x/hsk_1', '#/h/', '#/h/HSK_1', '#/h/../data', '#/h/hsk_1/爱人',
    '#/h/hsk_1/%E0%A4%A', '#/w/words_1/0', '#/w/words_1/abc', '#/w/words_1/-1', '#/h/hsk_1/a/b',
    '#/h/<script>', '#/s/%E0%A4%A', 'javascript:alert(1)']) {
    assert.deepEqual(parseRoute(bad), { view: 'home' }, bad);
  }
  assert.deepEqual(parseRoute(undefined), { view: 'home' });
});

test('formatRoute falls back for invalid routes', () => {
  assert.equal(formatRoute(null), '#/');
  assert.equal(formatRoute({ view: 'h', chunk: '../x' }), '#/');
  assert.equal(formatRoute({ view: 'w', chunk: 'words_1', id: -3 }), '#/w/words_1');
  assert.ok(parseRoute(formatRoute({ view: 's', q: 'x'.repeat(500) })).q.length <= 100);
});
