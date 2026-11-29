// Safe localStorage access: a corrupted or blocked store never crashes boot (B3).

export const KEYS = Object.freeze({
  hanziProgress: 'hsk30_hanzi_progress_v1',
  wordsProgress: 'hsk30_words_progress_v1',
  lastRoute: 'hsk30_last_route_v1',
  prefs: 'hsk30_prefs_v1',
});

function storage() {
  try {
    return globalThis.localStorage || null;
  } catch (_) {
    return null;
  }
}

export function safeGet(key, fallback) {
  const s = storage();
  if (!s) return fallback;
  try {
    const raw = s.getItem(key);
    if (raw === null) return fallback;
    const v = JSON.parse(raw);
    return v === null || v === undefined ? fallback : v;
  } catch (_) {
    return fallback;
  }
}

export function safeSet(key, value) {
  const s = storage();
  if (!s) return false;
  try {
    s.setItem(key, JSON.stringify(value));
    return true;
  } catch (_) {
    return false;
  }
}

/** A Set persisted as a JSON array; invalid stored values become an empty set. */
export class PersistedSet {
  constructor(key, isValid) {
    this.key = key;
    const raw = safeGet(key, []);
    const items = Array.isArray(raw) ? raw.filter(isValid) : [];
    this.set = new Set(items);
  }

  has(v) {
    return this.set.has(v);
  }

  add(v) {
    if (this.set.has(v)) return;
    this.set.add(v);
    safeSet(this.key, [...this.set]);
  }

  delete(v) {
    if (!this.set.delete(v)) return;
    safeSet(this.key, [...this.set]);
  }

  toggle(v) {
    if (this.set.has(v)) this.delete(v);
    else this.add(v);
    return this.set.has(v);
  }
}

export const hanziProgress = new PersistedSet(KEYS.hanziProgress, (v) => typeof v === 'string' && Array.from(v).length === 1);
export const wordsProgress = new PersistedSet(KEYS.wordsProgress, (v) => Number.isInteger(v) && v > 0);

export function getPrefs() {
  const p = safeGet(KEYS.prefs, {});
  return p && typeof p === 'object' && !Array.isArray(p) ? p : {};
}

export function setPref(name, value) {
  const p = getPrefs();
  p[name] = value;
  safeSet(KEYS.prefs, p);
}
