import test from 'node:test';
import assert from 'node:assert/strict';
import {
  isSafePathData, isSafeDataPath, isSafeUrl, isSafeAttrName,
  validateCharRecord, validateWordRecord, validateChunk, validateCatalog,
} from '../../pwa/js/sanitize.js';

const GOOD_D = 'M 317 435 Q 318 562 155 710 L 1e2 -3.5 Z';

function goodChar(over = {}) {
  return {
    id: 1, char: '爱', codepoint: 'U+7231', category: 'hsk', hsk_level: 1, hsk_band: '1',
    readings: [{ pinyin: 'ài', pinyin_numeric: 'ai4', modern_meanings_ko: ['사랑하다'], pos: ['v'], usage_note_ko: null }],
    traditional_variants: [{ trad: '愛', is_same_as_simplified: false, unihan_khangul: ['애'], hun_eum_ko: '사랑 애', distinction_note_ko: null }],
    examples: [{ word: '爱人', trad_word: '愛人', pinyin: 'àirén', meaning_ko: '배우자' }],
    geometry: { viewBox: '0 0 1024 1024', strokes: [GOOD_D], medians: [[[1, 2], [3, 4]]] },
    ...over,
  };
}

function goodWord(over = {}) {
  return {
    id: 1, entry: '点1', word: '点', sense: 1, alt_forms: [], trad_word: '點', pinyin: 'diǎn', pinyin_numeric: 'dian3',
    pinyin_alt: [], hsk_level: 1, hsk_band: '1', levels: ['1', '3'], pos: ['mw', 'n'], pos_zh: '量、（名）',
    meanings_ko: ['조금'], usage_note_ko: null, chars: ['点'], audio_key: '点', ...over,
  };
}

test('isSafePathData accepts real path data', () => {
  assert.ok(isSafePathData(GOOD_D));
  assert.ok(isSafePathData('m1,2l3-4h5v6c1 2 3 4 5 6s1 2 3 4t5 6a1 1 0 0 1 2 2z'));
});

test('isSafePathData rejects malicious / malformed path d', () => {
  for (const bad of [
    'M0 0" onload="alert(1)',
    'M0 0"/><script>alert(1)</script>',
    'javascript:alert(1)',
    'M 0 0 url(#x)',
    'M0 0;',
    '',
    null,
    123,
    'M0 0 ' + '1 '.repeat(10001),
    'M 0 0 <',
  ]) assert.equal(isSafePathData(bad), false, String(bad).slice(0, 40));
});

test('isSafeDataPath', () => {
  for (const ok of ['data/catalog.json', 'data/hsk_level_1.json', 'words/words_level_7_9_part1.json', 'audio/index.json', 'data/search_hanzi.json']) {
    assert.ok(isSafeDataPath(ok), ok);
  }
  for (const bad of ['../data/x.json', 'data/../x.json', '/data/x.json', './data/x.json', 'data/X.json', 'data/a.json?x=1',
    'https://evil.example/data/a.json', 'data/sub/a.json', 'img/a.json', 'data/a.js', 'data/a-b.json', '', null]) {
    assert.equal(isSafeDataPath(bad), false, String(bad));
  }
});

test('isSafeUrl rejects javascript:, data:, vbscript: and other schemes', () => {
  for (const bad of ['javascript:alert(1)', ' JaVaScRiPt:alert(1)', 'java\tscript:alert(1)', 'java\nscript:x', 'data:text/html,<b>',
    'vbscript:x', 'https://evil.example/', 'http://x', '//evil.example/x', 'file:///etc/passwd']) {
    assert.equal(isSafeUrl(bad), false, bad);
  }
  for (const ok of ['./audio/cmn-%E7%88%B1.mp3', '#/h/hsk_1', 'icon-192.png', 'blob:https://example.org/uuid']) {
    assert.ok(isSafeUrl(ok), ok);
  }
});

test('isSafeAttrName blocks event handlers and style', () => {
  for (const bad of ['onclick', 'onload', 'OnError', 'style', 'srcdoc', 'formaction', 'a b', '"x', '']) {
    assert.equal(isSafeAttrName(bad), false, bad);
  }
  for (const ok of ['class', 'aria-label', 'data-x', 'lang', 'd', 'viewBox', 'xlink:href']) assert.ok(isSafeAttrName(ok), ok);
});

test('validateCharRecord accepts v2 and v1-shaped records', () => {
  assert.equal(validateCharRecord(goodChar()), null);
  const v1 = goodChar();
  delete v1.category;
  delete v1.hsk_band;
  assert.equal(validateCharRecord(v1), null);
  assert.equal(validateCharRecord(goodChar({
    category: 'traditional_only', hsk_level: null, hsk_band: null, traditional_variants: [],
    simplified_ref: ['发'], sibling_traditionals: ['發'], unihan_khangul: [], hun_eum_ko: '터럭 발', distinction_note_ko: '설명',
  })), null);
});

test('validateCharRecord rejects malformed records', () => {
  const cases = [
    null, [], 'x',
    goodChar({ id: '1' }),
    goodChar({ char: '爱人' }),
    goodChar({ char: '' }),
    goodChar({ category: 'evil' }),
    goodChar({ readings: 'ài' }),
    goodChar({ readings: [{ pinyin: 1 }] }),
    goodChar({ readings: [{ pinyin: 'ài', modern_meanings_ko: [{ toString: 1 }] }] }),
    goodChar({ readings: [{ pinyin: 'ài', usage_note_ko: {} }] }),
    goodChar({ traditional_variants: [{ trad: 1 }] }),
    goodChar({ traditional_variants: [{ trad: '愛', hun_eum_ko: ['x'] }] }),
    goodChar({ examples: [{ word: '<img src=x onerror=alert(1)>', meaning_ko: 5 }] }),
    goodChar({ simplified_ref: '发' }),
    goodChar({ geometry: null }),
    goodChar({ geometry: { strokes: ['M0 0" onload="x'], medians: [[[0, 0], [1, 1]]] } }),
    goodChar({ geometry: { strokes: [GOOD_D], medians: [] } }),
    goodChar({ geometry: { strokes: [GOOD_D], medians: [[[0, 0]]] } }),
    goodChar({ geometry: { strokes: [GOOD_D], medians: [[[0, 'x'], [1, 1]]] } }),
    goodChar({ geometry: { strokes: [GOOD_D], medians: [[[0, NaN], [1, 1]]] } }),
  ];
  cases.forEach((c, i) => assert.notEqual(validateCharRecord(c), null, `case ${i}`));
});

test('validateWordRecord', () => {
  assert.equal(validateWordRecord(goodWord()), null);
  for (const bad of [goodWord({ id: 0 }), goodWord({ word: '' }), goodWord({ meanings_ko: '조금' }), goodWord({ pos: 'n' }),
    goodWord({ chars: [1] }), goodWord({ sense: '1' }), goodWord({ usage_note_ko: 3 }), null]) {
    assert.notEqual(validateWordRecord(bad), null);
  }
});

test('validateChunk gates JSON import', () => {
  assert.equal(validateChunk({ characters: [goodChar()] }).ok, true);
  assert.equal(validateChunk({ words: [goodWord()] }, 'words').ok, true);
  assert.equal(validateChunk(null).ok, false);
  assert.equal(validateChunk([]).ok, false);
  assert.equal(validateChunk({ characters: [] }).ok, false);
  assert.equal(validateChunk({ chars: [goodChar()] }).ok, false);
  const bad = validateChunk({ characters: [goodChar(), goodChar({ geometry: { strokes: ['M0 0" onload="x'], medians: [[[0, 0], [1, 1]]] } })] });
  assert.equal(bad.ok, false);
  assert.match(bad.error, /^2번째/);
});

test('validateCatalog', () => {
  const cat = {
    chunks: [{ key: 'hsk_1', file: 'data/hsk_level_1.json', category: 'hsk', sha256: '0123456789ab', chars: '爱八', label_ko: 'HSK 1급' }],
    word_chunks: [{ key: 'words_1', file: 'words/words_level_1.json', sha256: 'abcdefabcdef' }],
    search: { hanzi: { file: 'data/search_hanzi.json' }, words: { file: 'words/search_words.json' } },
    audio: { file: 'audio/index.json' },
  };
  assert.equal(validateCatalog(cat), null);
  assert.notEqual(validateCatalog({ ...cat, chunks: [{ ...cat.chunks[0], file: '../x.json' }] }), null);
  assert.notEqual(validateCatalog({ ...cat, chunks: [{ ...cat.chunks[0], sha256: '"><x' }] }), null);
  assert.notEqual(validateCatalog({ ...cat, chunks: [{ ...cat.chunks[0], category: 'x' }] }), null);
  assert.notEqual(validateCatalog({ ...cat, search: { hanzi: { file: 'https://evil/x.json' } } }), null);
  assert.notEqual(validateCatalog({ ...cat, audio: { file: 'audio/../../x.json' } }), null);
  assert.notEqual(validateCatalog({}), null);
});
