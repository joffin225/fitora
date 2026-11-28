// My looks: what you wore, saved and liked.
import { ALGO_LABEL, api, emptyState, fmtDate, html, icon, on, thumb } from '../core.js';

let view_ = 'worn';

export async function render(view, _p, ctx) {
  view.dataset.title = 'My looks';
  const looks = await api.get('/looks', { view: view_ });
  view.innerHTML = html`
    <div class="page-head"><div><h1>My looks</h1><p>Every look you wear, save or like teaches Fitora your taste.</p></div></div>
    <div class="row" style="margin-bottom:14px"><div class="segment">
      ${[['worn', 'Worn'], ['saved', 'Saved'], ['liked', 'Liked']].map(([k, l]) => html`<button class="${k === view_ ? 'on' : ''}" data-v="${k}">${l}</button>`)}</div></div>
    <div class="stack">${looks.length ? looks.map((lk) => html`
      <div class="card look-row">
        <div class="thumbs">${lk.items.map((i) => html`<img src="${thumb(i.image)}" alt="${i.name}" title="${i.name}" loading="lazy">`)}</div>
        <div class="grow"><b>${lk.title || 'Look'}</b>
          <div class="muted small">${fmtDate(lk.worn_at || lk.created_at)} · ${lk.occasion || ''}${lk.context ? ` · “${lk.context}”` : ''}</div></div>
        <span class="badge plain">${ALGO_LABEL[lk.algorithm] || lk.algorithm || ''}</span>
        ${lk.saved ? html`<span class="badge accent">${icon('bookmark')} Saved</span>` : ''}
      </div>`) : emptyState('looks', 'No looks yet', 'Style an outfit on Today, then wear, save or like it.', html`<a class="btn primary" href="#/">${icon('sparkles')} Style me</a>`)}</div>`.toString();
  on(view, 'click', '[data-v]', (e, b) => { view_ = b.dataset.v; ctx.refresh(); });
}
