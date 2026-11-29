// Pure validation helpers (no window/document access).

export const PATH_D_RE = /^[MmLlHhVvQqCcTtSsAaZz0-9eE.,+\-\s]+$/;
export const PATH_D_MAX = 20000;
export const DATA_PATH_RE = /^(data|words|audio)\/[a-z0-9_]+\.json$/;
export const SHA12_RE = /^[0-9a-f]{12}$/;
const CATEGORIES = new Set(['hsk', 'ext_simp', 'traditional_only']);
const MAX_RECORDS = 20000;

export function isSafePathData(d) {
  return typeof d === 'string' && d.length > 0 && d.length <= PATH_D_MAX && PATH_D_RE.test(d);
}

export function isSafeDataPath(p) {
  return typeof p === 'string' && DATA_PATH_RE.test(p) && !p.includes('..');
}

/** URL attribute values: relative, fragment or blob: only. Rejects javascript:, data:, vbscript: etc. */
export function isSafeUrl(v) {
  if (typeof v !== 'string') return false;
  // eslint-disable-next-line no-control-regex
  const s = v.replace(/[\u0000- \u007f-\u009f]/g, '').toLowerCase();
  if (/^(javascript|vbscript|data|file):/.test(s)) return false;
  if (s.startsWith('blob:')) return true;
  if (/^[a-z][a-z0-9+.-]*:/.test(s)) return false; // any other scheme
  if (s.startsWith('//')) return false; // protocol-relative cross-origin
  return true;
}

/** Attribute names that may never be set through dom.js. */
export function isSafeAttrName(name) {
  if (typeof name !== 'string' || !/^[a-zA-Z][a-zA-Z0-9:_.-]*$/.test(name)) return false;
  const n = name.toLowerCase();
  if (n.startsWith('on')) return false;
  return !['style', 'srcdoc', 'formaction', 'action'].includes(n);
}

const isStr = (v) => typeof v === 'string';
const isStrOrNull = (v) => v === null || v === undefined || typeof v === 'string';
const isStrArr = (v) => Array.isArray(v) && v.every(isStr);
const isOneCodePoint = (v) => isStr(v) && Array.from(v).length === 1;
const isPoint = (p) => Array.isArray(p) && p.length === 2 && p.every((n) => typeof n === 'number' && Number.isFinite(n));

function checkGeometry(g) {
  if (!g || typeof g !== 'object') return 'geometry 누락';
  if (!Array.isArray(g.strokes) || !Array.isArray(g.medians)) return 'geometry.strokes/medians 누락';
  if (g.strokes.length !== g.medians.length) return 'strokes/medians 개수 불일치';
  if (g.strokes.length > 64) return '획 수 과다';
  for (const d of g.strokes) if (!isSafePathData(d)) return '안전하지 않은 path d';
  for (const m of g.medians) {
    if (!Array.isArray(m) || m.length < 2 || m.length > 500 || !m.every(isPoint)) return 'median 형식 오류';
  }
  return null;
}

/** Returns null when valid, otherwise a short Korean error string. */
export function validateCharRecord(r) {
  if (!r || typeof r !== 'object' || Array.isArray(r)) return '레코드가 객체가 아님';
  if (!Number.isInteger(r.id) || r.id < 0) return 'id 오류';
  if (!isOneCodePoint(r.char)) return 'char 오류';
  if (r.category !== undefined && !CATEGORIES.has(r.category)) return 'category 오류';
  if (!Array.isArray(r.readings)) return 'readings 오류';
  for (const rd of r.readings) {
    if (!rd || typeof rd !== 'object') return 'reading 형식 오류';
    if (!isStr(rd.pinyin)) return 'pinyin 오류';
    if (rd.modern_meanings_ko !== undefined && !isStrArr(rd.modern_meanings_ko)) return 'meanings 오류';
    if (rd.pos !== undefined && !isStrArr(rd.pos)) return 'pos 오류';
    if (!isStrOrNull(rd.usage_note_ko)) return 'usage_note 오류';
  }
  if (r.traditional_variants !== undefined) {
    if (!Array.isArray(r.traditional_variants)) return 'traditional_variants 오류';
    for (const tv of r.traditional_variants) {
      if (!tv || typeof tv !== 'object' || !isStr(tv.trad)) return 'traditional 형식 오류';
      if (!isStrOrNull(tv.hun_eum_ko) || !isStrOrNull(tv.distinction_note_ko)) return 'traditional 텍스트 오류';
      if (tv.unihan_khangul !== undefined && !isStrArr(tv.unihan_khangul)) return 'unihan_khangul 오류';
    }
  }
  if (r.examples !== undefined) {
    if (!Array.isArray(r.examples)) return 'examples 오류';
    for (const ex of r.examples) {
      if (!ex || typeof ex !== 'object' || !isStr(ex.word)) return 'example 형식 오류';
      if (!isStrOrNull(ex.trad_word) || !isStrOrNull(ex.pinyin) || !isStrOrNull(ex.meaning_ko)) return 'example 텍스트 오류';
    }
  }
  for (const k of ['simplified_ref', 'sibling_traditionals', 'unihan_khangul', 'unihan_simplified_variant']) {
    if (r[k] !== undefined && !isStrArr(r[k])) return `${k} 오류`;
  }
  for (const k of ['codepoint', 'radical', 'hun_eum_ko', 'distinction_note_ko', 'hsk_band']) {
    if (!isStrOrNull(r[k])) return `${k} 오류`;
  }
  if (r.hsk_level !== undefined && r.hsk_level !== null && !Number.isInteger(r.hsk_level)) return 'hsk_level 오류';
  return checkGeometry(r.geometry);
}

export function validateWordRecord(w) {
  if (!w || typeof w !== 'object' || Array.isArray(w)) return '레코드가 객체가 아님';
  if (!Number.isInteger(w.id) || w.id < 1) return 'id 오류';
  if (!isStr(w.word) || !w.word || w.word.length > 40) return 'word 오류';
  for (const k of ['entry', 'trad_word', 'pinyin', 'pinyin_numeric', 'hsk_band', 'pos_zh', 'usage_note_ko', 'audio_key']) {
    if (!isStrOrNull(w[k])) return `${k} 오류`;
  }
  if (!isStrArr(w.meanings_ko)) return 'meanings_ko 오류';
  for (const k of ['pos', 'chars', 'alt_forms', 'pinyin_alt', 'levels']) {
    if (w[k] !== undefined && !isStrArr(w[k])) return `${k} 오류`;
  }
  if (w.sense !== undefined && w.sense !== null && !Number.isInteger(w.sense)) return 'sense 오류';
  return null;
}

/**
 * Validates a whole chunk JSON. kind = 'hanzi' | 'words'.
 * @returns {{ok:true, records:object[], meta:object}|{ok:false, error:string}}
 */
export function validateChunk(json, kind = 'hanzi') {
  if (!json || typeof json !== 'object' || Array.isArray(json)) return { ok: false, error: 'JSON 최상위가 객체가 아닙니다.' };
  const listKey = kind === 'words' ? 'words' : 'characters';
  const list = json[listKey];
  if (!Array.isArray(list) || list.length === 0) return { ok: false, error: `"${listKey}" 배열이 없습니다.` };
  if (list.length > MAX_RECORDS) return { ok: false, error: '레코드 수가 너무 많습니다.' };
  const check = kind === 'words' ? validateWordRecord : validateCharRecord;
  for (let i = 0; i < list.length; i++) {
    const err = check(list[i]);
    if (err) return { ok: false, error: `${i + 1}번째 레코드: ${err}` };
  }
  const meta = json.meta && typeof json.meta === 'object' && !Array.isArray(json.meta) ? json.meta : {};
  return { ok: true, records: list, meta };
}

function validChunkEntry(c, needsCategory) {
  return c && typeof c === 'object' && isStr(c.key) && /^[a-z0-9_]{1,64}$/.test(c.key) &&
    isSafeDataPath(c.file) && (!needsCategory || CATEGORIES.has(c.category)) &&
    (c.sha256 === undefined || c.sha256 === null || SHA12_RE.test(c.sha256)) &&
    (c.chars === undefined || isStr(c.chars)) && isStrOrNull(c.label_ko);
}

/** Validates catalog.json (§2.3). Returns null when valid, otherwise an error string. */
export function validateCatalog(cat) {
  if (!cat || typeof cat !== 'object' || Array.isArray(cat)) return 'catalog 형식 오류';
  if (!Array.isArray(cat.chunks)) return 'catalog.chunks 누락';
  for (const c of cat.chunks) if (!validChunkEntry(c, true)) return `잘못된 chunk 항목: ${c && c.key}`;
  if (cat.word_chunks !== undefined) {
    if (!Array.isArray(cat.word_chunks)) return 'catalog.word_chunks 오류';
    for (const c of cat.word_chunks) if (!validChunkEntry(c, false)) return `잘못된 word chunk 항목: ${c && c.key}`;
  }
  if (cat.search && typeof cat.search === 'object') {
    for (const k of ['hanzi', 'words']) {
      const s = cat.search[k];
      if (s !== undefined && (!s || !isSafeDataPath(s.file))) return `잘못된 search 항목: ${k}`;
    }
  }
  if (cat.audio !== undefined && (!cat.audio || !isSafeDataPath(cat.audio.file))) return '잘못된 audio 항목';
  return null;
}
