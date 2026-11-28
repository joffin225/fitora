// Wardrobe: add clothes (dropzone / folder import), browse & filter, item detail with edit, complete-the-look, similar.
import {
  CATEGORIES, CATEGORY_LABEL, OCCASIONS, SEASONS, act, api, callout, confirmDialog, dots, emptyState, html, icon, isDemo, on,
  photo, reviewBadge, swatch, thumb, toast,
} from '../core.js';
import { jobCard, retry, watchJob } from '../jobs.js';
import { outfitCard, wireOutfits } from '../outfit.js';

const ui = { filter: 'all', q: '' };

function tile(it) {
  return html`<a class="tile ${it.active ? '' : 'inactive'}" href="#/wardrobe/${it.id}">
    <div class="ph"><img src="${thumb(it.image)}" alt="" loading="lazy">${reviewBadge(it)}
      ${(it.flags || []).length ? html`<span class="flag" title="Tags worth checking">${icon('alert')}</span>` : ''}</div>
    <div class="meta"><div class="nm">${it.name || it.source || 'New item'}</div>
      <div class="sub"><span>${swatch(it.primary_color)}${it.primary_color || '…'}</span>${it.formality ? dots(it.formality) : ''}</div></div></a>`;
}

function addPanel(open, stats) {
  return html`<details class="card" id="add" ${open ? 'open' : ''}><summary class="row" style="cursor:pointer;list-style:none">
      ${icon('upload')}<b>Add clothes</b><span class="muted small">One item per photo works best. JPG, PNG or iPhone HEIC.</span></summary>
    <div class="stack" style="margin-top:14px">
      <label class="dropzone" id="drop">${icon('upload')}<b>Drop photos here or click to choose</b>
        <span class="small">Photos are resized and their location data removed before anything else happens.</span>
        <input type="file" id="files" accept="image/*,.heic,.heif" multiple hidden></label>
      <div id="upload-progress"></div>
      ${stats.seed_dir_exists ? html`<div class="row"><button class="btn" data-act="import">${icon('folder')} Import photo folder${stats.seed_dir_name ? ` “${stats.seed_dir_name}”` : ''}</button>
        <span class="muted small">Duplicates are skipped, so you can import again after adding photos.</span></div>` : ''}
    </div></details>`;
}

async function renderList(view, ctx, openAdd) {
  view.dataset.title = 'Wardrobe';
  const items = await api.get('/items');
  const s = ctx.stats;
  const counts = items.reduce((m, i) => ((m[i.category || 'new'] = (m[i.category || 'new'] || 0) + 1), m), {});
  const paint = () => {
    const q = ui.q.toLowerCase();
    const list = items.filter((i) => (ui.filter === 'all' || (i.category || 'new') === ui.filter)
      && (!q || `${i.name} ${i.subtype} ${i.primary_color}`.toLowerCase().includes(q)));
    view.querySelector('#grid').innerHTML = (list.length ? html`${list.map(tile)}` : emptyState('hanger', 'Nothing here yet', 'Add photos of your clothes to get started.')).toString();
  };
  view.innerHTML = html`
    <div class="page-head"><div><h1>Wardrobe</h1><p>${items.length} items · AI tags stay suggestions until you confirm them.</p></div>
      <div class="row">${s.items?.error ? html`<button class="btn sm" data-act="retry-errors">${icon('refresh')} Retry failed</button>` : ''}</div></div>
    ${addPanel(openAdd || !items.length, s)}
    ${s.processing ? html`<div style="margin-top:14px">${callout('info', html`Understanding ${s.processing} item(s): embedding, tagging and checking. About 15–20 s each with the local AI.`)}</div>` : ''}
    <div class="row" style="margin:18px 0 14px">
      <div class="segment">${['all', ...CATEGORIES.filter((c) => counts[c]), ...(counts.new ? ['new'] : [])].map((c) => html`
        <button class="${c === ui.filter ? 'on' : ''}" data-filter="${c}">${c === 'all' ? `All ${items.length}` : `${CATEGORY_LABEL[c] || 'New'} ${counts[c]}`}</button>`)}</div>
      <span class="spacer"></span>
      <input id="q" type="search" placeholder="Search colour, type…" value="${ui.q}" style="max-width:240px" aria-label="Search wardrobe">
    </div>
    <div class="grid" id="grid"></div>`.toString();
  paint();
  on(view, 'click', '[data-filter]', (e, b) => { ui.filter = b.dataset.filter; view.querySelectorAll('[data-filter]').forEach((x) => x.classList.toggle('on', x === b)); paint(); });
  view.querySelector('#q').addEventListener('input', (e) => { ui.q = e.target.value; paint(); });
  on(view, 'click', '[data-act=import]', async (e, b) => {
    b.disabled = true; b.textContent = 'Importing…';
    const r = await act(api.post('/items/import-folder'));
    if (r) toast(`Imported ${r.added} new photo(s)${r.skipped ? `, skipped ${r.skipped} already in your wardrobe` : ''}.`);
    ctx.refresh();
  });
  on(view, 'click', '[data-act=retry-errors]', async () => { await act(api.post('/items/retry-errors'), 'Retrying'); ctx.refresh(); });
  const drop = view.querySelector('#drop');
  const send = async (files) => {
    if (!files.length) return;
    const box = view.querySelector('#upload-progress');
    box.innerHTML = '<div class="progress"><i style="width:0%"></i></div>';
    try {
      const r = await api.upload('/items/upload', files, (f) => { box.querySelector('i').style.width = `${Math.round(f * 100)}%`; });
      toast(`Added ${r.added} item(s)${r.skipped ? ` (${r.skipped} duplicates skipped)` : ''}. Fitora is tagging them now.`);
      ctx.refresh();
    } catch (err) { box.innerHTML = callout('error', err.message).toString(); }
  };
  view.querySelector('#files').addEventListener('change', (e) => send(e.target.files));
  ['dragenter', 'dragover'].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add('drag'); }));
  ['dragleave', 'drop'].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove('drag'); }));
  drop.addEventListener('drop', (e) => send(e.dataTransfer.files));
  if (s.processing) ctx.every(async () => { const st = await ctx.loadStats(); if (!st.processing) ctx.refresh(); }, 5000);
}

function editForm(it) {
  const check = (name, opts, sel) => html`<div class="checks">${opts.map((o) => html`<label><input type="checkbox" name="${name}" value="${o}" ${(sel || []).includes(o) ? 'checked' : ''}>${o}</label>`)}</div>`;
  return html`<form id="edit" class="stack">
    <div class="form-grid">
      <label class="field">Name<input name="name" value="${it.name || ''}"></label>
      <label class="field">Category<select name="category">${CATEGORIES.map((c) => html`<option ${c === it.category ? 'selected' : ''}>${c}</option>`)}</select></label>
      <label class="field">Type<input name="subtype" value="${it.subtype || ''}"></label>
      <label class="field">Main colour<input name="primary_color" value="${it.primary_color || ''}"></label>
      <label class="field">Pattern<input name="pattern" value="${it.pattern || ''}"></label>
      <label class="field">Material<input name="material" value="${it.material || ''}"></label>
      <label class="field">Formality <em id="fv">${it.formality || 3}/5</em><input type="range" min="1" max="5" name="formality" value="${it.formality || 3}"></label>
      <label class="field">Fit<input name="fit" value="${it.fit || ''}"></label>
    </div>
    <div class="field">Good for${check('occasions', OCCASIONS.map(([k]) => k), it.occasions)}</div>
    <div class="field">Seasons${check('seasons', SEASONS, it.seasons)}</div>
    <div class="row"><button class="btn primary" type="submit">${icon('check')} Save and confirm</button>
      <label class="row small"><input type="checkbox" name="active" ${it.active ? 'checked' : ''}> Include in recommendations</label></div>
  </form>`;
}

async function renderItem(view, id, ctx) {
  const it = await api.get(`/items/${id}`);
  view.dataset.title = it.name || 'Item';
  const job = it.status === 'queued' || it.status === 'processing' || it.status === 'error'
    ? (await api.get('/jobs', { kind: 'process_item', limit: 50 })).find((j) => j.target_id === it.id) : null;
  view.innerHTML = html`
    <a href="#/wardrobe" class="small">${icon('back')} Wardrobe</a>
    <div class="page-head" style="margin-top:8px"><div><h1>${it.name || 'New item'}</h1>
      <div class="row" style="margin-top:6px">${reviewBadge(it)}<span class="badge plain">${CATEGORY_LABEL[it.category] || 'Untagged'}</span>
        ${it.tag_source ? html`<span class="badge plain">${it.tag_source === 'vlm' ? 'Tagged by vision AI' : it.tag_source === 'zero-shot' ? 'Quick tags (embeddings)' : it.tag_source}</span>` : ''}
        <span class="muted small">Worn ${it.wear_count || 0}×</span></div></div>
      <div class="row">
        ${it.review_state !== 'confirmed' && it.status === 'ready' ? html`<button class="btn success sm" data-act="confirm">${icon('check')} Tags look right</button>` : ''}
        <button class="btn sm" data-act="complete">${icon('sparkles')} Complete the look</button>
        <button class="btn sm ghost" data-act="retag">${icon('refresh')} Re-tag</button>
        <button class="btn sm danger" data-act="delete">${icon('trash')} Delete</button></div></div>
    ${job ? html`<div id="job">${jobCard(job, 'Understanding this item')}</div>` : ''}
    ${(it.flag_text || []).map((f) => html`<div class="callout warn" style="margin-bottom:8px">${icon('alert')}<div class="grow">${f}</div></div>`)}
    <div class="detail">
      <div class="photo"><img src="${photo(it.image)}" alt="${it.name || ''}"></div>
      <div class="card">${it.status === 'ready' ? editForm(it) : html`<p class="muted">Tags appear here once the item is processed.</p>`}
        ${it.description ? html`<p class="muted small" style="margin-top:12px">${it.description}</p>` : ''}</div>
    </div>
    <div class="section-title"><h2>Complete the look</h2><span class="muted small">Best outfits built around this piece</span></div>
    <div id="complete">${callout('info', html`Click <b>Complete the look</b> to see the best outfits that include this item.`)}</div>
    <div class="section-title"><h2>Visually similar</h2><span class="muted small">Looks alike (useful for duplicates). Similar is not the same as compatible.</span></div>
    <div class="grid" id="similar"><div class="skeleton" style="height:120px"></div></div>`.toString();

  api.get(`/items/${id}/similar`).then((sim) => {
    view.querySelector('#similar').innerHTML = (sim.length ? html`${sim.map((x) => html`<a class="tile" href="#/wardrobe/${x.id}">
      <div class="ph"><img src="${thumb(x.image)}" alt="" loading="lazy"><span class="badge plain">${Math.round(x.similarity * 100)}% alike</span></div>
      <div class="meta"><div class="nm">${x.name}</div></div></a>`)}` : html`<p class="muted">Nothing similar yet.</p>`).toString();
  }).catch(() => { view.querySelector('#similar').innerHTML = ''; });

  const form = view.querySelector('#edit');
  form?.formality?.addEventListener('input', (e) => { view.querySelector('#fv').textContent = `${e.target.value}/5`; });
  form?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const f = e.target;
    const fields = Object.fromEntries(['name', 'category', 'subtype', 'primary_color', 'pattern', 'material', 'fit'].map((k) => [k, f[k].value]));
    fields.formality = +f.formality.value;
    fields.occasions = [...f.querySelectorAll('[name=occasions]:checked')].map((x) => x.value);
    fields.seasons = [...f.querySelectorAll('[name=seasons]:checked')].map((x) => x.value);
    fields.active = f.active.checked ? 1 : 0;
    if (await act(api.patch(`/items/${id}`, { fields }), 'Saved. Your edits are never overwritten by the AI.')) ctx.refresh();
  });
  on(view, 'click', '[data-act=confirm]', async () => { if (await act(api.post(`/items/${id}/confirm`), 'Confirmed')) ctx.refresh(); });
  on(view, 'click', '[data-act=retag]', async () => { if (await act(api.post(`/items/${id}/retag`), 'Re-tagging in the background')) ctx.refresh(); });
  on(view, 'click', '[data-act=delete]', async () => {
    if (await confirmDialog({ title: 'Delete this item?', body: 'Its photo, tags and embedding are removed from Fitora. Your original photo file is not touched.', confirm: 'Delete', danger: true })
      && await act(api.del(`/items/${id}`), 'Deleted')) ctx.go('wardrobe');
  });
  on(view, 'click', '[data-act=complete]', async (e, b) => {
    const box = view.querySelector('#complete');
    b.disabled = true;
    box.innerHTML = '<div class="skeleton"></div>';
    try {
      const r = await api.post(`/items/${id}/complete`, { item_id: +id });
      box.innerHTML = (r.outfits?.length ? html`<div class="results">${r.outfits.map((o, i) => outfitCard(o, i, { showAlgo: false }))}</div>`
        : callout('warn', r.error || 'No complete outfits found with this item yet.')).toString();
      box.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) { box.innerHTML = callout(err.code === 'demo' ? 'info' : 'error', err.message).toString(); }
    b.disabled = false;
  });
  wireOutfits(view, () => {});
  on(view, 'click', '[data-retry]', async (e, b) => { await retry(b.dataset.retry); ctx.refresh(); });
  if (job && (job.status === 'queued' || job.status === 'running')) {
    watchJob(ctx, job.id, (j) => { const box = view.querySelector('#job'); if (box) box.innerHTML = jobCard(j, 'Understanding this item').toString(); })
      .then(() => ctx.refresh());
  }
  if (isDemo) view.querySelectorAll('#edit button[type=submit]').forEach((b) => { b.title = 'Read-only demo'; });
}

export async function render(view, params, ctx) {
  if (params[0] && params[0] !== 'add') return renderItem(view, params[0], ctx);
  return renderList(view, ctx, params[0] === 'add');
}
