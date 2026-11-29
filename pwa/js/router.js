// Pure hash router: #/h/<chunkKey>[/<char>], #/w/<wordChunkKey>[/<id>], #/s/<q>.

export const KEY_RE = /^[a-z0-9_]{1,64}$/;
const MAX_Q = 100;

function dec(s) {
  try {
    return decodeURIComponent(s);
  } catch (_) {
    return null;
  }
}

/** @returns {{view:'h',chunk:string,char:string|null}|{view:'w',chunk:string,id:number|null}|{view:'s',q:string}|{view:'home'}} */
export function parseRoute(hash) {
  const raw = typeof hash === 'string' ? hash.replace(/^#/, '') : '';
  if (!raw.startsWith('/')) return { view: 'home' };
  const parts = raw.slice(1).split('/');
  const view = parts[0];
  if (view === 's') {
    const q = dec(parts.slice(1).join('/'));
    if (q === null) return { view: 'home' };
    return { view: 's', q: q.slice(0, MAX_Q) };
  }
  if (view === 'h' || view === 'w') {
    const chunk = dec(parts[1] || '');
    if (!chunk || !KEY_RE.test(chunk) || parts.length > 3) return { view: 'home' };
    const tail = parts.length === 3 ? dec(parts[2]) : '';
    if (tail === null) return { view: 'home' };
    if (view === 'h') {
      // exactly one code point, or none
      const cps = Array.from(tail);
      if (cps.length > 1) return { view: 'home' };
      return { view: 'h', chunk, char: cps.length ? cps[0] : null };
    }
    if (tail === '') return { view: 'w', chunk, id: null };
    if (!/^[1-9][0-9]{0,6}$/.test(tail)) return { view: 'home' };
    return { view: 'w', chunk, id: Number(tail) };
  }
  return { view: 'home' };
}

export function formatRoute(route) {
  if (!route || typeof route !== 'object') return '#/';
  if (route.view === 's') return '#/s/' + encodeURIComponent(String(route.q || '').slice(0, MAX_Q));
  if ((route.view === 'h' || route.view === 'w') && KEY_RE.test(route.chunk || '')) {
    let out = `#/${route.view}/${encodeURIComponent(route.chunk)}`;
    if (route.view === 'h' && route.char) out += '/' + encodeURIComponent(Array.from(route.char)[0]);
    if (route.view === 'w' && Number.isInteger(route.id) && route.id > 0) out += '/' + route.id;
    return out;
  }
  return '#/';
}
