// Loads pwa/sw.js into an isolated vm context (stub `self`) and tests the pure Range helpers
// plus the static §2.8 contract for sw.js (CACHE_NAME, ASSETS set-equality with files on disk).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import vm from 'node:vm';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const PWA = path.join(ROOT, 'pwa');
const SRC = readFileSync(path.join(PWA, 'sw.js'), 'utf8');

function loadSw() {
  const listeners = {};
  const ctx = {
    self: { addEventListener: (t, fn) => { listeners[t] = fn; }, location: new URL('https://example.org/app/sw.js') },
    URL, Response, Request, Headers, Promise, JSON, Number, String, Math,
  };
  vm.createContext(ctx);
  vm.runInContext(SRC + '\n;globalThis.__ASSETS = ASSETS; globalThis.__CACHE = CACHE_NAME;', ctx);
  return { ctx, listeners };
}

test('parseRangeHeader', () => {
  const { ctx } = loadSw();
  const p = (h, s) => {
    const r = ctx.parseRangeHeader(h, s);
    return r && typeof r === 'object' ? { start: r.start, end: r.end } : r;
  };
  assert.deepEqual(p('bytes=0-99', 1000), { start: 0, end: 99 });
  assert.deepEqual(p('bytes=0-', 1000), { start: 0, end: 999 });
  assert.deepEqual(p('bytes=500-', 1000), { start: 500, end: 999 });
  assert.deepEqual(p('bytes=-100', 1000), { start: 900, end: 999 });
  assert.deepEqual(p('bytes=-5000', 1000), { start: 0, end: 999 });
  assert.deepEqual(p('bytes=900-5000', 1000), { start: 900, end: 999 });
  assert.deepEqual(p('BYTES = 1 - 2', 1000), { start: 1, end: 2 });
  assert.equal(p('bytes=1000-', 1000), 'unsatisfiable');
  assert.equal(p('bytes=2000-3000', 1000), 'unsatisfiable');
  assert.equal(p('bytes=-0', 1000), 'unsatisfiable');
  assert.equal(p('bytes=0-', 0), 'unsatisfiable');
  assert.equal(p('bytes=5-3', 1000), null);
  assert.equal(p('bytes=0-1,5-6', 1000), null);
  assert.equal(p('items=0-1', 1000), null);
  assert.equal(p('bytes=-', 1000), null);
  assert.equal(p(null, 1000), null);
});

test('rangeResponse builds 206 / 416 / 200 from a cached full body', async () => {
  const { ctx } = loadSw();
  const body = new Uint8Array(1000).map((_, i) => i % 256);
  const full = () => new Response(body, { status: 200, headers: { 'Content-Type': 'audio/mpeg' } });

  const r206 = await ctx.rangeResponse(full(), 'bytes=10-19');
  assert.equal(r206.status, 206);
  assert.equal(r206.headers.get('Content-Range'), 'bytes 10-19/1000');
  assert.equal(r206.headers.get('Content-Length'), '10');
  assert.equal(r206.headers.get('Accept-Ranges'), 'bytes');
  assert.equal(r206.headers.get('Content-Type'), 'audio/mpeg');
  assert.deepEqual([...new Uint8Array(await r206.arrayBuffer())], [10, 11, 12, 13, 14, 15, 16, 17, 18, 19]);

  const tail = await ctx.rangeResponse(full(), 'bytes=-4');
  assert.equal(tail.headers.get('Content-Range'), 'bytes 996-999/1000');

  const r416 = await ctx.rangeResponse(full(), 'bytes=5000-');
  assert.equal(r416.status, 416);
  assert.equal(r416.headers.get('Content-Range'), 'bytes */1000');

  const r200 = await ctx.rangeResponse(full(), 'bytes=0-1,4-5');
  assert.equal(r200.status, 200);
  assert.equal((await r200.arrayBuffer()).byteLength, 1000);
});

test('sw.js registers install/activate/fetch and declares CACHE_NAME v6', () => {
  const { ctx, listeners } = loadSw();
  assert.deepEqual(Object.keys(listeners).sort(), ['activate', 'fetch', 'install']);
  assert.equal(ctx.__CACHE, 'hsk30-hanzi-pwa-v6');
  assert.match(SRC, /const CACHE_NAME = 'hsk30-hanzi-pwa-v6';/);
  assert.ok(SRC.includes('206') && SRC.includes('Content-Range'));
});

test('visiting the source notices preserves the offline app entry point', async () => {
  const { ctx, listeners } = loadSw();
  const pages = new Map();
  const requestKey = (req) => typeof req === 'string' ? req : req.url;
  ctx.caches = {
    open: async () => ({ put: (req, body) => pages.set(requestKey(req), body) }),
    match: async (req) => pages.get(requestKey(req)),
  };
  ctx.fetch = async (req) => ({ status: 200, type: 'basic', clone: () => req.url });
  async function navigate(path) {
    const work = [];
    let response;
    listeners.fetch({
      request: { method: 'GET', mode: 'navigate', url: 'https://example.org/app/' + path },
      respondWith: (promise) => { response = promise; },
      waitUntil: (promise) => work.push(promise),
    });
    const result = await response;
    await Promise.all(work);
    return result;
  }
  await navigate('');
  await navigate('notices/index.html');
  ctx.fetch = async () => { throw new Error('offline'); };
  assert.equal(await navigate('index.html'), 'https://example.org/app/');
  assert.equal(await navigate('notices/index.html'), 'https://example.org/app/notices/index.html');
});

test('ASSETS is set-equal to required files ∪ css/* ∪ js/* on disk', () => {
  const { ctx } = loadSw();
  const expected = new Set(['./', './index.html', './manifest.json', './icon-192.png', './icon-512.png',
    './data/catalog.json', './data/hsk_level_1.json', './audio/index.json']);
  for (const f of readdirSync(path.join(PWA, 'css'))) expected.add('./css/' + f);
  for (const f of readdirSync(path.join(PWA, 'js'))) expected.add('./js/' + f);
  const assets = [...ctx.__ASSETS];
  assert.equal(assets.length, new Set(assets).size, 'no duplicates');
  assert.deepEqual(new Set(assets), expected);
  // verify_pwa.py parses ASSETS with this regex
  const m = /const\s+ASSETS\s*=\s*\[(.*?)\];/s.exec(SRC);
  assert.ok(m);
  assert.deepEqual(new Set([...m[1].matchAll(/['"]([^'"]+)['"]/g)].map((x) => x[1])), expected);
});
