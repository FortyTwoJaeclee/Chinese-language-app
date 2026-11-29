// Catalog-driven data access (§2.3). Fetches ./<file>?v=<sha12>, dedupes in-flight requests,
// keeps an LRU of at most 6 parsed chunks, and builds the char → chunk index.
import { validateCatalog, validateChunk, isSafeDataPath, SHA12_RE } from './sanitize.js';
import { prepareHanziIndex, prepareWordsIndex } from './search.js';

const LRU_MAX = 6;
const CATALOG_URL = './data/catalog.json';
const FALLBACK_AUDIO = 'audio/index.json';

let catalog = null;
let legacyMode = false;
const charIndex = new Map(); // char -> chunk index in catalog.chunks
const lru = new Map(); // key -> records (insertion order = recency)
const inflight = new Map(); // url -> Promise
const searchCache = new Map(); // kind -> Promise<rows>
let audioPromise = null;
const custom = { hanzi: null };

function versioned(entry) {
  const v = entry.sha256 && SHA12_RE.test(entry.sha256) ? `?v=${entry.sha256}` : '';
  return `./${entry.file}${v}`;
}

async function fetchJson(url, opts) {
  if (inflight.has(url)) return inflight.get(url);
  const p = (async () => {
    const res = await fetch(url, opts);
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${url}`);
    return res.json();
  })();
  inflight.set(url, p);
  try {
    return await p;
  } finally {
    inflight.delete(url);
  }
}

function lruGet(key) {
  if (!lru.has(key)) return null;
  const v = lru.get(key);
  lru.delete(key);
  lru.set(key, v);
  return v;
}

function lruPut(key, v) {
  lru.delete(key);
  lru.set(key, v);
  while (lru.size > LRU_MAX) lru.delete(lru.keys().next().value);
}

function indexChars(idx, chars) {
  for (const ch of Array.from(chars || '')) {
    if (!charIndex.has(ch)) charIndex.set(ch, idx);
  }
}

/** Minimal catalog when catalog.json is absent: only the precached HSK 1 chunk (no hardcoded counts). */
function legacyCatalog() {
  return {
    schema_version: 'legacy',
    hsk_standard: 'HSK 3.0 (2025)',
    categories: [
      { id: 'hsk', label_ko: 'HSK 한자 (1~9급)', count: 0 },
      { id: 'ext_simp', label_ko: '확장 간체자', count: 0 },
      { id: 'traditional_only', label_ko: '번체 전용', count: 0 },
    ],
    chunks: [{ key: 'hsk_1', file: 'data/hsk_level_1.json', category: 'hsk', hsk_level: 1, hsk_band: '1', label_ko: 'HSK 1급', count: null, chars: '' }],
    word_chunks: [],
  };
}

export async function loadCatalog() {
  let json;
  try {
    json = await fetchJson(CATALOG_URL, { cache: 'no-cache' });
    const err = validateCatalog(json);
    if (err) throw new Error(err);
    legacyMode = false;
  } catch (e) {
    console.warn('catalog.json unavailable, using legacy fallback:', e.message);
    json = legacyCatalog();
    legacyMode = true;
  }
  catalog = json;
  if (!Array.isArray(catalog.word_chunks)) catalog.word_chunks = [];
  if (!Array.isArray(catalog.categories)) catalog.categories = legacyCatalog().categories;
  charIndex.clear();
  catalog.chunks.forEach((c, i) => indexChars(i, c.chars));
  return catalog;
}

export function getCatalog() {
  return catalog;
}

export function isLegacy() {
  return legacyMode;
}

export function chunksOf(category) {
  if (!catalog) return [];
  return catalog.chunks.filter((c) => c.category === category);
}

export function chunkByKey(key) {
  if (!catalog) return null;
  if (key === 'custom' && custom.hanzi) return custom.hanzi.entry;
  return catalog.chunks.find((c) => c.key === key) || null;
}

export function wordChunkByKey(key) {
  if (!catalog) return null;
  return catalog.word_chunks.find((c) => c.key === key) || null;
}

/** @returns {{chunkKey:string, category:string}|null} */
export function lookupChar(ch) {
  const idx = charIndex.get(ch);
  if (idx === undefined || !catalog) return null;
  const c = catalog.chunks[idx];
  return c ? { chunkKey: c.key, category: c.category } : null;
}

export function hasChar(ch) {
  return charIndex.has(ch);
}

function normaliseHanzi(records, entry) {
  for (const r of records) {
    if (!r.category) r.category = entry.category || 'hsk';
    if (r.hsk_band === undefined) r.hsk_band = Number.isInteger(r.hsk_level) ? String(r.hsk_level) : null;
  }
  return records;
}

export async function loadChunk(key) {
  if (key === 'custom' && custom.hanzi) return custom.hanzi.records;
  const cached = lruGet('h:' + key);
  if (cached) return cached;
  const entry = chunkByKey(key);
  if (!entry || !isSafeDataPath(entry.file)) throw new Error(`알 수 없는 데이터 묶음: ${key}`);
  const json = await fetchJson(versioned(entry));
  const v = validateChunk(json, 'hanzi');
  if (!v.ok) throw new Error(`${entry.label_ko || key}: ${v.error}`);
  const records = normaliseHanzi(v.records, entry);
  if (!entry.chars) {
    // legacy catalog: index characters as they load
    entry.chars = records.map((r) => r.char).join('');
    indexChars(catalog.chunks.indexOf(entry), entry.chars);
  }
  if (entry.count === null || entry.count === undefined) entry.count = records.length;
  lruPut('h:' + key, records);
  return records;
}

export async function loadWordChunk(key) {
  const cached = lruGet('w:' + key);
  if (cached) return cached;
  const entry = wordChunkByKey(key);
  if (!entry || !isSafeDataPath(entry.file)) throw new Error(`알 수 없는 어휘 묶음: ${key}`);
  const json = await fetchJson(versioned(entry));
  const v = validateChunk(json, 'words');
  if (!v.ok) throw new Error(`${entry.label_ko || key}: ${v.error}`);
  lruPut('w:' + key, v.records);
  return v.records;
}

/** Register an imported JSON (already validated) as an in-memory "custom" chunk. */
export function setCustomChunk(records, name) {
  const category = records[0] && records[0].category ? records[0].category : 'hsk';
  const entry = { key: 'custom', file: null, category, label_ko: `가져온 JSON: ${name}`, count: records.length };
  normaliseHanzi(records, entry);
  custom.hanzi = { entry, records };
  return entry;
}

export function getCustomEntry() {
  return custom.hanzi ? custom.hanzi.entry : null;
}

/** Lazy search index. kind = 'hanzi' | 'words'. Resolves to prepared rows (or [] when absent). */
export function loadSearch(kind) {
  if (searchCache.has(kind)) return searchCache.get(kind);
  const p = (async () => {
    const entry = catalog && catalog.search ? catalog.search[kind] : null;
    if (!entry || !isSafeDataPath(entry.file)) throw new Error('검색 색인이 아직 없습니다.');
    const json = await fetchJson(versioned(entry));
    return kind === 'hanzi' ? prepareHanziIndex(json) : prepareWordsIndex(json);
  })();
  searchCache.set(kind, p);
  p.catch(() => searchCache.delete(kind));
  return p;
}

/** Audio index → Set of available keys. Accepts v2 {items:{key:'n'|'t'|'s'}} and v1 [key,...]. */
export function loadAudioIndex() {
  if (audioPromise) return audioPromise;
  audioPromise = (async () => {
    const entry = catalog && catalog.audio && isSafeDataPath(catalog.audio.file) ? catalog.audio : { file: FALLBACK_AUDIO };
    try {
      const json = await fetchJson(versioned(entry));
      if (Array.isArray(json)) return new Set(json.filter((k) => typeof k === 'string'));
      if (json && json.items && typeof json.items === 'object') return new Set(Object.keys(json.items));
    } catch (e) {
      console.warn('audio index unavailable:', e.message);
      audioPromise = null;
    }
    return new Set();
  })();
  return audioPromise;
}
