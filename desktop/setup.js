// First-launch assistant. Talks to desktop/main.py through window.pywebview.api.
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const ICON = { done: '✓', running: '…', error: '!', action: '!', skipped: '–', pending: '' };
let api = null;
let autoOpened = false;
let last = '';

function bar(st) {
  if (st.status !== 'running') return '';
  const indet = st.progress == null;
  return `<div class="progress ${indet ? 'indeterminate' : ''}"><i style="width:${indet ? 35 : Math.round(st.progress * 100)}%"></i></div>`;
}

function step(key, n, title, why, st, extra = '') {
  return `<div class="st ${st.status}" data-step="${key}"><div class="ic">${ICON[st.status] || n}</div>
    <div><h3>${title}</h3><div class="why">${why}</div>${st.message ? `<div class="msg">${esc(st.message)}</div>` : ''}${bar(st)}${extra}</div></div>`;
}

function render(s) {
  const { engine: e, ollama: o, embeddings: m } = s.steps;
  const retry = (k) => `<div class="row"><button class="btn sm" data-retry="${k}">Retry</button></div>`;
  const ollamaExtra = o.status === 'action'
    ? `<div class="row"><button class="btn sm primary" data-act="install-ollama">Install Ollama for me</button>
       <button class="btn sm" data-url="https://ollama.com/download">I'll install it myself</button>
       <button class="btn sm ghost" data-skip="ollama">Skip: use quick tags</button></div>
       <div class="why" style="margin-top:6px">Ollama is free software that runs the vision model on your Mac. Without it, Fitora still works: it tags clothes instantly from image embeddings (less detailed).</div>`
    : o.status === 'error' ? `${retry('ollama')}<div class="row"><button class="btn sm ghost" data-skip="ollama">Skip: use quick tags</button></div>` : '';
  document.getElementById('steps').innerHTML = [
    step('engine', 1, 'AI engine', 'The Fitora server, PyTorch and the ranking models (about 1.5 GB).', e, e.status === 'error' ? retry('engine') : ''),
    step('ollama', 2, `Vision model <span class="badge plain">${esc(s.llm_model)}</span>`, 'Describes each garment and reads your photos for colour advice. Runs locally through Ollama (about 6 GB).', o, ollamaExtra),
    step('embeddings', 3, `Fashion model <span class="badge plain">${esc(s.embedder)}</span>`, 'Understands style, finds matches and powers the outfit ranker (about 0.8 GB).', m, m.status === 'error' ? retry('embeddings') : ''),
  ].join('');
  document.getElementById('log').textContent = s.log.join('\n');
  const open = document.getElementById('open');
  open.disabled = !s.ready;
  document.getElementById('hint').textContent = s.ready ? `All set. Your wardrobe stays in ${s.home}` : 'You can keep using your Mac. If you quit, setup continues where it left off.';
  if (s.ready && s.auto_open && !autoOpened) { autoOpened = true; openApp(); }
}

async function openApp() {
  const b = document.getElementById('open');
  b.disabled = true; b.textContent = 'Starting Fitora…';
  const r = await api.open_app();
  if (!r.ok) { b.disabled = false; b.textContent = 'Open Fitora'; }
}

async function tick() {
  try {
    const s = await api.status();
    const sig = JSON.stringify(s);
    if (sig !== last) { last = sig; render(s); }
  } catch (err) { console.error(err); }
}

document.addEventListener('click', async (ev) => {
  const t = ev.target.closest('[data-retry],[data-skip],[data-url],[data-act],#open');
  if (!t || !api) return;
  if (t.id === 'open') { openApp(); return; }
  if (t.dataset.retry) await api.retry(t.dataset.retry);
  if (t.dataset.skip) await api.skip(t.dataset.skip);
  if (t.dataset.url) await api.open_url(t.dataset.url);
  if (t.dataset.act === 'install-ollama') await api.install_ollama();
  tick();
});

window.addEventListener('pywebviewready', () => { api = window.pywebview.api; tick(); setInterval(tick, 1000); });
