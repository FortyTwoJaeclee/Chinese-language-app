// Board controller: persistent SVG <path> per stroke toggled by classes, arrow group, canvas ink,
// pointer logic (B6) and token-guarded rAF stroke-order animation (B5).
// Geometry is pre-normalised to the 0..1024 top-left space; no runtime y-flip anywhere.
import { svg, clear, safeAttr } from './dom.js';
import { evaluateStroke } from './grading.js';

const SIZE = 1024;

export function arrowNodes(pts, cls = '') {
  if (!Array.isArray(pts) || pts.length < 2) return [];
  const [x1, y1] = pts[pts.length - 2];
  const [x2, y2] = pts[pts.length - 1];
  const ang = Math.atan2(y2 - y1, x2 - x1);
  const len = 56;
  const spread = 0.5;
  const a1 = [x2 - len * Math.cos(ang - spread), y2 - len * Math.sin(ang - spread)];
  const a2 = [x2 - len * Math.cos(ang + spread), y2 - len * Math.sin(ang + spread)];
  const fmt = (p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`;
  return [
    svg('polyline', { class: ['arrow-path', cls], points: pts.map(fmt).join(' ') }),
    svg('circle', { class: ['arrow-start', cls], cx: pts[0][0], cy: pts[0][1], r: 26 }),
    svg('polygon', { class: ['arrow-head', cls], points: [fmt([x2, y2]), fmt(a1), fmt(a2)].join(' ') }),
  ];
}

export function gridNodes() {
  return [
    svg('line', { class: 'g-main', x1: 512, y1: 0, x2: 512, y2: SIZE }),
    svg('line', { class: 'g-main', x1: 0, y1: 512, x2: SIZE, y2: 512 }),
    svg('line', { class: 'g-sub', x1: 0, y1: 0, x2: SIZE, y2: SIZE }),
    svg('line', { class: 'g-sub', x1: SIZE, y1: 0, x2: 0, y2: SIZE }),
  ];
}

function prefersReducedMotion() {
  try {
    return globalThis.matchMedia('(prefers-reduced-motion: reduce)').matches;
  } catch (_) {
    return false;
  }
}

export class Board {
  /**
   * @param {object} o
   * @param {SVGSVGElement} o.svgEl  @param {HTMLCanvasElement} o.canvas
   * @param {(msg:string, cls?:string)=>void} o.onFeedback
   * @param {(rec:object)=>void} o.onComplete
   * @param {(stroke:number, total:number)=>void} o.onStrokeChange
   * @param {(running:boolean)=>void} o.onAnimState
   */
  constructor(o) {
    this.svgEl = o.svgEl;
    this.canvas = o.canvas;
    this.ctx = this.canvas.getContext('2d');
    this.onFeedback = o.onFeedback || (() => {});
    this.onComplete = o.onComplete || (() => {});
    this.onStrokeChange = o.onStrokeChange || (() => {});
    this.onAnimState = o.onAnimState || (() => {});

    this.rec = null;
    this.current = 0;
    this.showGuide = true;
    this.showHint = false;
    this.spenOnly = false;
    this.paths = [];

    this.animating = false;
    this.animToken = 0;
    this.animSaved = 0;
    this.rafId = 0;

    this.activePointerId = null;
    this.pts = [];
    this.strokeCtx = null;
    this.lastWidth = 34;

    clear(this.svgEl);
    this.gridG = svg('g', { class: 'grid' }, gridNodes());
    this.strokeG = svg('g', { class: 'strokes' });
    this.dot = svg('circle', { class: 'start-dot', r: 22, cx: -100, cy: -100 });
    this.arrowG = svg('g', { class: 'arrow' });
    this.svgEl.append(this.gridG, this.strokeG, this.dot, this.arrowG);

    this._bindPointer();
  }

  get isDrawing() {
    return this.activePointerId !== null;
  }

  get total() {
    return this.rec ? this.rec.geometry.strokes.length : 0;
  }

  setRecord(rec) {
    this.cancelAnimation();
    this.abortPointer();
    this.rec = rec;
    this.current = 0;
    this.showHint = false;
    clear(this.strokeG);
    this.paths = (rec ? rec.geometry.strokes : []).map((d) => {
      const p = svg('path', { class: 'stk' });
      safeAttr(p, 'd', d);
      this.strokeG.appendChild(p);
      return p;
    });
    this.clearCanvas();
    this.render();
  }

  clearCanvas() {
    this.ctx.clearRect(0, 0, SIZE, SIZE);
  }

  render() {
    const n = this.total;
    const cur = this.current;
    const hint = this.showHint;
    for (let i = 0; i < this.paths.length; i++) {
      const cl = this.paths[i].classList;
      const done = i < cur;
      cl.toggle('is-done', done);
      cl.toggle('is-hint', !done && i === cur && hint);
      cl.toggle('is-off', !done && !this.showGuide && !(i === cur && hint));
    }
    clear(this.arrowG);
    const med = this.rec && cur < n ? this.rec.geometry.medians[cur] : null;
    if (med && hint) {
      this.arrowG.append(...arrowNodes(med));
      this._dot(null);
    } else if (med && this.showGuide) {
      this._dot(med[0]);
    } else {
      this._dot(null);
    }
    this.onStrokeChange(cur, n);
  }

  _dot(p) {
    this.dot.setAttribute('cx', p ? p[0] : -100);
    this.dot.setAttribute('cy', p ? p[1] : -100);
  }

  setStroke(i, { hint = false } = {}) {
    this.cancelAnimation();
    this.abortPointer();
    this.current = Math.max(0, Math.min(i, this.total));
    this.showHint = hint;
    this.clearCanvas();
    this.render();
  }

  reset() {
    this.setStroke(0);
  }

  hint() {
    this.cancelAnimation();
    this.showHint = true;
    this.render();
  }

  setGuide(on) {
    this.showGuide = !!on;
    if (!this.animating) this.render();
  }

  setSpenOnly(on) {
    this.spenOnly = !!on;
  }

  // ---------------------------------------------------------------- pointer (B6)
  _coords(e) {
    const rect = this.canvas.getBoundingClientRect();
    return [((e.clientX - rect.left) / rect.width) * SIZE, ((e.clientY - rect.top) / rect.height) * SIZE];
  }

  abortPointer() {
    if (this.activePointerId !== null) {
      const id = this.activePointerId;
      this.activePointerId = null;
      try {
        if (this.canvas.hasPointerCapture(id)) this.canvas.releasePointerCapture(id);
      } catch (_) { /* ignore */ }
    }
    this.pts = [];
    this.strokeCtx = null;
    if (!this.animating) this.clearCanvas();
  }

  _width(e) {
    if (e.pointerType === 'pen') return Math.max(24, (e.pressure || 0.5) * 44);
    return 34;
  }

  _bindPointer() {
    const c = this.canvas;
    c.addEventListener('pointerdown', (e) => {
      if (this.animating || !this.rec) return;
      if (this.activePointerId !== null) return; // another pointer is already drawing
      if (e.pointerType === 'touch' && !e.isPrimary) return;
      if (this.spenOnly && e.pointerType !== 'pen') return;
      if (e.button !== undefined && e.button > 0) return;
      if (this.current >= this.total) return;
      e.preventDefault();
      try { c.setPointerCapture(e.pointerId); } catch (_) { /* ignore */ }
      this.activePointerId = e.pointerId;
      this.strokeCtx = { rec: this.rec, strokeIdx: this.current };
      this.pts = [this._coords(e)];
      this.lastWidth = this._width(e);
      const ctx = this.ctx;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      ctx.strokeStyle = '#0284C7';
      ctx.fillStyle = '#0284C7';
      ctx.beginPath();
      ctx.arc(this.pts[0][0], this.pts[0][1], this.lastWidth / 2, 0, Math.PI * 2);
      ctx.fill();
    });

    c.addEventListener('pointermove', (e) => {
      if (e.pointerId !== this.activePointerId) return;
      e.preventDefault();
      const events = typeof e.getCoalescedEvents === 'function' ? e.getCoalescedEvents() : null;
      for (const ev of events && events.length ? events : [e]) this._addPoint(ev);
    });

    c.addEventListener('pointerup', (e) => {
      if (e.pointerId !== this.activePointerId) return;
      const pts = this.pts;
      const sctx = this.strokeCtx;
      this.activePointerId = null;
      this.pts = [];
      this.strokeCtx = null;
      try { if (c.hasPointerCapture(e.pointerId)) c.releasePointerCapture(e.pointerId); } catch (_) { /* ignore */ }
      this.clearCanvas();
      if (!sctx || sctx.rec !== this.rec || sctx.strokeIdx !== this.current || this.animating) return; // stale stroke
      this._grade(pts);
    });

    const cancel = (e) => {
      if (e.pointerId !== this.activePointerId) return;
      this.abortPointer();
    };
    c.addEventListener('pointercancel', cancel);
    c.addEventListener('lostpointercapture', cancel);
  }

  _addPoint(e) {
    const pt = this._coords(e);
    const last = this.pts[this.pts.length - 1];
    if (Math.hypot(pt[0] - last[0], pt[1] - last[1]) < 6) return;
    const w = this._width(e);
    const width = this.lastWidth * 0.6 + w * 0.4; // smooth pressure changes
    this.lastWidth = width;
    this.pts.push(pt);
    const ctx = this.ctx;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(last[0], last[1]);
    ctx.lineTo(pt[0], pt[1]);
    ctx.stroke();
  }

  _grade(pts) {
    const rec = this.rec;
    const med = rec.geometry.medians[this.current];
    const { result } = evaluateStroke(pts, med);
    const n = this.current + 1;
    if (result === 'short') {
      this.onFeedback('획이 너무 짧습니다. 끝까지 이어서 써 주세요.', 'err');
    } else if (result === 'reverse') {
      this.showHint = true;
      this.render();
      this.onFeedback(`${n}획 방향이 반대입니다! 화살표 방향을 확인하세요.`, 'err');
    } else if (result === 'pass') {
      this.current += 1;
      this.showHint = false;
      this.render();
      if (this.current >= this.total) {
        this.onFeedback(`완성! '${rec.char}' (${this.total}획) 학습 완료 기록됨.`, 'ok');
        this.onComplete(rec);
      } else {
        this.onFeedback(`${this.current}획 정확합니다! 다음 ${this.current + 1}획을 써 보세요.`, 'ok');
      }
    } else {
      this.showHint = true;
      this.render();
      this.onFeedback(`${n}획 위치 또는 순서가 어긋났습니다. 빨간 화살표를 따라 써 보세요.`, 'err');
    }
  }

  // ---------------------------------------------------------------- animation (B5)
  cancelAnimation() {
    if (!this.animating) return false;
    this.animToken += 1;
    this.animating = false;
    if (this.rafId) cancelAnimationFrame(this.rafId);
    this.rafId = 0;
    this.clearCanvas();
    this.onAnimState(false);
    return true;
  }

  /** User-initiated stop: cancel and restore the stroke the learner was on. */
  stopAnimation() {
    if (this.cancelAnimation()) {
      this.current = this.animSaved;
      this.showHint = false;
      this.render();
    }
  }

  toggleAnimation() {
    if (this.animating) this.stopAnimation();
    else this.animate();
  }

  animate() {
    const rec = this.rec;
    if (!rec || !this.total || this.animating) return;
    this.abortPointer();
    const token = ++this.animToken;
    const medians = rec.geometry.medians;
    const reduce = prefersReducedMotion();
    const SPEED = 1.1; // px per ms in board space
    const PAUSE = reduce ? 450 : 140;
    this.animating = true;
    this.animSaved = this.current;
    this.onAnimState(true);

    let i = 0;
    let t0 = -1;
    let seg = null;
    const startStroke = () => {
      this.current = i;
      this.showHint = true;
      this.render();
      const med = medians[i];
      const lens = [];
      let total = 0;
      for (let k = 1; k < med.length; k++) {
        const l = Math.hypot(med[k][0] - med[k - 1][0], med[k][1] - med[k - 1][1]);
        lens.push(l);
        total += l;
      }
      seg = { med, lens, total, dur: reduce ? 0 : Math.max(250, total / SPEED) };
    };

    const drawPrefix = (frac) => {
      const ctx = this.ctx;
      this.clearCanvas();
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      ctx.strokeStyle = 'rgba(220, 38, 38, 0.82)';
      ctx.lineWidth = 34;
      ctx.beginPath();
      ctx.moveTo(seg.med[0][0], seg.med[0][1]);
      let left = seg.total * frac;
      for (let k = 1; k < seg.med.length && left > 0; k++) {
        const l = seg.lens[k - 1];
        const a = seg.med[k - 1];
        const b = seg.med[k];
        const f = l > 0 ? Math.min(1, left / l) : 1;
        ctx.lineTo(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f);
        left -= l;
      }
      ctx.stroke();
    };

    const frame = (ts) => {
      if (token !== this.animToken || this.rec !== rec) return; // stale loop: never touch state
      if (t0 < 0) {
        t0 = ts;
        startStroke();
      }
      const el = ts - t0;
      if (el < seg.dur) {
        drawPrefix(el / seg.dur);
      } else if (el < seg.dur + PAUSE) {
        drawPrefix(1);
      } else {
        this.clearCanvas();
        i += 1;
        t0 = -1;
        if (i >= this.total) {
          // finished while still current: restore learner state
          this.animating = false;
          this.rafId = 0;
          this.current = this.animSaved;
          this.showHint = false;
          this.render();
          this.onAnimState(false);
          return;
        }
      }
      this.rafId = requestAnimationFrame(frame);
    };
    this.rafId = requestAnimationFrame(frame);
  }
}
