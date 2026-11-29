// HSK official vocabulary tab: band selector, in-band filter, cards paged by 100 with an
// IntersectionObserver sentinel, detail panel and constituent-character chips (word → hanzi jump).
import { h, clear, mount, frag, $, setText } from './dom.js';
import * as data from './data.js';
import { wordsProgress } from './store.js';
import { pinyinPlain } from './search.js';
import { play } from './audio.js';

const PAGE = 100;

export const POS_KO = Object.freeze({
  n: '명사', v: '동사', adj: '형용사', adv: '부사', mw: '양사', num: '수사', pron: '대명사',
  prep: '개사', conj: '접속사', part: '조사', aux: '조동사', intj: '감탄사', onom: '의성어',
  pref: '접두사', suf: '접미사', phr: '구',
});

function posLabels(w) {
  return (w.pos || []).map((p) => h('span', { class: 'pos-tag', title: p }, POS_KO[p] || p));
}

export class WordsView {
  constructor({ onRouteChange, onJump }) {
    this.onRouteChange = onRouteChange;
    this.onJump = onJump;
    this.chunkKey = null;
    this.words = [];
    this.keys = [];
    this.filtered = [];
    this.rendered = 0;
    this.selectedId = null;
    this.cards = new Map(); // id -> card element
    this.loadToken = 0;
    this.el = {
      band: $('bandSelect'),
      filter: $('wordFilter'),
      count: $('wordCount'),
      list: $('wordList'),
      detail: $('wordDetail'),
      status: $('wordStatus'),
    };
    this.sentinel = h('div', { class: 'sentinel', 'aria-hidden': 'true' });
    this.observer = 'IntersectionObserver' in globalThis
      ? new IntersectionObserver((en) => { if (en.some((x) => x.isIntersecting)) this._renderMore(); }, { root: this.el.list, rootMargin: '400px' })
      : null;
    this._bind();
  }

  _bind() {
    const e = this.el;
    e.band.addEventListener('change', () => this.show({ chunkKey: e.band.value }));
    let t = 0;
    e.filter.addEventListener('input', () => {
      clearTimeout(t);
      t = setTimeout(() => this.applyFilter(), 150);
    });
    const onClick = (ev) => {
      const act = ev.target.closest('[data-act]');
      if (!act) return;
      const id = Number(act.dataset.id);
      const w = this.words.find((x) => x.id === id);
      if (act.dataset.act === 'speak' && w) play(w.audio_key || w.word, w.word);
      else if (act.dataset.act === 'jump') this.onJump(act.dataset.char, 'words');
      else if (act.dataset.act === 'select' && w) this.select(id, { emit: true });
      else if (act.dataset.act === 'learned' && w) {
        const on = wordsProgress.toggle(id);
        act.setAttribute('aria-pressed', on ? 'true' : 'false');
        setText(act, on ? '✓ 외웠어요' : '외웠어요 표시');
        const card = this.cards.get(id);
        if (card) card.classList.toggle('done', on);
      }
    };
    e.list.addEventListener('click', onClick);
    e.detail.addEventListener('click', onClick);
  }

  get scrollTop() {
    return this.el.list.scrollTop;
  }

  _populateBands() {
    const chunks = (data.getCatalog() || {}).word_chunks || [];
    mount(this.el.band, chunks.map((c) => h('option', { value: c.key },
      c.count ? `${c.label_ko || c.key} (${c.count.toLocaleString()}개)` : (c.label_ko || c.key))));
    this.el.band.disabled = chunks.length === 0;
    return chunks;
  }

  /** @param {{chunkKey?:string, id?:number|null, scroll?:number}} o */
  async show(o = {}) {
    const chunks = this._populateBands();
    let key = o.chunkKey && data.wordChunkByKey(o.chunkKey) ? o.chunkKey : (this.chunkKey || (chunks[0] && chunks[0].key));
    if (!key) {
      setText(this.el.status, '어휘 데이터가 아직 없습니다.');
      return false;
    }
    this.el.band.value = key;
    if (key !== this.chunkKey) {
      const my = ++this.loadToken;
      setText(this.el.status, '어휘를 불러오는 중...');
      let words;
      try {
        words = await data.loadWordChunk(key);
      } catch (err) {
        if (my === this.loadToken) setText(this.el.status, err.message);
        return false;
      }
      if (my !== this.loadToken) return false;
      this.chunkKey = key;
      this.words = words;
      this.keys = words.map((w) => [w.word, w.trad_word || '', pinyinPlain(w.pinyin || ''),
        (w.meanings_ko || []).join(' '), w.entry || ''].join(' ').toLowerCase());
      this.el.filter.value = '';
      this.selectedId = null;
      this.applyFilter();
    }
    setText(this.el.status, '');
    const id = Number.isInteger(o.id) ? o.id : this.selectedId;
    if (id) {
      this._ensureRendered(id);
      this.select(id, { emit: false });
    } else if (!this.selectedId) {
      this._renderDetail(null);
    }
    if (typeof o.scroll === 'number') this.el.list.scrollTop = o.scroll;
    else if (o.id && this.cards.get(o.id)) this._reveal(this.cards.get(o.id));
    this._emitRoute();
    return true;
  }

  applyFilter() {
    const q = this.el.filter.value.trim().toLowerCase();
    const qp = pinyinPlain(q);
    this.filtered = [];
    for (let i = 0; i < this.words.length; i++) {
      if (!q || this.keys[i].includes(q) || (qp && this.keys[i].includes(qp))) this.filtered.push(this.words[i]);
    }
    setText(this.el.count, `${this.filtered.length.toLocaleString()} / ${this.words.length.toLocaleString()}개`);
    this.rendered = 0;
    this.cards.clear();
    if (this.observer) this.observer.unobserve(this.sentinel);
    clear(this.el.list);
    this.el.list.scrollTop = 0;
    this._renderMore();
  }

  /** Scroll only the list container (never the page). */
  _reveal(card) {
    const l = this.el.list;
    if (!l.clientHeight) return;
    const top = card.offsetTop;
    const bottom = top + card.offsetHeight;
    if (top < l.scrollTop) l.scrollTop = Math.max(0, top - 4);
    else if (bottom > l.scrollTop + l.clientHeight) l.scrollTop = bottom - l.clientHeight + 4;
  }

  _ensureRendered(id) {
    const pos = this.filtered.findIndex((w) => w.id === id);
    while (pos >= this.rendered && this.rendered < this.filtered.length) this._renderMore();
  }

  _renderMore() {
    if (this.rendered >= this.filtered.length) return;
    const f = frag();
    const end = Math.min(this.filtered.length, this.rendered + PAGE);
    for (let i = this.rendered; i < end; i++) {
      const card = this._card(this.filtered[i]);
      this.cards.set(this.filtered[i].id, card);
      f.appendChild(card);
    }
    this.rendered = end;
    if (this.observer) this.observer.unobserve(this.sentinel);
    this.sentinel.remove();
    this.el.list.appendChild(f);
    if (this.rendered < this.filtered.length) {
      this.el.list.appendChild(this.sentinel);
      if (this.observer) this.observer.observe(this.sentinel);
      else this.el.list.appendChild(h('button', { type: 'button', class: 'more-btn', on: { click: (ev) => { ev.currentTarget.remove(); this._renderMore(); } } }, '더 보기'));
    }
  }

  _chips(w) {
    return h('div', { class: 'chips' }, (w.chars || Array.from(w.word)).map((ch) => (data.hasChar(ch)
      ? h('button', { type: 'button', class: 'chip link', lang: 'zh-Hans', 'data-act': 'jump', 'data-char': ch, title: `${ch} 한자 쓰기로 이동` }, ch)
      : h('span', { class: 'chip', lang: 'zh-Hans', title: '아직 카탈로그에 없는 한자' }, ch))));
  }

  _card(w) {
    return h('article', { class: ['word-card', wordsProgress.has(w.id) && 'done', w.id === this.selectedId && 'selected'], dataset: { id: w.id } },
      h('button', { type: 'button', class: 'wc-main', 'data-act': 'select', 'data-id': w.id, 'aria-label': `${w.word} ${w.pinyin || ''} ${(w.meanings_ko || []).join(', ')}` },
        h('span', { class: 'wc-word', lang: 'zh-Hans' }, w.word),
        w.trad_word && w.trad_word !== w.word ? h('span', { class: 'wc-trad', lang: 'zh-Hant' }, w.trad_word) : null,
        h('span', { class: 'wc-py' }, w.pinyin || ''),
        h('span', { class: 'wc-pos' }, posLabels(w)),
        h('span', { class: 'wc-ko' }, (w.meanings_ko || []).join('; '))),
      w.usage_note_ko ? h('div', { class: 'note' }, `※ ${w.usage_note_ko}`) : null,
      h('div', { class: 'wc-foot' },
        h('button', { type: 'button', class: 'icon-btn', 'data-act': 'speak', 'data-id': w.id, 'aria-label': `${w.word} 발음 듣기` }, '🔊'),
        this._chips(w)));
  }

  select(id, { emit = true } = {}) {
    const w = this.words.find((x) => x.id === id);
    if (!w) return;
    const prev = this.cards.get(this.selectedId);
    if (prev) prev.classList.remove('selected');
    this.selectedId = id;
    const card = this.cards.get(id);
    if (card) card.classList.add('selected');
    this._renderDetail(w);
    if (emit) this._emitRoute();
  }

  _renderDetail(w) {
    if (!w) {
      mount(this.el.detail, h('p', { class: 'muted' }, '단어를 선택하면 자세한 정보와 구성 한자가 표시됩니다.'));
      return;
    }
    const learned = wordsProgress.has(w.id);
    const levels = (w.levels || []).map((l) => `${l}급`).join(', ');
    mount(this.el.detail,
      h('div', { class: 'wd-head' },
        h('span', { class: 'wd-word', lang: 'zh-Hans' }, w.word),
        w.trad_word && w.trad_word !== w.word ? h('span', { class: 'wd-trad', lang: 'zh-Hant' }, w.trad_word) : null,
        h('button', { type: 'button', class: 'icon-btn', 'data-act': 'speak', 'data-id': w.id, 'aria-label': `${w.word} 발음 듣기` }, '🔊')),
      h('div', { class: 'wd-py' }, w.pinyin || '', (w.pinyin_alt || []).length ? h('span', { class: 'muted small' }, ` (또는 ${w.pinyin_alt.join(', ')})`) : null),
      h('div', { class: 'badges' },
        h('span', { class: 'badge b-lvl' }, `HSK ${w.hsk_band || w.hsk_level}급`),
        levels && (w.levels || []).length > 1 ? h('span', { class: 'badge b-poly' }, `등장 급수: ${levels}`) : null,
        w.sense ? h('span', { class: 'badge b-div' }, `의미 ${w.sense}`) : null,
        posLabels(w)),
      h('div', { class: 'card-section' }, h('div', { class: 'sec-title' }, '뜻'),
        h('ol', { class: 'meanings' }, (w.meanings_ko || []).map((m) => h('li', null, m)))),
      w.usage_note_ko ? h('div', { class: 'card-section' }, h('div', { class: 'sec-title' }, '용법'), h('div', { class: 'note' }, w.usage_note_ko)) : null,
      (w.alt_forms || []).length ? h('div', { class: 'card-section' }, h('div', { class: 'sec-title' }, '다른 형태'),
        h('div', { class: 'chips' }, w.alt_forms.map((a) => h('span', { class: 'chip', lang: 'zh-Hans' }, a)))) : null,
      h('div', { class: 'card-section' }, h('div', { class: 'sec-title' }, '구성 한자 (눌러서 쓰기 연습)'), this._chips(w)),
      h('button', { type: 'button', class: learned ? 'active' : '', 'data-act': 'learned', 'data-id': w.id, 'aria-pressed': learned ? 'true' : 'false' },
        learned ? '✓ 외웠어요' : '외웠어요 표시'));
  }

  route() {
    return { view: 'w', chunk: this.chunkKey, id: this.selectedId };
  }

  _emitRoute() {
    if (this.chunkKey) this.onRouteChange(this.route());
  }
}
