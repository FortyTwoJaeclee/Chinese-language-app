// Boot: SW registration, install prompt, 4-tab bar, global search, routing, jumps, update toast.
import { h, mount, clear, $, setText } from './dom.js';
import * as data from './data.js';
import { parseRoute, formatRoute } from './router.js';
import { safeGet, safeSet, KEYS, getPrefs, setPref } from './store.js';
import { searchHanzi, searchWords } from './search.js';
import { validateChunk } from './sanitize.js';
import { initAudio } from './audio.js';
import { HanziView } from './hanzi_view.js';
import { WordsView } from './words_view.js';

const TABS = [
  { id: 'hsk', el: 'tab-hsk', panel: 'panel-hanzi', fallback: 'HSK 한자 (1~9급)' },
  { id: 'ext_simp', el: 'tab-ext', panel: 'panel-hanzi', fallback: '확장 간체자' },
  { id: 'traditional_only', el: 'tab-trad', panel: 'panel-hanzi', fallback: '번체 전용' },
  { id: 'words', el: 'tab-words', panel: 'panel-words', fallback: 'HSK 공식 어휘' },
];
const SEARCH_PAGE = 60;
const BACK_LABEL = { words: '← 어휘로 돌아가기', hanzi: '← 이전 한자로 돌아가기', search: '← 검색으로 돌아가기' };

let activeTab = null;
let viewRoute = null; // the current non-search route
let hanziView = null;
let wordsView = null;
let toastTimer = 0;
let lastAppliedHash = '';

// ------------------------------------------------------------------ toast
function toast(msg, action) {
  const el = $('toast');
  clearTimeout(toastTimer);
  mount(el, h('span', null, msg), action ? h('button', { type: 'button', class: 'primary', on: { click: action.run } }, action.label) : null);
  el.hidden = false;
  if (!action) toastTimer = setTimeout(() => { el.hidden = true; }, 3500);
}

// ------------------------------------------------------------------ service worker & install
function setupPwa() {
  const status = $('pwaStatus');
  if ('serviceWorker' in navigator) {
    const hadController = !!navigator.serviceWorker.controller;
    navigator.serviceWorker.register('./sw.js', { scope: './' })
      .then(() => {
        setText(status, '오프라인 PWA 준비됨');
        status.classList.add('ok');
      })
      .catch(() => setText(status, '로컬 미리보기 (HTTPS 배포 시 오프라인 지원)'));
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      if (!hadController) return; // first install claiming the page is not an update
      toast('새 버전이 있습니다', {
        label: '새로고침',
        run: () => {
          if (hanziView && hanziView.isDrawing) return; // never reload mid-stroke
          location.reload();
        },
      });
    });
  } else {
    setText(status, 'SW 미지원 브라우저');
  }

  let deferred = null;
  const btn = $('btnInstall');
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferred = e;
    btn.hidden = false;
  });
  btn.addEventListener('click', async () => {
    if (!deferred) return;
    deferred.prompt();
    const choice = await deferred.userChoice;
    if (choice.outcome === 'accepted') btn.hidden = true;
    deferred = null;
  });
}

// ------------------------------------------------------------------ routing
function setRoute(route, { push = false, state } = {}) {
  const hash = formatRoute(route);
  if (route.view !== 's') {
    viewRoute = route;
    safeSet(KEYS.lastRoute, hash);
  }
  lastAppliedHash = hash;
  const st = state !== undefined ? state : (push ? null : history.state);
  if (push) history.pushState(st, '', hash);
  else if (location.hash !== hash || state !== undefined) history.replaceState(st, '', hash);
}

function onViewRoute(route) {
  // views report selection changes; keep the URL in sync without adding history entries
  if (searchOpen()) {
    viewRoute = route;
    safeSet(KEYS.lastRoute, formatRoute(route));
    return;
  }
  setRoute(route);
}

function categoryOfChunk(key) {
  const c = data.chunkByKey(key);
  return c ? c.category : null;
}

async function applyRoute(route, { scroll } = {}) {
  lastAppliedHash = formatRoute(route);
  if (route.view === 's') {
    if (!viewRoute) await applyRoute(defaultRoute());
    openSearch(route.q);
    return;
  }
  closeSearch({ silent: true });
  if (route.view === 'h' && categoryOfChunk(route.chunk)) {
    activateTab(categoryOfChunk(route.chunk));
    await hanziView.show({ chunkKey: route.chunk, char: route.char, scroll: true });
    return;
  }
  if (route.view === 'w' && data.wordChunkByKey(route.chunk)) {
    activateTab('words');
    await wordsView.show({ chunkKey: route.chunk, id: route.id, scroll });
    return;
  }
  activateTab('hsk');
  await hanziView.show({ category: 'hsk' });
}

function defaultRoute() {
  const hsk = data.chunksOf('hsk');
  return { view: 'h', chunk: hsk.length ? hsk[0].key : 'hsk_1', char: null };
}

function updateBackChip() {
  const st = history.state;
  const wrap = $('backChip');
  if (st && st.jumpFrom && BACK_LABEL[st.jumpFrom]) {
    setText($('btnBack'), BACK_LABEL[st.jumpFrom]);
    wrap.hidden = false;
  } else {
    wrap.hidden = true;
  }
}

/** Word/traditional/simplified chip → hanzi (§4.4 Jump). */
async function jumpToHanzi(ch, from, query) {
  if (from === 'search') {
    openSearch(query || '');
    $('globalSearch').focus();
    return;
  }
  const loc = data.lookupChar(ch);
  if (!loc) {
    toast(`'${ch}' 한자는 아직 카탈로그에 없습니다.`);
    return;
  }
  // remember where we were (word list scroll + card) on the current entry
  const here = from === 'words' ? { ...(history.state || {}), scroll: wordsView.scrollTop } : history.state;
  history.replaceState(here, '', location.hash);
  activateTab(loc.category);
  setRoute({ view: 'h', chunk: loc.chunkKey, char: ch }, { push: true, state: { jumpFrom: from } });
  updateBackChip();
  await hanziView.show({ chunkKey: loc.chunkKey, char: ch, scroll: true, focus: true });
}

// ------------------------------------------------------------------ tabs
function setupTabs() {
  const cat = data.getCatalog();
  const counts = {};
  for (const c of cat.categories || []) counts[c.id] = c.count;
  const wordTotal = (cat.totals && cat.totals.words) || cat.word_chunks.reduce((a, c) => a + (c.count || 0), 0);
  for (const t of TABS) {
    const el = $(t.el);
    const label = t.id === 'words' ? t.fallback : ((cat.categories || []).find((c) => c.id === t.id) || {}).label_ko || t.fallback;
    const n = t.id === 'words' ? wordTotal : counts[t.id];
    const available = t.id === 'words' ? cat.word_chunks.length > 0 : data.chunksOf(t.id).length > 0;
    mount(el, h('span', null, label), n ? h('span', { class: 'tab-count' }, n.toLocaleString()) : null);
    el.disabled = !available;
    el.setAttribute('aria-disabled', available ? 'false' : 'true');
    if (!available) el.title = '데이터 준비 중';
    el.addEventListener('click', () => selectTab(t.id));
  }
  $('tablist').addEventListener('keydown', (e) => {
    const enabled = TABS.map((t) => $(t.el)).filter((el) => !el.disabled);
    const i = enabled.indexOf(document.activeElement);
    if (i < 0) return;
    let next = null;
    if (e.key === 'ArrowRight') next = enabled[(i + 1) % enabled.length];
    else if (e.key === 'ArrowLeft') next = enabled[(i - 1 + enabled.length) % enabled.length];
    else if (e.key === 'Home') next = enabled[0];
    else if (e.key === 'End') next = enabled[enabled.length - 1];
    if (!next) return;
    e.preventDefault();
    next.focus();
    next.click();
  });
}

function activateTab(id) {
  if (activeTab && activeTab !== id && activeTab !== 'words' && id === 'words') hanziView.deactivate();
  activeTab = id;
  for (const t of TABS) {
    const el = $(t.el);
    const on = t.id === id;
    el.setAttribute('aria-selected', on ? 'true' : 'false');
    el.tabIndex = on ? 0 : -1;
    el.classList.toggle('active', on);
  }
  $('panel-hanzi').hidden = id === 'words';
  $('panel-words').hidden = id !== 'words';
  $('panel-hanzi').setAttribute('aria-labelledby', (TABS.find((t) => t.id === id && t.panel === 'panel-hanzi') || TABS[0]).el);
  document.body.dataset.tab = id;
}

async function selectTab(id) {
  closeSearch({ silent: true });
  $('backChip').hidden = true;
  activateTab(id);
  if (id === 'words') await wordsView.show({});
  else await hanziView.show({ category: id });
}

// ------------------------------------------------------------------ global search
let searchTimer = 0;
let searchLimits = { hanzi: SEARCH_PAGE, words: SEARCH_PAGE };
let lastQuery = '';

function searchOpen() {
  return !$('searchPanel').hidden;
}

function openSearch(q) {
  const input = $('globalSearch');
  if (input.value !== q) input.value = q;
  $('searchPanel').hidden = false;
  input.setAttribute('aria-expanded', 'true');
  runSearch(q, true);
}

function closeSearch({ silent = false } = {}) {
  const panel = $('searchPanel');
  if (panel.hidden) return;
  panel.hidden = true;
  $('globalSearch').setAttribute('aria-expanded', 'false');
  if (!silent && viewRoute) setRoute(viewRoute);
}

function preloadSearch() {
  data.loadSearch('hanzi').catch(() => {});
  data.loadSearch('words').catch(() => {});
}

function chunkKeyOf(list, idx) {
  return list[idx] ? list[idx].key : null;
}

async function runSearch(q, resetLimits) {
  lastQuery = q;
  if (resetLimits) searchLimits = { hanzi: SEARCH_PAGE, words: SEARCH_PAGE };
  const panel = $('searchPanel');
  if (!q.trim()) {
    mount(panel, h('p', { class: 'muted pad' }, '한자(爱 · 愛), 병음(ai · ài · ai4), 한국어 뜻·훈음(사랑)으로 검색하세요.'));
    return;
  }
  const cat = data.getCatalog();
  const catLabel = {};
  for (const c of cat.categories || []) catLabel[c.id] = c.label_ko;
  const [hz, wd] = await Promise.allSettled([data.loadSearch('hanzi'), data.loadSearch('words')]);
  if (q !== lastQuery) return;

  const group = (title, settled, kind) => {
    if (settled.status !== 'fulfilled') {
      return h('section', { class: 'sr-group' }, h('h3', null, title), h('p', { class: 'muted' }, '검색 색인을 아직 불러올 수 없습니다.'));
    }
    const res = kind === 'hanzi' ? searchHanzi(settled.value, q, searchLimits[kind]) : searchWords(settled.value, q, searchLimits[kind]);
    const items = res.results.map((r) => {
      if (kind === 'hanzi') {
        const key = chunkKeyOf(cat.chunks, r.chunk);
        const lang = r.category === 'traditional_only' ? 'zh-Hant' : 'zh-Hans';
        return h('li', null, h('button', { type: 'button', class: 'sr-item', disabled: !key, dataset: { route: formatRoute({ view: 'h', chunk: key || 'x', char: r.char }) } },
          h('span', { class: 'sr-glyph', lang }, r.char),
          h('span', { class: 'sr-py' }, r.pinyin),
          h('span', { class: 'sr-ko' }, [r.hun, r.ko].filter(Boolean).join(' · ')),
          h('span', { class: ['chip', 'cat-' + r.category] }, catLabel[r.category] || r.category)));
      }
      const key = chunkKeyOf(cat.word_chunks, r.chunk);
      return h('li', null, h('button', { type: 'button', class: 'sr-item', disabled: !key, dataset: { route: formatRoute({ view: 'w', chunk: key || 'x', id: r.id }) } },
        h('span', { class: 'sr-glyph', lang: 'zh-Hans' }, r.word),
        r.trad && r.trad !== r.word ? h('span', { class: 'sr-trad', lang: 'zh-Hant' }, r.trad) : null,
        h('span', { class: 'sr-py' }, r.pinyin),
        h('span', { class: 'sr-ko' }, r.ko),
        h('span', { class: 'chip' }, `${r.band}급`)));
    });
    return h('section', { class: 'sr-group' },
      h('h3', null, `${title} `, h('span', { class: 'muted small' }, `${res.total.toLocaleString()}건`)),
      items.length ? h('ul', null, items) : h('p', { class: 'muted' }, '결과 없음'),
      res.total > res.results.length ? h('button', { type: 'button', class: 'more-btn', dataset: { more: kind } }, '더 보기') : null);
  };
  mount(panel, group('한자', hz, 'hanzi'), group('어휘', wd, 'words'));
}

function setupSearch() {
  const input = $('globalSearch');
  const panel = $('searchPanel');
  $('searchForm').addEventListener('submit', (e) => e.preventDefault());
  input.addEventListener('focus', () => {
    preloadSearch();
    if (input.value.trim()) openSearch(input.value);
  }, { once: false });
  input.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      const q = input.value;
      if (!q.trim()) {
        closeSearch();
        return;
      }
      setRoute({ view: 's', q });
      openSearch(q);
    }, 150);
  });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      closeSearch();
      input.blur();
    }
  });
  panel.addEventListener('click', (e) => {
    const more = e.target.closest('[data-more]');
    if (more) {
      searchLimits[more.dataset.more] += SEARCH_PAGE;
      runSearch(lastQuery, false);
      return;
    }
    const item = e.target.closest('[data-route]');
    if (!item) return;
    const route = parseRoute(item.dataset.route);
    closeSearch({ silent: true });
    setRoute(route, { push: true, state: { jumpFrom: 'search' } });
    updateBackChip();
    applyRoute(route);
  });
  document.addEventListener('pointerdown', (e) => {
    if (!searchOpen()) return;
    if (panel.contains(e.target) || $('searchForm').contains(e.target)) return;
    closeSearch();
  });
}

// ------------------------------------------------------------------ misc controls
function setupControls() {
  const btnSpen = $('btnSpen');
  const applySpen = (on) => {
    hanziView.setSpenOnly(on);
    setText(btnSpen, `✒ S펜 전용: ${on ? 'ON' : 'OFF'}`);
    btnSpen.classList.toggle('active', on);
    btnSpen.setAttribute('aria-pressed', on ? 'true' : 'false');
  };
  applySpen(!!getPrefs().spenOnly);
  btnSpen.addEventListener('click', () => {
    const on = !hanziView.board.spenOnly;
    applySpen(on);
    setPref('spenOnly', on);
    hanziView.setFeedback(on ? 'S펜 전용 모드 ON (손바닥/손가락 터치 무시)' : 'S펜 전용 모드 OFF (터치/마우스 모두 허용)', '');
  });

  $('jsonFileInput').addEventListener('change', async (e) => {
    const file = e.target.files && e.target.files[0];
    e.target.value = '';
    $('moreMenu').open = false;
    if (!file) return;
    if (file.size > 16 * 1024 * 1024) {
      toast('파일이 너무 큽니다 (16MB 초과).');
      return;
    }
    let json;
    try {
      json = JSON.parse(await file.text());
    } catch (err) {
      toast('JSON 파싱 오류: ' + err.message);
      return;
    }
    const v = validateChunk(json, 'hanzi');
    if (!v.ok) {
      toast('유효하지 않은 한자 JSON: ' + v.error);
      return;
    }
    const entry = data.setCustomChunk(v.records, file.name.slice(0, 60));
    closeSearch({ silent: true });
    activateTab(entry.category);
    await hanziView.showCustom(entry);
    toast(`"${file.name}" 불러오기 완료 (${v.records.length}자, 메모리에만 보관)`);
  });

  $('btnBack').addEventListener('click', () => history.back());

  document.addEventListener('keydown', (e) => {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    const t = e.target;
    if (t && (t.closest('input, select, textarea, [contenteditable], [role="tablist"]'))) return;
    if (activeTab === 'words' || searchOpen()) return;
    e.preventDefault();
    hanziView.step(e.key === 'ArrowRight' ? 1 : -1);
  });

  window.addEventListener('popstate', () => {
    updateBackChip();
    const st = history.state || {};
    applyRoute(parseRoute(location.hash), { scroll: typeof st.scroll === 'number' ? st.scroll : undefined });
  });
  window.addEventListener('hashchange', () => {
    // manual edits of the URL (pushState/replaceState never fire hashchange; popstate already handled)
    if (location.hash === lastAppliedHash) return;
    applyRoute(parseRoute(location.hash));
  });
}

function datasetPill() {
  const cat = data.getCatalog();
  const el = $('datasetMeta');
  if (data.isLegacy()) {
    setText(el, 'catalog.json 없음 · HSK 1급만 표시');
    el.classList.add('warn');
    return;
  }
  const t = cat.totals || {};
  const hz = data.chunksOf('hsk').concat(data.chunksOf('ext_simp'), data.chunksOf('traditional_only'))
    .reduce((a, c) => a + (c.count || 0), 0);
  setText(el, `${cat.hsk_standard || 'HSK 3.0'} · 한자 ${hz.toLocaleString()}${t.hanzi && t.hanzi !== hz ? ` / ${t.hanzi.toLocaleString()}` : ''}자`);
}

// ------------------------------------------------------------------ boot
async function boot() {
  setupPwa();
  initAudio({ message: (m, c) => (hanziView && activeTab !== 'words' ? hanziView.setFeedback(m, c) : toast(m)) });
  await data.loadCatalog();
  hanziView = new HanziView({ onRouteChange: onViewRoute, onJump: jumpToHanzi, toast });
  wordsView = new WordsView({ onRouteChange: onViewRoute, onJump: jumpToHanzi });
  setupTabs();
  setupSearch();
  setupControls();
  datasetPill();

  let route = parseRoute(location.hash);
  if (route.view === 'home') {
    const last = safeGet(KEYS.lastRoute, null);
    route = typeof last === 'string' ? parseRoute(last) : route;
    if (route.view === 'home' || route.view === 's') route = defaultRoute();
    history.replaceState(null, '', formatRoute(route));
  }
  updateBackChip();
  await applyRoute(route);
  clear($('bootMsg'));
}

boot().catch((err) => {
  console.error(err);
  const el = $('bootMsg');
  if (el) setText(el, '앱을 시작하지 못했습니다: ' + err.message);
});
