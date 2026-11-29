import test from 'node:test';
import assert from 'node:assert/strict';
import {
  pinyinPlain, classifyQuery, prepareHanziIndex, prepareWordsIndex, searchHanzi, searchWords,
} from '../../pwa/js/search.js';

// §2.4 vectors shared with scripts/lib/pinyin.py
const VECTORS = [
  ['ài', 'ai'],
  ["kě'ài", 'keai'],
  ["nǚ'ér", 'nver'],
  ['lǜsè', 'lvse'],
  ['Ā lā bó yǔ', 'alaboyu'],
  ['yīdiǎnr', 'yidianr'],
  ['NǙ', 'nv'],
  ['lu:4', 'lv'],
  ['nü3', 'nv'],
  ['', ''],
];

test('pinyinPlain matches all §2.4 vectors', () => {
  for (const [input, out] of VECTORS) assert.equal(pinyinPlain(input), out, `pinyinPlain(${JSON.stringify(input)})`);
});

test('pinyinPlain handles decomposed input and non-strings', () => {
  assert.equal(pinyinPlain('nǚ'), 'nv'); // n + u + combining diaeresis + caron
  assert.equal(pinyinPlain('ài'), 'ai');
  assert.equal(pinyinPlain(null), '');
  assert.equal(pinyinPlain(undefined), '');
});

test('classifyQuery', () => {
  assert.equal(classifyQuery('爱'), 'cjk');
  assert.equal(classifyQuery('愛人'), 'cjk');
  assert.equal(classifyQuery('⺀'), 'cjk');
  assert.equal(classifyQuery('사랑'), 'hangul');
  assert.equal(classifyQuery('ai'), 'latin');
  assert.equal(classifyQuery('ài'), 'latin');
  assert.equal(classifyQuery('  '), 'empty');
  assert.equal(classifyQuery('123'), 'empty');
  assert.equal(classifyQuery('爱 ai'), 'cjk');
});

const HANZI = {
  schema_version: '2.0.0',
  fields: ['id', 'char', 'category', 'chunk', 'pinyin', 'py', 'ko', 'hun', 'alt'],
  rows: [
    [1, '爱', 'hsk', 0, 'ài', 'ai', '사랑하다; 좋아하다; 아끼다', '사랑 애', '愛'],
    [2, '碍', 'hsk', 3, 'ài', 'ai', '방해하다', '거리낄 애', '礙'],
    [3, '矮', 'hsk', 2, 'ǎi', 'ai', '키가 작다', '난쟁이 왜', ''],
    [4, '安', 'hsk', 0, 'ān', 'an', '편안하다', '편안 안', ''],
    [5, '白', 'hsk', 0, 'bái', 'bai', '희다', '흰 백', ''],
    [9000, '愛', 'traditional_only', 20, 'ài', 'ai', '사랑하다', '사랑 애', '爱'],
    [10, '恋', 'hsk', 4, 'liàn', 'lian', '사랑하다; 그리워하다', '그리워할 련', '戀'],
  ],
};

const WORDS = {
  schema_version: '2.0.0',
  fields: ['id', 'entry', 'word', 'trad', 'pinyin', 'py', 'ko', 'band', 'chunk'],
  rows: [
    [1, '的', '的', '的', 'de', 'de', '~의; ~한', '1', 0],
    [50, '爱', '爱', '愛', 'ài', 'ai', '사랑하다', '1', 0],
    [51, '爱好', '爱好', '愛好', 'àihào', 'aihao', '취미; 애호하다', '1', 0],
    [900, '可爱', '可爱', '可愛', "kě'ài", 'keai', '귀엽다', '2', 1],
    [5000, '爱国', '爱国', '愛國', 'àiguó', 'aiguo', '나라를 사랑하다', '7-9', 6],
    [600, '恋爱', '恋爱', '戀愛', 'liàn\'ài', 'lianai', '연애; 연애하다', '5', 4],
  ],
};

test('searchHanzi: Latin ranking exact > prefix > substring, then id', () => {
  const rows = prepareHanziIndex(HANZI);
  const { results, total } = searchHanzi(rows, 'ai', 60);
  assert.deepEqual(results.map((r) => r.char), ['爱', '碍', '矮', '愛', '白']);
  assert.equal(total, 5);
  // tone marks and tone numbers are normalised away
  assert.deepEqual(searchHanzi(rows, 'ài4').results.map((r) => r.char), ['爱', '碍', '矮', '愛', '白']);
  // prefix
  assert.deepEqual(searchHanzi(rows, 'an').results.map((r) => r.char), ['安', '恋']); // exact, then substring of lian
  assert.deepEqual(searchHanzi(rows, 'li').results.map((r) => r.char), ['恋']);
});

test('searchHanzi: CJK matches char and traditional alt forms', () => {
  const rows = prepareHanziIndex(HANZI);
  assert.deepEqual(searchHanzi(rows, '爱').results.map((r) => r.id), [1, 9000]);
  assert.deepEqual(searchHanzi(rows, '愛').results.map((r) => r.id), [1, 9000]);
  assert.deepEqual(searchHanzi(rows, '礙').results.map((r) => r.char), ['碍']);
  // multi-char query: constituent chars
  assert.deepEqual(searchHanzi(rows, '恋爱').results.map((r) => r.char).sort(), ['恋', '愛', '爱'].sort());
});

test('searchHanzi: Hangul matches meanings and hun_eum', () => {
  const rows = prepareHanziIndex(HANZI);
  const r = searchHanzi(rows, '사랑').results.map((x) => x.id);
  assert.deepEqual(r, [1, 10, 9000]); // all prefix matches → tie broken by id
  assert.deepEqual(searchHanzi(rows, '사랑 애').results.map((x) => x.id), [1, 9000]); // exact hun
  assert.deepEqual(searchHanzi(rows, '편안').results.map((x) => x.char), ['安']);
});

test('searchHanzi: limit and empty query', () => {
  const rows = prepareHanziIndex(HANZI);
  const { results, total } = searchHanzi(rows, 'ai', 2);
  assert.equal(results.length, 2);
  assert.equal(total, 5);
  assert.deepEqual(searchHanzi(rows, '').results, []);
  assert.deepEqual(searchHanzi(rows, '   ').results, []);
});

test('searchWords: ranking exact > prefix > substring, then band, then id', () => {
  const rows = prepareWordsIndex(WORDS);
  assert.deepEqual(searchWords(rows, 'ai').results.map((r) => r.id), [50, 51, 5000, 900, 600]);
  assert.deepEqual(searchWords(rows, '爱').results.map((r) => r.id), [50, 51, 5000, 900, 600]);
  assert.deepEqual(searchWords(rows, '愛').results.map((r) => r.id), [50, 51, 5000, 900, 600]);
  assert.deepEqual(searchWords(rows, "kě'ài").results.map((r) => r.id), [900]);
  assert.deepEqual(searchWords(rows, '연애').results.map((r) => r.id), [600]);
  assert.deepEqual(searchWords(rows, '사랑').results.map((r) => r.id), [50, 5000]);
});

test('prepare* rejects malformed indexes', () => {
  assert.throws(() => prepareHanziIndex({ rows: [] }));
  assert.throws(() => prepareWordsIndex({ fields: ['id'], rows: [] }));
  // malformed rows are skipped, wrong types coerced safely
  const rows = prepareHanziIndex({ ...HANZI, rows: [null, 'x', [1, '爱', 'hsk', 0, 'ài', 'ai', null, null, null]] });
  assert.equal(rows.length, 1);
  assert.equal(rows[0].ko, '');
});

test('search over ~20k rows stays fast', () => {
  const big = { fields: HANZI.fields, rows: [] };
  for (let i = 0; i < 20000; i++) big.rows.push([i + 1, String.fromCodePoint(0x4e00 + (i % 20000)), 'hsk', 0, 'ài', 'ai liang', '사랑하다; 뜻', '사랑 애', '']);
  const rows = prepareHanziIndex(big);
  const t0 = performance.now();
  searchHanzi(rows, 'lian');
  searchHanzi(rows, '사랑');
  const dt = (performance.now() - t0) / 2;
  assert.ok(dt < 60, `search took ${dt.toFixed(1)} ms`);
});
