// Hanzi tabs (hsk / ext_simp / traditional_only): chunk selector, mode + text filter, grid
// (rendered once per filter/chunk change, delegated clicks — B4), info panel, lazy step thumbnails.
import { h, svg, clear, mount, frag, $, setText, safeAttr } from './dom.js';
import { Board, arrowNodes } from './board.js';
import * as data from './data.js';
import { hanziProgress } from './store.js';
import { pinyinPlain } from './search.js';
import { play } from './audio.js';

const CAT_LABEL = { hsk: 'HSK', ext_simp: '확장 간체자', traditional_only: '번체 전용' };

function langOf(rec) {
  return rec && rec.category === 'traditional_only' ? 'zh-Hant' : 'zh-Hans';
}

function firstPinyin(rec) {
  return (rec.readings && rec.readings[0] && rec.readings[0].pinyin) || '';
}

function firstKo(rec) {
  const r = rec.readings && rec.readings[0];
  return r && Array.isArray(r.modern_meanings_ko) ? r.modern_meanings_ko.slice(0, 2).join(', ') : '';
}

function isSpecial(c) {
  const q = c.qa_flags || {};
  return !!(c.is_polyphone || q.has_1_to_n_traditional || q.has_meaning_divergence_ko_zh);
}

function hunOf(c) {
  if (c.category === 'traditional_only') return c.hun_eum_ko || '';
  return (c.traditional_variants || []).map((t) => t.hun_eum_ko || '').join(' ');
}

export class HanziView {
  constructor({ onRouteChange, onJump, toast }) {
    this.onRouteChange = onRouteChange;
    this.onJump = onJump;
    this.toast = toast;
    this.category = 'hsk';
    this.chunkKey = null;
    this.records = [];
    this.keys = []; // parallel lower-case search keys
    this.filtered = []; // indices into records
    this.tiles = [];
    this.idx = -1;
    this.lastChunkByCat = {};
    this.lastCharByChunk = {};
    this.loadToken = 0;
    this.thumbObserver = null;
    this.thumbs = [];

    this.el = {
      chunk: $('chunkSelect'),
      mode: $('modeFilter'),
      filter: $('listFilter'),
      grid: $('charGrid'),
      progress: $('progressBar'),
      progressText: $('progressText'),
      feedbackBar: $('feedbackBar'),
      feedbackMsg: $('feedbackMsg'),
      counter: $('strokeCounter'),
      canvas: $('drawCanvas'),
      stage: $('canvasStage'),
      hero: $('heroChar'),
      badges: $('heroBadges'),
      sub: $('heroSub'),
      info: $('infoSections'),
      steps: $('stepStrip'),
      btnAnimate: $('btnAnimate'),
      btnGuide: $('btnGuide'),
    };

    this.board = new Board({
      svgEl: $('guideSvg'),
      canvas: this.el.canvas,
      onFeedback: (m, c) => this.setFeedback(m, c),
      onComplete: (rec) => this._completed(rec),
      onStrokeChange: (cur, n) => this._strokeChanged(cur, n),
      onAnimState: (running) => {
        setText(this.el.btnAnimate, running ? '■ 정지' : '▶ 필순 보기');
        this.el.btnAnimate.setAttribute('aria-pressed', running ? 'true' : 'false');
      },
    });
    this._bind();
  }

  _bind() {
    const e = this.el;
    e.chunk.addEventListener('change', () => this.show({ chunkKey: e.chunk.value }));
    e.mode.addEventListener('change', () => this.applyFilters());
    let t = 0;
    e.filter.addEventListener('input', () => {
      clearTimeout(t);
      t = setTimeout(() => this.applyFilters(), 120);
    });
    e.grid.addEventListener('click', (ev) => {
      const tile = ev.target.closest('.char-tile');
      if (!tile || !e.grid.contains(tile)) return;
      this.select(Number(tile.dataset.i));
    });
    e.btnAnimate.addEventListener('click', () => this.board.toggleAnimation());
    e.btnGuide.addEventListener('click', () => {
      const on = !this.board.showGuide;
      this.board.setGuide(on);
      setText(e.btnGuide, `가이드: ${on ? 'ON' : 'OFF'}`);
      e.btnGuide.classList.toggle('active', on);
      e.btnGuide.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    $('btnHint').addEventListener('click', () => {
      this.board.hint();
      this.setFeedback(`${this.board.current + 1}획 시작점과 화살표 방향을 확인하세요.`, '');
    });
    $('btnReset').addEventListener('click', () => {
      this.board.reset();
      this.setFeedback('초기화되었습니다. 1획부터 다시 써 보세요.', '');
    });
    $('btnSpeak').addEventListener('click', () => this.speak());
    $('btnPrev').addEventListener('click', () => this.step(-1));
    $('btnNext').addEventListener('click', () => this.step(1));
    e.steps.addEventListener('click', (ev) => {
      const b = ev.target.closest('.step-mini');
      if (!b) return;
      const i = Number(b.dataset.s);
      this.board.setStroke(i, { hint: true });
      this.setFeedback(`${i + 1}획부터 다시 연습합니다.`, '');
    });
    e.info.addEventListener('click', (ev) => {
      const chip = ev.target.closest('[data-jump]');
      if (chip) this.onJump(chip.dataset.jump, 'hanzi');
      const ex = ev.target.closest('[data-search]');
      if (ex) this.onJump(null, 'search', ex.dataset.search);
    });
  }

  setSpenOnly(on) {
    this.board.setSpenOnly(on);
  }

  get current() {
    return this.idx >= 0 ? this.records[this.filtered[this.idx]] : null;
  }

  get isDrawing() {
    return this.board.isDrawing;
  }

  deactivate() {
    this.board.cancelAnimation();
    this.board.abortPointer();
  }

  setFeedback(msg, cls = '') {
    this.el.feedbackBar.className = 'feedback-bar' + (cls ? ' ' + cls : '');
    setText(this.el.feedbackMsg, msg);
  }

  _populateChunkSelect() {
    const chunks = data.chunksOf(this.category).slice();
    const custom = data.getCustomEntry();
    if (custom && custom.category === this.category) chunks.push(custom);
    mount(this.el.chunk, chunks.map((c) => h('option', { value: c.key },
      c.count ? `${c.label_ko || c.key} (${c.count.toLocaleString()}자)` : (c.label_ko || c.key))));
    this.el.chunk.disabled = chunks.length === 0;
    return chunks;
  }

  /**
   * Show a category / chunk / char. Resolves once the chunk is rendered.
   * @param {{category?:string, chunkKey?:string, char?:string|null, scroll?:boolean, focus?:boolean}} o
   */
  async show(o = {}) {
    let { category, chunkKey } = o;
    const entry = chunkKey ? data.chunkByKey(chunkKey) : null;
    if (entry) category = entry.category;
    else chunkKey = null;
    category = category || this.category;
    this.category = category;
    const chunks = this._populateChunkSelect();
    if (!chunkKey) {
      const last = this.lastChunkByCat[category];
      chunkKey = last && data.chunkByKey(last) ? last : (chunks[0] && chunks[0].key);
    }
    if (!chunkKey) {
      this.setFeedback('이 범주의 데이터가 아직 없습니다.', 'err');
      return false;
    }
    this.el.chunk.value = chunkKey;
    this.lastChunkByCat[category] = chunkKey;

    if (chunkKey !== this.chunkKey) {
      this.board.cancelAnimation();
      this.board.abortPointer();
      const my = ++this.loadToken;
      this.setFeedback(`${(data.chunkByKey(chunkKey) || {}).label_ko || chunkKey} 데이터를 불러오는 중...`, '');
      let records;
      try {
        records = await data.loadChunk(chunkKey);
      } catch (err) {
        if (my === this.loadToken) this.setFeedback(err.message, 'err');
        return false;
      }
      if (my !== this.loadToken) return false; // superseded by a newer navigation
      this.chunkKey = chunkKey;
      this.records = records;
      this.keys = records.map((c) => [
        c.char,
        (c.readings || []).map((r) => pinyinPlain(r.pinyin)).join(' '),
        (c.readings || []).map((r) => (r.modern_meanings_ko || []).join(' ')).join(' '),
        hunOf(c),
        (c.traditional_variants || []).map((t) => t.trad).join(''),
        (c.simplified_ref || []).join(''),
      ].join(' ').toLowerCase());
      this._populateChunkSelect();
      this.el.chunk.value = chunkKey;
      this.el.filter.value = '';
      this.applyFilters({ keepChar: o.char || this.lastCharByChunk[chunkKey] || null, silent: true });
    }

    if (o.char) {
      let fi = this._findFiltered(o.char);
      if (fi < 0 && this.records.some((r) => r.char === o.char)) {
        this.el.mode.value = 'all';
        this.el.filter.value = '';
        this.applyFilters({ keepChar: o.char, silent: true });
        fi = this._findFiltered(o.char);
      }
      if (fi >= 0 && fi !== this.idx) this.select(fi, { silent: true });
      if (fi >= 0 && o.scroll) this._revealTile(fi);
    } else if (this.idx < 0 && this.filtered.length) {
      this.select(0, { silent: true });
    }
    if (o.focus) this.el.stage.focus({ preventScroll: false });
    this._emitRoute();
    return true;
  }

  _findFiltered(ch) {
    for (let i = 0; i < this.filtered.length; i++) {
      if (this.records[this.filtered[i]].char === ch) return i;
    }
    return -1;
  }

  applyFilters({ keepChar = null, silent = false } = {}) {
    const mode = this.el.mode.value;
    const q = this.el.filter.value.trim().toLowerCase();
    const qp = pinyinPlain(q);
    const prev = keepChar || (this.current && this.current.char);
    const out = [];
    for (let i = 0; i < this.records.length; i++) {
      const c = this.records[i];
      if (mode === 'handwritten' && !c.is_handwritten) continue;
      if (mode === 'special' && !isSpecial(c)) continue;
      if (mode === 'todo' && hanziProgress.has(c.char)) continue;
      if (q && !this.keys[i].includes(q) && !(qp && this.keys[i].includes(qp))) continue;
      out.push(i);
    }
    this.filtered = out;
    this._renderGrid();
    this._updateProgress();
    if (!out.length) {
      this.idx = -1;
      this.board.setRecord(null);
      this._renderInfo(null);
      this.setFeedback('필터 조건에 맞는 한자가 없습니다.', 'err');
      return;
    }
    const found = prev ? this._findFiltered(prev) : -1;
    this.select(found >= 0 ? found : 0, { silent });
  }

  _renderGrid() {
    const f = frag();
    this.tiles = this.filtered.map((ri, i) => {
      const c = this.records[ri];
      const py = firstPinyin(c);
      const tile = h('button', {
        type: 'button',
        class: ['char-tile', hanziProgress.has(c.char) && 'done'],
        lang: langOf(c),
        'aria-label': `${c.char} ${py} ${firstKo(c)}`.trim(),
        dataset: { i },
      }, h('span', { class: 'g' }, c.char), h('span', { class: 'p' }, py));
      f.appendChild(tile);
      return tile;
    });
    mount(this.el.grid, f);
    this.idx = -1;
  }

  _updateProgress() {
    const total = this.records.length;
    let done = 0;
    for (const c of this.records) if (hanziProgress.has(c.char)) done += 1;
    this.el.progress.max = total || 1;
    this.el.progress.value = done;
    setText(this.el.progressText, `${done} / ${total}`);
  }

  select(i, { silent = false } = {}) {
    if (i < 0 || i >= this.filtered.length) return;
    const prevTile = this.tiles[this.idx];
    if (prevTile) {
      prevTile.classList.remove('selected');
      prevTile.removeAttribute('aria-current');
    }
    this.idx = i;
    const tile = this.tiles[i];
    tile.classList.add('selected');
    tile.setAttribute('aria-current', 'true');
    const rec = this.current;
    this.lastCharByChunk[this.chunkKey] = rec.char;
    this.board.setRecord(rec);
    this._renderInfo(rec);
    this.setFeedback('1획 시작점(빨간 점)에서 순서대로 써 보세요.', '');
    if (!silent) {
      this._revealTile(i);
      this._emitRoute();
    }
  }

  /** Scroll only the grid container (never the page) so the tile is visible. */
  _revealTile(i) {
    const tile = this.tiles[i];
    const g = this.el.grid;
    if (!tile || !g.clientHeight) return;
    const top = tile.offsetTop;
    const bottom = top + tile.offsetHeight;
    if (top < g.scrollTop) g.scrollTop = Math.max(0, top - 4);
    else if (bottom > g.scrollTop + g.clientHeight) g.scrollTop = bottom - g.clientHeight + 4;
  }

  step(d) {
    if (!this.filtered.length) return;
    const n = this.filtered.length;
    this.select(((this.idx < 0 ? 0 : this.idx) + d + n) % n);
  }

  speak() {
    const c = this.current;
    if (c) play(c.char, c.char);
  }

  route() {
    return { view: 'h', chunk: this.chunkKey, char: this.current ? this.current.char : null };
  }

  _emitRoute() {
    if (this.chunkKey && this.chunkKey !== 'custom') this.onRouteChange(this.route());
  }

  _completed(rec) {
    hanziProgress.add(rec.char);
    const t = this.tiles[this.idx];
    if (t && this.current === rec) t.classList.add('done');
    this._updateProgress();
    play(rec.char, rec.char);
  }

  _strokeChanged(cur, n) {
    setText(this.el.counter, `${cur} / ${n}획`);
    this.thumbs.forEach((t, i) => t.classList.toggle('active', i === cur));
    const c = this.board.rec;
    if (c) this.el.canvas.setAttribute('aria-label', `${c.char} 쓰기 판 — ${cur} / ${n}획 완료`);
  }

  // ------------------------------------------------------------ info panel
  _chip(ch, { lang = 'zh-Hans', title = '' } = {}) {
    const loc = data.lookupChar(ch);
    if (loc && !(this.current && this.current.char === ch)) {
      return h('button', { type: 'button', class: 'chip link', lang, 'data-jump': ch, title: title || `${ch} 보기` }, ch);
    }
    return h('span', { class: 'chip', lang }, ch);
  }

  _renderInfo(c) {
    const e = this.el;
    if (this.thumbObserver) this.thumbObserver.disconnect();
    this.thumbs = [];
    if (!c) {
      setText(e.hero, '-');
      clear(e.badges);
      setText(e.sub, '');
      clear(e.info);
      clear(e.steps);
      return;
    }
    const lang = langOf(c);
    setText(e.hero, c.char);
    e.hero.setAttribute('lang', lang);
    e.hero.setAttribute('aria-label', `${c.char} ${firstPinyin(c)} ${firstKo(c)}`.trim());

    const badges = [];
    if (c.category === 'hsk') badges.push(h('span', { class: 'badge b-lvl' }, `HSK ${c.hsk_band || c.hsk_level}급`));
    else if (c.category === 'ext_simp') badges.push(h('span', { class: 'badge b-ext' }, '확장 간체자'));
    else badges.push(h('span', { class: 'badge b-trad' }, '번체 전용'));
    const q = c.qa_flags || {};
    if (c.is_handwritten) badges.push(h('span', { class: 'badge b-hw' }, '필기 지정'));
    if (c.is_polyphone) badges.push(h('span', { class: 'badge b-poly' }, '다음자(多音字)'));
    if (q.has_1_to_n_traditional) badges.push(h('span', { class: 'badge b-1n' }, c.category === 'traditional_only' ? '1:N 형제 번체' : '1:N 번체 주의'));
    if (q.has_meaning_divergence_ko_zh) badges.push(h('span', { class: 'badge b-div' }, '한·중 의미 분화'));
    if (q.is_radical_form) badges.push(h('span', { class: 'badge b-rad' }, '부수 형태'));
    mount(e.badges, badges);

    const n = c.geometry.strokes.length;
    setText(e.sub, `#${String(c.id).padStart(4, '0')} · ${c.codepoint || ''} · 부수 ${c.radical || '-'} · ${n}획` +
      (c.frequency_rank ? ` · 빈도 #${c.frequency_rank}` : ''));

    const sections = [];
    sections.push(this._section('현대 중국어 병음 · 뜻', (c.readings || []).map((r) => h('div', { class: 'reading-item' },
      h('span', { class: 'py' }, r.pinyin),
      h('span', { class: 'ko-mean' }, (r.modern_meanings_ko || []).join(', ')),
      r.usage_note_ko ? h('div', { class: 'note' }, `※ ${r.usage_note_ko}`) : null))));

    if (c.category === 'traditional_only') {
      sections.push(this._section('대응 간체자', h('div', { class: 'chips' },
        (c.simplified_ref || []).map((s) => this._chip(s, { lang: 'zh-Hans' })),
        c.simplified_ref_resolved === false ? h('span', { class: 'muted small' }, '(데이터셋 밖 간체자)') : null)));
      const kh = (c.unihan_khangul || []).join('/');
      sections.push(this._section('고유 훈음', h('div', { class: 'trad-item' },
        h('strong', null, c.hun_eum_ko || '-'),
        h('span', { class: 'muted small' }, kh ? ` (Unihan: ${kh})` : ' (Unihan 훈음 없음)'))));
      if (c.distinction_note_ko) sections.push(this._section('구분 설명', h('div', { class: 'note-box' }, c.distinction_note_ko)));
      if ((c.sibling_traditionals || []).length) {
        sections.push(this._section('같은 간체자의 다른 번체자', h('div', { class: 'chips' },
          c.sibling_traditionals.map((s) => this._chip(s, { lang: 'zh-Hant' })))));
      }
    } else if ((c.traditional_variants || []).length) {
      sections.push(this._section('대응 번체자 · 한국 훈음 (Unihan 1:N 매핑)', c.traditional_variants.map((tv) => {
        const kh = (tv.unihan_khangul || []).join('/');
        const glyph = tv.trad !== c.char && data.hasChar(tv.trad)
          ? h('button', { type: 'button', class: 'trad-glyph link', lang: 'zh-Hant', 'data-jump': tv.trad, title: `${tv.trad} 보기` }, tv.trad)
          : h('span', { class: 'trad-glyph', lang: 'zh-Hant' }, tv.trad);
        return h('div', { class: 'trad-item' },
          glyph,
          h('strong', null, tv.hun_eum_ko || '-'),
          h('span', { class: 'muted small' }, ` (${tv.is_same_as_simplified ? '간·번 동일' : '번체'} · Unihan: ${kh || '-'})`),
          tv.distinction_note_ko ? h('div', { class: 'note' }, tv.distinction_note_ko) : null);
      })));
    }

    if ((c.examples || []).length) {
      sections.push(this._section('대표 활용 단어', c.examples.map((ex) => h('div', { class: 'ex-row' },
        h('button', { type: 'button', class: 'ex-w link', lang: 'zh-Hans', 'data-search': ex.word, title: `"${ex.word}" 검색` }, ex.word),
        ex.trad_word && ex.trad_word !== ex.word ? h('span', { class: 'ex-t', lang: 'zh-Hant' }, `(${ex.trad_word})`) : null,
        h('span', { class: 'ex-p' }, ex.pinyin || ''),
        h('span', { class: 'ex-m' }, ex.meaning_ko || '')))));
    }
    mount(e.info, sections);
    this._renderThumbs(c);
  }

  _section(title, ...body) {
    return h('div', { class: 'card-section' }, h('div', { class: 'sec-title' }, title), body);
  }

  _renderThumbs(c) {
    const strokes = c.geometry.strokes;
    const medians = c.geometry.medians;
    const f = frag();
    this.thumbs = strokes.map((_, s) => {
      const b = h('button', { type: 'button', class: 'step-mini', dataset: { s }, 'aria-label': `${s + 1}획부터 연습` },
        h('span', null, String(s + 1)));
      f.appendChild(b);
      return b;
    });
    mount(this.el.steps, f);
    const fill = (b) => {
      if (b.dataset.filled) return;
      b.dataset.filled = '1';
      const s = Number(b.dataset.s);
      const g = svg('svg', { viewBox: '0 0 1024 1024', 'aria-hidden': 'true', focusable: 'false' });
      for (let k = 0; k <= s; k++) {
        const p = svg('path', { class: k === s ? 'th-cur' : 'th-prev' });
        safeAttr(p, 'd', strokes[k]);
        g.appendChild(p);
      }
      g.append(...arrowNodes(medians[s], 'th'));
      b.appendChild(g);
    };
    if ('IntersectionObserver' in globalThis) {
      this.thumbObserver = new IntersectionObserver((entries) => {
        for (const en of entries) {
          if (en.isIntersecting) {
            fill(en.target);
            this.thumbObserver.unobserve(en.target);
          }
        }
      }, { rootMargin: '120px' });
      this.thumbs.forEach((b) => this.thumbObserver.observe(b));
    } else {
      this.thumbs.forEach(fill);
    }
    this.thumbs.forEach((t, i) => t.classList.toggle('active', i === this.board.current));
  }

  /** Called after a JSON import was registered as the "custom" chunk. */
  async showCustom(entry) {
    this.chunkKey = null; // force reload even if "custom" was shown before
    return this.show({ category: entry.category, chunkKey: 'custom' });
  }
}
