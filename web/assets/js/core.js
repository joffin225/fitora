// Fitora core: safe templating, API client (with read-only demo mode), icons, formatting, toasts, dialogs.

// ---------------------------------------------------------------- safe HTML
class Safe { constructor(s) { this.s = s; } toString() { return this.s; } }
export const raw = (s) => new Safe(String(s ?? ''));
export const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const part = (v) => (v instanceof Safe ? v.s : Array.isArray(v) ? v.map(part).join('') : (v == null || v === false) ? '' : esc(v));
/** Tagged template: every interpolation is escaped unless it is itself html`` or raw(). */
export function html(strings, ...values) {
  let out = strings[0];
  values.forEach((v, i) => { out += part(v) + strings[i + 1]; });
  return new Safe(out);
}
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
/** Delegated events: on(root, 'click', '[data-act=wear]', (e, el) => …) */
export function on(root, type, selector, fn) {
  root.addEventListener(type, (e) => {
    const el = e.target.closest(selector);
    if (el && root.contains(el)) fn(e, el);
  });
}

// ---------------------------------------------------------------- API
export class ApiError extends Error {
  constructor(status, code, message, details) { super(message); Object.assign(this, { status, code, details }); }
}
const DEMO = window.FITORA_DEMO || null;
export const isDemo = !!DEMO;
export const DEMO_MESSAGE = 'This is a read-only demo with an illustrated sample wardrobe. Install Fitora to style your own clothes.';
let unauthorized = null;
export const onUnauthorized = (fn) => { unauthorized = fn; };

export function urlFor(path, params) {
  const q = Object.entries(params || {}).filter(([, v]) => v !== undefined && v !== null && v !== '')
    .sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`).join('&');
  return q ? `${path}?${q}` : path;
}

function demoAnswer(method, url, body) {
  if (method === 'GET') {
    if (url in DEMO.get) return structuredClone(DEMO.get[url]);
    throw new ApiError(404, 'not_found', 'Not available in the demo');
  }
  const posts = DEMO.post?.[url];
  if (posts) {
    const keys = [`${body?.occasion}|${body?.algorithm}`, body?.occasion, 'default'];
    const hit = keys.map((k) => posts[k]).find(Boolean) || Object.values(posts)[0];
    if (hit) return structuredClone(hit);
  }
  throw new ApiError(0, 'demo', DEMO_MESSAGE);
}

async function request(method, path, { params, body, form } = {}) {
  const url = urlFor(path, params);
  if (DEMO) return demoAnswer(method, url, body);
  let res;
  try {
    res = await fetch(url, {
      method, credentials: 'same-origin',
      headers: body !== undefined ? { 'Content-Type': 'application/json' } : {},
      body: body !== undefined ? JSON.stringify(body) : form,
    });
  } catch {
    throw new ApiError(0, 'backend_unreachable', 'Cannot reach Fitora. Is it still running? Start it with scripts/run_local.sh');
  }
  if (res.status === 401 && !path.startsWith('/auth/') && unauthorized) unauthorized();
  if (!res.ok) {
    let err = {};
    try { err = (await res.json()).error || {}; } catch { /* not JSON */ }
    throw new ApiError(res.status, err.code || 'error', err.message || `${res.status} ${res.statusText}`, err.details);
  }
  if (res.status === 204) return null;
  return (res.headers.get('content-type') || '').includes('json') ? res.json() : res.text();
}

export const api = {
  get: (path, params) => request('GET', path, { params }),
  post: (path, body) => request('POST', path, { body: body ?? {} }),
  put: (path, body) => request('PUT', path, { body }),
  patch: (path, body) => request('PATCH', path, { body }),
  del: (path) => request('DELETE', path),
  async maybe(path, params) {
    try { return await request('GET', path, { params }); } catch (e) { if (e.status === 404) return null; throw e; }
  },
  /** Multipart upload of several files with a progress callback (0..1). */
  upload(path, files, onProgress) {
    if (DEMO) return Promise.reject(new ApiError(0, 'demo', DEMO_MESSAGE));
    return new Promise((resolve, reject) => {
      const fd = new FormData();
      [...files].forEach((f) => fd.append('file', f, f.name));
      const xhr = new XMLHttpRequest();
      xhr.open('POST', path);
      xhr.withCredentials = true;
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total);
      xhr.onload = () => {
        let data = null;
        try { data = JSON.parse(xhr.responseText); } catch { /* ignore */ }
        if (xhr.status >= 200 && xhr.status < 300) resolve(data);
        else reject(new ApiError(xhr.status, data?.error?.code || 'error', data?.error?.message || `Upload failed (${xhr.status})`));
      };
      xhr.onerror = () => reject(new ApiError(0, 'backend_unreachable', 'Upload failed: lost connection to Fitora'));
      xhr.send(fd);
    });
  },
};
/** Relative URLs so the same files work at "/" and inside the static demo at "/demo/". */
export const thumb = (name) => (name ? `media/thumb/${encodeURIComponent(name)}` : '');
export const photo = (name) => (name ? `media/img/${encodeURIComponent(name)}` : '');

// ---------------------------------------------------------------- icons (24px, 2px stroke, round)
const ICONS = {
  home: 'M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z',
  hanger: 'M10 5a2 2 0 1 1 2 2v2 M12 9 2.8 16.2A1.6 1.6 0 0 0 3.8 19h16.4a1.6 1.6 0 0 0 1-2.8z',
  shirt: 'M8 3 3 6l2 4 3-1v12h8V9l3 1 2-4-5-3a4 4 0 0 1-8 0z',
  review: 'M9 11l3 3 8-8 M20 12v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9',
  lab: 'M9 3h6 M10 3v6L4.5 18.5A1.7 1.7 0 0 0 6 21h12a1.7 1.7 0 0 0 1.5-2.5L14 9V3 M7 15h10',
  looks: 'M12 2 2 7l10 5 10-5-10-5z M2 17l10 5 10-5 M2 12l10 5 10-5',
  user: 'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2 M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
  settings: 'M4 21v-7 M4 10V3 M12 21v-9 M12 8V3 M20 21v-5 M20 12V3 M1 14h6 M9 8h6 M17 16h6',
  heart: 'M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1.1L12 21l7.8-7.6 1-1a5.5 5.5 0 0 0 0-7.8z',
  up: 'M14 9V5a3 3 0 0 0-3-3l-4 9v11h11.3a2 2 0 0 0 2-1.7l1.4-9a2 2 0 0 0-2-2.3z M7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3',
  down: 'M10 15v4a3 3 0 0 0 3 3l4-9V2H5.7a2 2 0 0 0-2 1.7l-1.4 9a2 2 0 0 0 2 2.3z M17 2h2.7A2.3 2.3 0 0 1 22 4v7a2.3 2.3 0 0 1-2.3 2H17',
  bookmark: 'M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z',
  swap: 'M17 1l4 4-4 4 M3 11V9a4 4 0 0 1 4-4h14 M7 23l-4-4 4-4 M21 13v2a4 4 0 0 1-4 4H3',
  sparkles: 'M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9z',
  sun: 'M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10z M12 1v2 M12 21v2 M4.2 4.2l1.4 1.4 M18.4 18.4l1.4 1.4 M1 12h2 M21 12h2 M4.2 19.8l1.4-1.4 M18.4 5.6l1.4-1.4',
  rain: 'M16 13v8 M8 13v8 M12 15v8 M20 16.6A5 5 0 0 0 18 7h-1.3A8 8 0 1 0 4 15.3',
  upload: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4 M17 8l-5-5-5 5 M12 3v12',
  folder: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  check: 'M20 6 9 17l-5-5', x: 'M18 6 6 18 M6 6l12 12', plus: 'M12 5v14 M5 12h14',
  alert: 'M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z M12 9v4 M12 17h.01',
  info: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z M12 16v-4 M12 8h.01',
  refresh: 'M21 12a9 9 0 1 1-3-6.7L21 8 M21 3v5h-5',
  trash: 'M3 6h18 M8 6V4h8v2 M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6',
  search: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16z M21 21l-4.3-4.3',
  lock: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
  arrow: 'M5 12h14 M12 5l7 7-7 7', back: 'M19 12H5 M12 19l-7-7 7-7', menu: 'M3 6h18 M3 12h18 M3 18h18',
  edit: 'M12 20h9 M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z',
  eye: 'M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',
  logout: 'M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4 M16 17l5-5-5-5 M21 12H9',
  clock: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z M12 6v6l4 2',
  chart: 'M18 20V10 M12 20V4 M6 20v-6', cpu: 'M4 4h16v16H4z M9 9h6v6H9z M9 1v3 M15 1v3 M9 20v3 M15 20v3 M20 9h3 M20 14h3 M1 9h3 M1 14h3',
  play: 'M5 3l14 9-14 9V3z', star: 'M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1z',
  layers: 'M12 2 2 7l10 5 10-5-10-5z M2 17l10 5 10-5 M2 12l10 5 10-5', external: 'M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6 M15 3h6v6 M10 14 21 3',
  bolt: 'M13 2 3 14h9l-1 8 10-12h-9z',
};
export const icon = (name, cls = '') => raw(
  `<svg class="i ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${ICONS[name] || ICONS.info}"/></svg>`);
export const stackMark = () => raw('<span class="ostack" aria-hidden="true"><i></i><i></i><i></i></span>');

// ---------------------------------------------------------------- domain labels
export const OCCASIONS = [['office', 'Office'], ['casual', 'Casual'], ['date', 'Date'], ['party', 'Party'], ['formal', 'Formal'],
  ['travel', 'Travel'], ['sport', 'Sport'], ['lounge', 'Home'], ['ethnic', 'Festive']];
export const CATEGORIES = ['top', 'bottom', 'footwear', 'outerwear', 'accessory', 'other'];
export const CATEGORY_LABEL = { top: 'Tops', bottom: 'Bottoms', footwear: 'Footwear', outerwear: 'Layers', accessory: 'Accessories', other: 'Other' };
export const SEASONS = ['summer', 'monsoon', 'winter', 'all-season'];
export const STYLES = [['formal', 'Formal'], ['smart_casual', 'Smart casual'], ['casual', 'Casual'], ['athleisure', 'Athleisure'],
  ['streetwear', 'Streetwear'], ['ethnic', 'Ethnic'], ['party', 'Party'], ['lounge', 'Lounge']];
export const ALGO_LABEL = { hybrid: 'Hybrid ranker', hybrid_llm: 'Hybrid + AI stylist', llm: 'AI stylist only', rules: 'Rules only', similarity: 'Visual similarity' };
export const SIGNALS = [['compatibility', 'Compatibility', 'var(--sig-compat)'], ['context', 'Occasion & weather', 'var(--sig-context)'],
  ['preference', 'Your taste', 'var(--sig-pref)'], ['availability', 'Freshness', 'var(--sig-avail)']];
export const SIGNAL_COLOR = { compatibility: 'var(--sig-compat)', context: 'var(--sig-context)', preference: 'var(--sig-pref)',
  availability: 'var(--sig-avail)', stylist: 'var(--sig-stylist)' };
const COLOR_HEX = { white: '#f5f5f2', 'off-white': '#efeadf', cream: '#eadfc4', black: '#141414', charcoal: '#36393d', grey: '#8a8d91',
  gray: '#8a8d91', navy: '#1f2a44', blue: '#2f6fbf', 'light blue': '#9cc3e6', denim: '#3c5a80', beige: '#d8c7a6', khaki: '#bfae82',
  tan: '#c19a6b', brown: '#6b4a31', olive: '#6b6b3a', green: '#3c8a4a', maroon: '#6e1f2a', burgundy: '#6a1b2e', red: '#c0392b',
  pink: '#e88fb0', lavender: '#b8a6d9', purple: '#6b3fa0', yellow: '#e8c93a', mustard: '#c9a227', orange: '#e07a2e', teal: '#1f7a7a',
  rust: '#a8482a', camel: '#b98a52', mint: '#a8dcc0', gold: '#c9a640' };
export function swatch(name) {
  const n = String(name || '').toLowerCase();
  const key = Object.keys(COLOR_HEX).sort((a, b) => b.length - a.length).find((k) => n.includes(k));
  return raw(`<span class="swatch" style="background:${key ? COLOR_HEX[key] : '#777'}"></span>`);
}
export const dots = (n) => raw(`<span class="dots" title="Formality ${n}/5">${'●'.repeat(n || 0)}${'○'.repeat(5 - (n || 0))}</span>`);
export function reviewBadge(it) {
  if (it.status === 'queued' || it.status === 'processing') return html`<span class="badge blue">Processing</span>`;
  if (it.status === 'error') return html`<span class="badge red">Failed</span>`;
  if (it.review_state === 'confirmed') return html`<span class="badge green">Confirmed</span>`;
  return (it.flags || []).length ? html`<span class="badge amber">Check tags</span>` : html`<span class="badge violet">AI suggestion</span>`;
}

// ---------------------------------------------------------------- formatting
export function fmtDate(v) {
  if (!v) return '–';
  const d = new Date(String(v).includes('T') ? v : `${String(v).replace(' ', 'T')}Z`);
  return Number.isNaN(+d) ? '–' : d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
}
export const pct = (v) => (v == null ? '–' : `${Math.round(v * 100)}%`);
export const num = (v, d = 2) => (v == null || Number.isNaN(v) ? '–' : Number(v).toFixed(d));

// ---------------------------------------------------------------- toasts, dialogs, small blocks
export function toast(message, kind = 'ok') {
  let box = $('.toasts');
  if (!box) { box = document.createElement('div'); box.className = 'toasts'; box.setAttribute('role', 'status'); document.body.append(box); }
  const el = document.createElement('div');
  el.className = `toast ${kind}`;
  el.innerHTML = html`${icon(kind === 'error' ? 'alert' : kind === 'info' ? 'info' : 'check')}<span>${message}</span>`.toString();
  box.append(el);
  setTimeout(() => el.remove(), kind === 'error' ? 7000 : 3500);
}
export async function act(promise, success) {
  try {
    const res = await promise;
    if (success) toast(success);
    return res ?? true;
  } catch (e) {
    toast(e.message || String(e), e.code === 'demo' ? 'info' : 'error');
    return undefined;
  }
}
export function confirmDialog({ title, body = '', confirm = 'Confirm', danger = false }) {
  return new Promise((resolve) => {
    const d = document.createElement('dialog');
    d.innerHTML = html`<h3>${title}</h3><p class="muted">${body}</p>
      <div class="row"><button class="btn" value="no">Cancel</button><button class="btn ${danger ? 'danger' : 'primary'}" value="yes">${confirm}</button></div>`.toString();
    document.body.append(d);
    let done = false;
    const finish = (v) => { if (!done) { done = true; resolve(v); } };
    d.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { finish(b.value === 'yes'); d.close(); } });
    d.addEventListener('close', () => { d.remove(); finish(false); });
    d.showModal();
  });
}
/** A dialog whose body is rendered by the caller; resolves when closed. */
export function openDialog(content, { wide = false } = {}) {
  const d = document.createElement('dialog');
  if (wide) d.classList.add('wide');
  d.innerHTML = content.toString();
  document.body.append(d);
  d.addEventListener('close', () => d.remove());
  d.addEventListener('click', (e) => { if (e.target === d || e.target.closest('[data-close]')) d.close(); });
  d.showModal();
  return d;
}
export const emptyState = (iconName, title, text, action = '') => html`<div class="empty">${icon(iconName)}<h3>${title}</h3><p>${text}</p>${action}</div>`;
export const callout = (kind, text, iconName) => html`<div class="callout ${kind}">${icon(iconName || { info: 'info', warn: 'alert', error: 'alert', ok: 'check', next: 'arrow' }[kind])}<div class="grow">${text}</div></div>`;
export function storeGet(k) { try { return localStorage.getItem(k); } catch { return null; } }
export function storeSet(k, v) { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch { /* private mode */ } }
