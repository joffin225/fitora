// Review tags: AI tags are suggestions until confirmed. Flagged items first, with the reason they were flagged.
import { CATEGORY_LABEL, act, api, callout, dots, emptyState, html, icon, on, swatch, thumb } from '../core.js';

const FLAG = {
  name_category_mismatch: "The name doesn't match the category", models_disagree: 'The two AI models disagree on the category',
  low_confidence: "The AI wasn't sure about this one", not_clothing: "The AI didn't see a clothing item",
  possible_duplicate: 'Looks like a duplicate of another item', zero_shot_tags: 'Quick tags from image embeddings: please check them',
};
let mode = 'flagged';

export async function render(view, _p, ctx) {
  view.dataset.title = 'Review tags';
  const queue = await api.get('/items/review');
  const flagged = queue.filter((i) => (i.flags || []).length);
  const list = mode === 'flagged' ? flagged : queue;
  const clean = queue.length - flagged.length;
  view.innerHTML = html`
    <div class="page-head"><div><h1>Review tags</h1><p>Everything here is an AI suggestion until you confirm it. Confirmed tags are never overwritten.</p></div>
      <div class="row"><button class="btn success" data-act="bulk" ${clean ? '' : 'disabled'}>${icon('check')} Confirm ${clean} item(s) without warnings</button></div></div>
    ${callout('info', html`Fitora cross-checks two AI models (the vision-language tagger and the fashion embedding model) and its own rules. Disagreements land here first.`)}
    <div class="row" style="margin:16px 0"><div class="segment">
      <button class="${mode === 'flagged' ? 'on' : ''}" data-mode="flagged">Needs a look ${flagged.length}</button>
      <button class="${mode === 'all' ? 'on' : ''}" data-mode="all">All suggestions ${queue.length}</button></div></div>
    <div class="stack">${list.length ? list.map((it) => html`
      <div class="card review ${(it.flags || []).length ? '' : 'ok'}">
        <a href="#/wardrobe/${it.id}"><img src="${thumb(it.image)}" alt=""></a>
        <div class="stack" style="gap:6px"><a href="#/wardrobe/${it.id}" style="color:inherit"><b>${it.name}</b></a>
          <div class="row small muted"><span class="badge plain">${CATEGORY_LABEL[it.category] || it.category}</span>${it.subtype}
            <span>${swatch(it.primary_color)}${it.primary_color}</span>${it.pattern} ${dots(it.formality)}</div>
          <div class="small muted">Good for: ${(it.occasions || []).join(', ') || '–'}</div>
          ${(it.flags || []).map((f) => html`<div class="flag-line">${icon('alert')}${FLAG[f] || f}</div>`)}</div>
        <div class="row"><a class="btn sm" href="#/wardrobe/${it.id}">${icon('edit')} Edit</a>
          <button class="btn sm success" data-confirm="${it.id}">${icon('check')} Looks right</button></div>
      </div>`) : emptyState('check', 'All caught up', mode === 'flagged' ? 'No items need attention.' : 'Every tag is confirmed.')}</div>`.toString();
  on(view, 'click', '[data-mode]', (e, b) => { mode = b.dataset.mode; ctx.refresh(); });
  on(view, 'click', '[data-confirm]', async (e, b) => { if (await act(api.post(`/items/${b.dataset.confirm}/confirm`), 'Confirmed')) ctx.refresh(); });
  on(view, 'click', '[data-act=bulk]', async () => {
    const r = await act(api.post('/items/confirm-clean'));
    if (r) { ctx.refresh(); }
  });
}
