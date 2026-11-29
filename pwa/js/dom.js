// The only place DOM nodes are built. No HTML-string sinks: text goes through textContent,
// attributes through an allowlist (no on*, no style, no javascript: URLs, validated path d).
import { isSafeAttrName, isSafeUrl, isSafePathData } from './sanitize.js';

const SVG_NS = 'http://www.w3.org/2000/svg';
const URL_ATTRS = new Set(['href', 'src', 'xlink:href', 'poster', 'cite']);

function setAttr(el, name, value) {
  if (value === null || value === undefined || value === false) return;
  if (!isSafeAttrName(name)) {
    console.warn('dom: blocked attribute', name);
    return;
  }
  const v = value === true ? '' : String(value);
  if (URL_ATTRS.has(name.toLowerCase()) && !isSafeUrl(v)) {
    console.warn('dom: blocked URL', name);
    return;
  }
  if (name === 'd' && el.namespaceURI === SVG_NS && !isSafePathData(v)) {
    console.warn('dom: blocked path data');
    return;
  }
  el.setAttribute(name, v);
}

function append(el, child) {
  if (child === null || child === undefined || child === false || child === true) return;
  if (Array.isArray(child)) {
    for (const c of child) append(el, c);
    return;
  }
  if (typeof child === 'object' && typeof child.nodeType === 'number') {
    el.appendChild(child);
    return;
  }
  el.appendChild(document.createTextNode(String(child)));
}

function build(el, attrs, children) {
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (k === 'class') {
        const cls = Array.isArray(v) ? v.filter(Boolean).join(' ') : v;
        if (cls) el.setAttribute('class', cls);
      } else if (k === 'text') {
        el.textContent = v == null ? '' : String(v);
      } else if (k === 'dataset') {
        for (const [dk, dv] of Object.entries(v || {})) {
          if (/^[a-zA-Z][a-zA-Z0-9]*$/.test(dk) && dv !== null && dv !== undefined) el.dataset[dk] = String(dv);
        }
      } else if (k === 'on') {
        for (const [ev, fn] of Object.entries(v || {})) {
          if (typeof fn === 'function') el.addEventListener(ev, fn);
        }
      } else {
        setAttr(el, k, v);
      }
    }
  }
  append(el, children);
  return el;
}

/** HTML element factory: h('button', {class:'x', type:'button', on:{click}}, 'text', child) */
export function h(tag, attrs, ...children) {
  return build(document.createElement(tag), attrs, children);
}

/** SVG element factory. */
export function svg(tag, attrs, ...children) {
  return build(document.createElementNS(SVG_NS, tag), attrs, children);
}

export function clear(el) {
  if (!el) return el;
  while (el.firstChild) el.removeChild(el.firstChild);
  return el;
}

/** Replace all children of el with the given nodes. */
export function mount(el, ...children) {
  clear(el);
  append(el, children);
  return el;
}

export function frag(...children) {
  const f = document.createDocumentFragment();
  append(f, children);
  return f;
}

export function $(id) {
  return document.getElementById(id);
}

export function setText(el, text) {
  if (el) el.textContent = text == null ? '' : String(text);
}

export function safeAttr(el, name, value) {
  setAttr(el, name, value);
}
