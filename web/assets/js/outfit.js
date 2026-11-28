// Outfit card: pieces, score ring, signal bars, evidence-based reasons, feedback, swap a piece.
import { ALGO_LABEL, SIGNALS, SIGNAL_COLOR, act, api, html, icon, isDemo, on, openDialog, thumb, toast } from './core.js';

const piece = (it, lookId, swappable = true) => html`
  <div class="piece" title="${it.name}">
    <img src="${thumb(it.image)}" alt="${it.name}" loading="lazy">
    <span class="cap">${it.name}</span>
    ${swappable && lookId ? html`<button class="swap" data-act="swap" data-look="${lookId}" data-item="${it.id}" aria-label="Swap ${it.name}" title="Swap this piece">${icon('swap')}</button>` : ''}
  </div>`;

export function signalBars(scores) {
  return html`<div class="signals">${SIGNALS.map(([k, label, color]) => {
    const v = scores?.[k];
    return v == null ? '' : html`<div class="signal"><span>${label}</span><span class="bar"><i style="width:${Math.round(v * 100)}%;background:${color}"></i></span><span class="v">${Math.round(v * 100)}</span></div>`;
  })}</div>`;
}

export function reasonsList(reasons, limit = 6) {
  const list = (reasons || []).filter((r) => r.text && r.signal !== 'stylist').slice(0, limit);
  return html`<ul class="reasons">${list.map((r) => html`<li class="${r.tone === 'warn' ? 'warn' : ''}" style="--c:${SIGNAL_COLOR[r.signal] || 'var(--muted)'}">${r.text}</li>`)}</ul>`;
}

export function outfitCard(o, idx, { showAlgo = true, actions = true } = {}) {
  const [main, ...rest] = o.items;
  const core = rest.filter((i) => ['bottom', 'footwear'].includes(i.category));
  const extra = rest.filter((i) => !['bottom', 'footwear'].includes(i.category));
  const final = Math.round((o.scores?.final || 0) * 100);
  const status = o.status || 'shown';
  return html`
  <article class="card outfit" data-look="${o.look_id}">
    <div class="outfit-head">
      <div class="grow"><div class="rank">Option ${idx + 1}${showAlgo && o.algorithm ? ` · ${ALGO_LABEL[o.algorithm] || o.algorithm}` : ''}</div>
        <h3>${o.title}</h3></div>
      <div class="ring" style="--v:${final}" title="Overall score"><b>${final}</b></div>
    </div>
    <div class="look">${piece(main, o.look_id)}${core.map((i) => piece(i, o.look_id))}</div>
    ${extra.length ? html`<div class="extras">${extra.map((i) => piece(i, o.look_id))}</div>` : ''}
    ${signalBars(o.scores)}
    ${o.why ? html`<div class="note"><b>${icon('sparkles')} AI stylist note</b>${o.why}</div>` : ''}
    ${reasonsList(o.reasons)}
    ${o.tips?.length ? html`<ul class="tips">${o.tips.map((t) => html`<li>${t}</li>`)}</ul>` : ''}
    ${actions ? html`<div class="outfit-actions">
      <button class="btn sm ${status === 'worn' ? 'success' : 'primary'}" data-act="wear" ${status === 'worn' ? 'disabled' : ''}>${icon('check')}${status === 'worn' ? 'Logged for today' : 'Wear today'}</button>
      <button class="btn icon sm ${status === 'liked' ? 'on' : ''}" data-act="like" aria-label="Like" title="Like">${icon('up')}</button>
      <button class="btn icon sm ${status === 'disliked' ? 'on' : ''}" data-act="dislike" aria-label="Dislike" title="Not for me">${icon('down')}</button>
      <button class="btn icon sm ${o.saved ? 'on' : ''}" data-act="save" aria-label="Save" title="Save this look">${icon('bookmark')}</button>
    </div>` : ''}
  </article>`;
}

/** Wire feedback + swap on a container of outfit cards. onChange(lookId, newLook) re-renders one card. */
export function wireOutfits(root, onChange) {
  const msg = { wear: 'Logged. These pieces rest for a few days.', like: 'Noted: Fitora learns from this.', dislike: 'Noted: fewer looks like this.', save: 'Saved to My looks' };
  on(root, 'click', '[data-act=wear],[data-act=like],[data-act=dislike],[data-act=save]', async (e, b) => {
    const card = b.closest('[data-look]');
    const kind = b.dataset.act;
    b.disabled = true;
    const res = await act(api.post(`/looks/${card.dataset.look}/feedback`, { kind }), msg[kind]);
    b.disabled = false;
    if (res && res !== true) onChange?.(card.dataset.look, res);
  });
  on(root, 'click', '[data-act=swap]', async (e, b) => {
    e.preventDefault();
    if (isDemo) { toast('Swapping pieces works in the installed app.', 'info'); return; }
    const lookId = b.dataset.look; const itemId = b.dataset.item;
    const d = openDialog(html`<h3>Swap this piece</h3><p class="muted small">Alternatives from your wardrobe, ranked with the rest of the look fixed.</p>
      <div id="alts" class="stack" style="margin-top:12px"><div class="skeleton" style="height:120px"></div></div>
      <div class="row"><button class="btn" data-close>Cancel</button></div>`);
    try {
      const alts = await api.get(`/looks/${lookId}/alternatives`, { item_id: itemId });
      d.querySelector('#alts').innerHTML = (alts.length ? html`${alts.map((a) => html`
        <button class="card tight row" style="text-align:left;cursor:pointer;color:inherit;width:100%" data-pick="${a.item.id}">
          <img src="${thumb(a.item.image)}" alt="" style="width:56px;height:56px;border-radius:9px;object-fit:cover">
          <span class="grow"><b>${a.item.name}</b><br><span class="muted small">Score ${Math.round(a.final * 100)} · ${a.delta >= 0 ? '+' : ''}${Math.round(a.delta * 100)} vs current</span></span>
          ${icon('arrow')}</button>`)}` : html`<p class="muted">No other items in this category.</p>`).toString();
      d.querySelector('#alts').addEventListener('click', async (ev) => {
        const pick = ev.target.closest('[data-pick]');
        if (!pick) return;
        const res = await act(api.post(`/looks/${lookId}/replace`, { item_id: +itemId, new_item_id: +pick.dataset.pick }), 'Swapped. Fitora learns from your choice.');
        d.close();
        if (res && res !== true) onChange?.(lookId, res);
      });
    } catch (err) { d.querySelector('#alts').innerHTML = html`<p class="muted">${err.message}</p>`.toString(); }
  });
}

export function miniLook(o) {
  return html`<a class="card tight mini" href="#/looks">
    <div class="thumbs">${o.items.slice(0, 3).map((i) => html`<img src="${thumb(i.image)}" alt="${i.name}" loading="lazy">`)}</div>
    <b class="small">${o.title}</b><span class="muted small">Score ${Math.round((o.scores?.final || 0) * 100)}</span></a>`;
}
