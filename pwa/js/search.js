// Pure search helpers (no window/document access). Mirrors scripts/lib/pinyin.py.

const UMLAUT_RE = /u:|[üǖǘǚǜ]/g;
const COMBINING_RE = /[̀-ͯ]/g;
const NON_AZ_RE = /[^a-z]/g;
const CJK_RE = /[⺀-⿟㐀-䶿一-鿿豈-﫿\u{20000}-\u{3134F}]/u;
const HANGUL_RE = /[ᄀ-ᇿ㄰-㆏가-힯]/;
const LATIN_RE = /[A-Za-zÀ-ɏ]/;

/** §2.4 pinyin_plain: NFC → lower → ü/u: → v → NFD strip marks → keep [a-z]. */
export function pinyinPlain(s) {
  if (typeof s !== 'string' || s.length === 0) return '';
  let t = s.normalize('NFC').toLowerCase();
  t = t.replace(UMLAUT_RE, 'v');
  t = t.normalize('NFD').replace(COMBINING_RE, '');
  return t.replace(NON_AZ_RE, '');
}

/** 'cjk' | 'hangul' | 'latin' | 'empty' (CJK wins over Hangul wins over Latin). */
export function classifyQuery(q) {
  const s = typeof q === 'string' ? q.trim() : '';
  if (!s) return 'empty';
  if (CJK_RE.test(s)) return 'cjk';
  if (HANGUL_RE.test(s)) return 'hangul';
  if (LATIN_RE.test(s)) return 'latin';
  return 'empty';
}

const BAND_ORDER = { '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7-9': 7 };

function rowsToObjects(index, required) {
  if (!index || !Array.isArray(index.fields) || !Array.isArray(index.rows)) {
    throw new Error('검색 색인 형식 오류');
  }
  const pos = {};
  index.fields.forEach((f, i) => { pos[f] = i; });
  for (const f of required) {
    if (!(f in pos)) throw new Error(`검색 색인 필드 누락: ${f}`);
  }
  const str = (row, f) => {
    const v = row[pos[f]];
    return typeof v === 'string' ? v : (v == null ? '' : String(v));
  };
  const num = (row, f) => {
    const v = row[pos[f]];
    return Number.isInteger(v) ? v : -1;
  };
  return { pos, str, num };
}

function splitList(s, sep) {
  return s.split(sep).map((x) => x.trim().toLowerCase()).filter(Boolean);
}

/** Precompute normalised arrays once for the hanzi index (§2.4 data/search_hanzi.json). */
export function prepareHanziIndex(index) {
  const { str, num } = rowsToObjects(index, ['id', 'char', 'category', 'chunk', 'pinyin', 'py', 'ko', 'hun', 'alt']);
  const out = [];
  for (const row of index.rows) {
    if (!Array.isArray(row)) continue;
    const py = str(row, 'py');
    const ko = str(row, 'ko');
    const hun = str(row, 'hun');
    out.push({
      id: num(row, 'id'),
      char: str(row, 'char'),
      category: str(row, 'category'),
      chunk: num(row, 'chunk'),
      pinyin: str(row, 'pinyin'),
      ko,
      hun,
      alt: str(row, 'alt'),
      _py: splitList(py, /\s+/).map(pinyinPlain),
      _pyJoined: pinyinPlain(py),
      _ko: splitList(ko, ';'),
      _hun: splitList(hun, '/'),
      _koAll: (ko + ' / ' + hun).toLowerCase(),
    });
  }
  return out;
}

/** Precompute normalised arrays once for the words index (§2.4 words/search_words.json). */
export function prepareWordsIndex(index) {
  const { str, num } = rowsToObjects(index, ['id', 'entry', 'word', 'trad', 'pinyin', 'py', 'ko', 'band', 'chunk']);
  const out = [];
  for (const row of index.rows) {
    if (!Array.isArray(row)) continue;
    const py = str(row, 'py');
    const ko = str(row, 'ko');
    const band = str(row, 'band');
    out.push({
      id: num(row, 'id'),
      entry: str(row, 'entry'),
      word: str(row, 'word'),
      trad: str(row, 'trad'),
      pinyin: str(row, 'pinyin'),
      ko,
      band,
      chunk: num(row, 'chunk'),
      _py: pinyinPlain(py || str(row, 'pinyin')),
      _ko: splitList(ko, ';'),
      _koAll: ko.toLowerCase(),
      _band: BAND_ORDER[band] || 99,
    });
  }
  return out;
}

// Score: 0 exact, 1 prefix, 2 substring, -1 none.
function scoreTokens(tokens, q) {
  let best = -1;
  for (const t of tokens) {
    if (t === q) return 0;
    if (t.startsWith(q)) best = 1;
    else if (best < 0 && t.includes(q)) best = 2;
  }
  return best;
}

function finish(scored, limit, tie) {
  scored.sort((a, b) => a.s - b.s || tie(a.r, b.r));
  const lim = Number.isInteger(limit) && limit > 0 ? limit : 60;
  return { total: scored.length, results: scored.slice(0, lim).map((x) => x.r) };
}

/** rows = prepareHanziIndex(...). Returns {total, results}. Ranking: exact > prefix > substring, then id. */
export function searchHanzi(rows, query, limit = 60) {
  const kind = classifyQuery(query);
  if (kind === 'empty' || !Array.isArray(rows)) return { total: 0, results: [] };
  const q = query.trim();
  const scored = [];
  if (kind === 'cjk') {
    const chars = new Set(Array.from(q));
    for (const r of rows) {
      let s = -1;
      if (r.char === q || (q.length <= 2 && Array.from(r.alt).includes(q))) s = 0;
      else if (chars.has(r.char)) s = 1;
      else if (Array.from(r.alt).some((a) => chars.has(a))) s = 2;
      if (s >= 0) scored.push({ s, r });
    }
  } else if (kind === 'latin') {
    const p = pinyinPlain(q);
    if (!p) return { total: 0, results: [] };
    for (const r of rows) {
      let s = scoreTokens(r._py, p);
      if (s < 0 && r._pyJoined.includes(p)) s = 2;
      if (s >= 0) scored.push({ s, r });
    }
  } else {
    const k = q.toLowerCase();
    for (const r of rows) {
      let s = scoreTokens(r._ko, k);
      const h = scoreTokens(r._hun, k);
      if (h >= 0 && (s < 0 || h < s)) s = h;
      if (s < 0 && r._koAll.includes(k)) s = 2;
      if (s >= 0) scored.push({ s, r });
    }
  }
  return finish(scored, limit, (a, b) => a.id - b.id);
}

/** rows = prepareWordsIndex(...). Ranking: exact > prefix > substring, then band, then id. */
export function searchWords(rows, query, limit = 60) {
  const kind = classifyQuery(query);
  if (kind === 'empty' || !Array.isArray(rows)) return { total: 0, results: [] };
  const q = query.trim();
  const scored = [];
  if (kind === 'cjk') {
    for (const r of rows) {
      let s = -1;
      if (r.word === q || r.trad === q || r.entry === q) s = 0;
      else if (r.word.startsWith(q) || r.trad.startsWith(q)) s = 1;
      else if (r.word.includes(q) || r.trad.includes(q)) s = 2;
      if (s >= 0) scored.push({ s, r });
    }
  } else if (kind === 'latin') {
    const p = pinyinPlain(q);
    if (!p) return { total: 0, results: [] };
    for (const r of rows) {
      let s = -1;
      if (r._py === p) s = 0;
      else if (r._py.startsWith(p)) s = 1;
      else if (r._py.includes(p)) s = 2;
      if (s >= 0) scored.push({ s, r });
    }
  } else {
    const k = q.toLowerCase();
    for (const r of rows) {
      let s = scoreTokens(r._ko, k);
      if (s < 0 && r._koAll.includes(k)) s = 2;
      if (s >= 0) scored.push({ s, r });
    }
  }
  return finish(scored, limit, (a, b) => a._band - b._band || a.id - b.id);
}
