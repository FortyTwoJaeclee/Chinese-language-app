/* HSK 3.0 Hanzi PWA service worker v6: split shell / data / audio caches, versioned data URLs,
   Range → 206 synthesis from cached full audio responses (never caches 206). */
const CACHE_NAME = 'hsk30-hanzi-pwa-v6';
const DATA_CACHE = 'hsk30-data-v6';
const AUDIO_CACHE = 'hsk30-audio-v6';
const KEEP = [CACHE_NAME, DATA_CACHE, AUDIO_CACHE];

const ASSETS = [
  './',
  './index.html',
  './manifest.json',
  './icon-192.png',
  './icon-512.png',
  './data/catalog.json',
  './data/hsk_level_1.json',
  './audio/index.json',
  './css/app.css',
  './js/app.js',
  './js/audio.js',
  './js/board.js',
  './js/data.js',
  './js/dom.js',
  './js/grading.js',
  './js/hanzi_view.js',
  './js/router.js',
  './js/sanitize.js',
  './js/search.js',
  './js/store.js',
  './js/words_view.js',
];

/**
 * Parse a single-range "Range" header against a known size.
 * @returns {{start:number,end:number}|'unsatisfiable'|null} null = ignore header (serve 200).
 */
function parseRangeHeader(header, size) {
  if (typeof header !== 'string') return null;
  const m = /^\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s*$/i.exec(header);
  if (!m) return null; // malformed or multi-range: ignore per RFC 9110
  const a = m[1];
  const b = m[2];
  if (a === '' && b === '') return null;
  let start;
  let end;
  if (a === '') {
    const n = Number(b); // suffix: last n bytes
    if (n === 0) return 'unsatisfiable';
    start = Math.max(0, size - n);
    end = size - 1;
  } else {
    start = Number(a);
    end = b === '' ? size - 1 : Math.min(Number(b), size - 1);
    if (b !== '' && Number(b) < start) return null; // invalid range spec → ignore
  }
  if (!Number.isFinite(start) || start >= size || size === 0) return 'unsatisfiable';
  return { start, end };
}

async function rangeResponse(full, header) {
  const buf = await full.arrayBuffer();
  const size = buf.byteLength;
  const type = full.headers.get('Content-Type') || 'audio/mpeg';
  const r = parseRangeHeader(header, size);
  if (r === null) {
    return new Response(buf, {
      status: 200,
      headers: { 'Content-Type': type, 'Content-Length': String(size), 'Accept-Ranges': 'bytes' },
    });
  }
  if (r === 'unsatisfiable') {
    return new Response('', { status: 416, statusText: 'Range Not Satisfiable', headers: { 'Content-Range': `bytes */${size}` } });
  }
  const body = buf.slice(r.start, r.end + 1);
  return new Response(body, {
    status: 206,
    statusText: 'Partial Content',
    headers: {
      'Content-Type': type,
      'Content-Length': String(body.byteLength),
      'Content-Range': `bytes ${r.start}-${r.end}/${size}`,
      'Accept-Ranges': 'bytes',
    },
  });
}

function scopePath() {
  return new URL('./', self.location).pathname;
}

function relPath(url) {
  const base = scopePath();
  return url.pathname.startsWith(base) ? url.pathname.slice(base.length) : null;
}

function cacheable(resp) {
  return resp && resp.status === 200 && resp.type === 'basic';
}

function jsonError(status, message) {
  return new Response(JSON.stringify({ error: message }), {
    status,
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
}

async function handleNavigate(event, rel) {
  const key = rel === '' || rel === 'index.html' ? './index.html' : event.request;
  try {
    const resp = await fetch(event.request);
    if (cacheable(resp)) {
      const copy = resp.clone();
      event.waitUntil(caches.open(CACHE_NAME).then((c) => c.put(key, copy)));
    }
    return resp;
  } catch (_) {
    const cached = await caches.match(key);
    return cached || new Response('오프라인 상태이며 캐시된 페이지가 없습니다.', { status: 503, headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
  }
}

async function handleCatalog(event) {
  const req = event.request;
  try {
    const resp = await fetch(req, { cache: 'no-cache' });
    if (cacheable(resp)) {
      const copy = resp.clone();
      event.waitUntil(caches.open(CACHE_NAME).then((c) => c.put('./data/catalog.json', copy)));
    }
    return resp;
  } catch (_) {
    const cached = await caches.match(req, { ignoreSearch: true });
    return cached || jsonError(503, 'offline: catalog unavailable');
  }
}

async function handleVersionedData(event, url) {
  const req = event.request;
  const hit = await caches.match(req);
  if (hit) return hit;
  try {
    const resp = await fetch(req);
    if (cacheable(resp)) {
      const copy = resp.clone();
      event.waitUntil((async () => {
        const cache = await caches.open(DATA_CACHE);
        await cache.put(req, copy);
        // drop stale versions of the same file (same pathname, different ?v=)
        const keys = await cache.keys();
        await Promise.all(keys.map((k) => {
          const ku = new URL(k.url);
          return ku.pathname === url.pathname && ku.search !== url.search ? cache.delete(k) : null;
        }));
      })());
    }
    return resp;
  } catch (_) {
    const stale = await caches.match(req, { ignoreSearch: true });
    return stale || jsonError(503, 'offline: data chunk not cached');
  }
}

async function handleAudio(event, url) {
  const key = url.origin + url.pathname; // no search, no Range
  const range = event.request.headers.get('Range');
  const cache = await caches.open(AUDIO_CACHE);
  let full = await cache.match(key);
  if (!full) {
    let net;
    try {
      net = await fetch(key); // plain GET, never a Range request, so the response is a full 200
    } catch (_) {
      return new Response('', { status: 504, statusText: 'Offline' });
    }
    if (!cacheable(net)) return net; // 404 etc. pass through; 206 is never cached
    event.waitUntil(cache.put(key, net.clone()));
    full = net;
  }
  if (!range) return full;
  return rangeResponse(full, range);
}

async function handleStatic(event) {
  const req = event.request;
  const hit = await caches.match(req);
  if (hit) return hit;
  const resp = await fetch(req);
  if (cacheable(resp)) {
    const copy = resp.clone();
    event.waitUntil(caches.open(CACHE_NAME).then((c) => c.put(req, copy)));
  }
  return resp;
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => cache.addAll(ASSETS.map((u) => new Request(u, { cache: 'reload' }))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys
        .filter((k) => k.startsWith('hsk30-') && !KEEP.includes(k))
        .map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  const rel = relPath(url);
  if (rel === null) return;
  if (req.mode === 'navigate') {
    event.respondWith(handleNavigate(event, rel));
    return;
  }
  if (rel === 'data/catalog.json') {
    event.respondWith(handleCatalog(event));
    return;
  }
  if (rel && /^(data|words|audio)\/[^/]+\.json$/.test(rel)) {
    event.respondWith(handleVersionedData(event, url));
    return;
  }
  if (rel && /^audio\/[^/]+\.mp3$/.test(rel)) {
    event.respondWith(handleAudio(event, url));
    return;
  }
  event.respondWith(handleStatic(event));
});
