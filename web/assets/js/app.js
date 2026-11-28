// Fitora web app: shell, hash router (#/page/id/tab), shared context, sign-in.
import { $, $$, act, api, callout, html, icon, isDemo, on, onUnauthorized, stackMark, toast } from './core.js';
import * as today from './pages/today.js';
import * as wardrobe from './pages/wardrobe.js';
import * as review from './pages/review.js';
import * as looks from './pages/looks.js';
import * as lab from './pages/lab.js';
import * as profile from './pages/profile.js';
import * as settings from './pages/settings.js';

const NAV = [
  ['Style', [['', 'Today', 'home'], ['wardrobe', 'Wardrobe', 'hanger'], ['review', 'Review tags', 'review'], ['looks', 'My looks', 'looks']]],
  ['Intelligence', [['lab', 'Algorithm Lab', 'lab']]],
  ['You', [['profile', 'Style profile', 'user'], ['settings', 'Settings', 'settings']]],
];
const PAGES = { '': today, wardrobe, review, looks, lab, profile, settings };

const app = $('#app');
let timers = [];
let seq = 0;
const ctx = {
  stats: {}, health: null, auth: { auth_required: false },
  go: (hash) => { if (location.hash === `#/${hash}`) render(); else location.hash = `#/${hash}`; },
  refresh: () => render({ keepScroll: true }),
  every(fn, ms) { const id = setInterval(fn, ms); timers.push(id); return id; },
  async loadStats() { ctx.stats = await api.get('/system/stats').catch(() => ({})); paintCounts(); return ctx.stats; },
};

function route() {
  const parts = location.hash.replace(/^#\/?/, '').split('?')[0].split('/').filter(Boolean).map(decodeURIComponent);
  return { page: parts[0] || '', params: parts.slice(1) };
}

function shell() {
  app.innerHTML = html`
    <div class="shell">
      <aside class="sidebar" aria-label="Main navigation">
        <a class="brand" href="#/"><img src="assets/img/logo.svg" alt=""><span><b>Fitora</b><small>Your wardrobe, styled</small></span></a>
        ${NAV.map(([label, items]) => html`<nav class="nav"><div class="nav-label">${label}</div>${items.map(([path, title, ic]) => html`
          <a href="#/${path}" data-nav="${path}">${icon(ic)}<span>${title}</span>${path === 'review' ? html`<span class="count hidden" id="review-count"></span>` : ''}</a>`)}</nav>`)}
        <div class="sidebar-foot">
          <div class="pill-status off" id="status-pill">${stackMark()}<span>Checking…</span></div>
          <button class="btn ghost sm hidden" id="logout">${icon('logout')} Sign out</button>
        </div>
      </aside>
      <div class="main">
        ${isDemo ? html`<div class="demo-banner">${icon('sparkles')}<span>You're exploring a <b>read-only demo</b> with an illustrated sample wardrobe and real Fitora results.</span>
          <a class="btn sm primary" href="../#download">Get Fitora</a></div>` : ''}
        <header class="topbar">
          <button class="btn icon ghost menu-btn" id="menu" aria-label="Open menu">${icon('menu')}</button>
          <div class="row" id="crumbs"></div>
          <div class="spacer"></div>
          <a class="btn sm ghost" href="#/wardrobe/add">${icon('upload')}<span>Add clothes</span></a>
          <a class="btn sm primary" href="#/">${icon('sparkles')}<span>Style me</span></a>
        </header>
        <main class="content" id="content" tabindex="-1"></main>
      </div>
    </div>`.toString();
  on(app, 'click', '#menu', () => $('.shell').classList.toggle('nav-open'));
  on(app, 'click', '.nav a', () => $('.shell').classList.remove('nav-open'));
  on(app, 'click', '#logout', async () => { await act(api.post('/auth/logout')); location.reload(); });
}

function paintCounts() {
  const c = $('#review-count');
  if (!c) return;
  const n = ctx.stats.flagged || 0;
  c.textContent = n; c.classList.toggle('hidden', !n);
  c.title = `${n} item(s) with tags to check`;
}

function paintStatus() {
  const pill = $('#status-pill');
  if (!pill) return;
  const h = ctx.health;
  if (isDemo) { pill.className = 'pill-status'; pill.lastElementChild.textContent = 'Demo · sample wardrobe'; return; }
  if (!h?.checks) { pill.className = 'pill-status off'; pill.lastElementChild.textContent = 'Offline'; return; }
  const llm = h.checks.llm || {};
  pill.className = `pill-status ${h.ok ? '' : 'off'}`;
  pill.lastElementChild.innerHTML = h.ok
    ? html`${llm.local === false ? 'Cloud AI' : 'Local AI'} · <span class="mono">${llm.model}</span>`.toString()
    : html`<a href="#/settings">Setup needs attention</a>`.toString();
  pill.title = h.ok ? `Embeddings: ${h.checks.embedder?.label}` : (llm.message || '');
  $('#logout').classList.toggle('hidden', !ctx.auth.auth_required);
}

async function render({ keepScroll = false } = {}) {
  const my = ++seq;
  timers.forEach(clearInterval); timers = [];
  const { page, params } = route();
  const mod = PAGES[page] || today;
  const content = $('#content');
  const y = window.scrollY;
  $$('[data-nav]').forEach((a) => a.classList.toggle('active', a.dataset.nav === page));
  if (!keepScroll) content.innerHTML = '<div class="skeleton"></div>';
  await ctx.loadStats();
  if (my !== seq) return;
  const view = document.createElement('div');
  try {
    await mod.render(view, params, ctx);
    if (my !== seq) return;
    content.replaceChildren(view);
    document.title = `${view.dataset.title || 'Today'} · Fitora`;
    if (keepScroll) window.scrollTo(0, y); else { window.scrollTo(0, 0); content.focus({ preventScroll: true }); }
  } catch (e) {
    if (my === seq) content.replaceChildren(errorView(e));
    console.error(e);
  }
}

function errorView(e) {
  const d = document.createElement('div');
  d.innerHTML = callout('error', html`<b>Something went wrong.</b> ${e.message || e}`).toString();
  return d;
}

function loginView() {
  app.innerHTML = html`<div class="login"><div class="card">
    <img src="assets/img/logo.svg" alt=""><h1>Fitora</h1><p class="muted">Sign in to see your wardrobe</p>
    <form id="login-form"><label class="field">Password<input type="password" name="password" autocomplete="current-password" required autofocus></label>
    <div id="login-error"></div><button class="btn primary" type="submit">Sign in</button></form></div></div>`.toString();
  $('#login-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = $('button', e.target); btn.disabled = true;
    try { await api.post('/auth/login', { password: e.target.password.value }); start(); } catch (err) {
      $('#login-error').innerHTML = callout('error', err.message).toString(); btn.disabled = false;
    }
  });
}

async function start() {
  if (!isDemo) {
    try { ctx.auth = await api.get('/auth/status'); } catch (e) { app.replaceChildren(errorView(e)); return; }
    if (ctx.auth.auth_required && !ctx.auth.authenticated) { loginView(); return; }
  }
  shell();
  const health = () => api.get('/system/health').then((h) => { ctx.health = h; paintStatus(); }).catch(() => paintStatus());
  health();
  setInterval(health, 30000);
  window.onhashchange = () => render();
  render();
}

onUnauthorized(() => { timers.forEach(clearInterval); loginView(); });
window.addEventListener('unhandledrejection', (e) => { if (e.reason?.message) toast(e.reason.message, 'error'); });
start();
