// Today: dashboard + "Style me". Results stay on screen while you navigate (module state).
import { ALGO_LABEL, OCCASIONS, api, callout, html, icon, isDemo, on, pct, storeGet, storeSet } from '../core.js';
import { outfitCard, wireOutfits } from '../outfit.js';

const state = { occasion: storeGet('fitora.occasion') || 'office', context: '', algorithm: null, result: null, shownTops: [], busy: false };

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
}

function weatherChip(w) {
  if (!w) return '';
  const rainy = (w.rain_chance || 0) >= 50;
  return html`<span class="weather-chip">${icon(rainy ? 'rain' : 'sun')}${w.place} · ${Math.round(w.min_c)}–${Math.round(w.max_c)}°C · ${w.rain_chance ?? 0}% rain</span>`;
}

function nextStep(s, profile) {
  if (!s.total_items) return callout('next', html`<b>Next:</b> add your clothes. Open <a href="#/wardrobe/add">Wardrobe → Add clothes</a> and import a folder of photos (one item per photo).`);
  if (s.processing) return callout('info', html`Fitora is understanding ${s.processing} new item(s) in the background. You can already get outfits from the rest.`);
  if (s.flagged) return callout('next', html`<b>Next:</b> ${s.flagged} item(s) have tags worth checking. <a href="#/review">Review tags</a> so recommendations stay accurate.`);
  if (!profile?.analysis?.summary) return callout('next', html`<b>Next:</b> add 1–3 photos of yourself in <a href="#/profile">Style profile</a> so Fitora knows which colours flatter you.`);
  return '';
}

function resultsBlock() {
  const r = state.result;
  if (state.busy) {
    return html`<div class="card row" aria-live="polite"><span class="spinner"></span><span>Styling with the <b>${ALGO_LABEL[state.algorithm]}</b>${['llm', 'hybrid_llm'].includes(state.algorithm) ? ' (the AI stylist step takes 20–60 s on a laptop)' : ''}…</span></div>`;
  }
  if (!r) return '';
  if (r.error && !r.outfits.length) return callout('warn', r.error);
  return html`
    ${r.note ? callout('info', r.note) : ''}
    <div class="section-title"><h2>Your options</h2>
      <span class="muted small">${ALGO_LABEL[r.algorithm]} · ${r.duration_ms == null ? '' : r.duration_ms < 1000 ? `${r.duration_ms} ms` : `${(r.duration_ms / 1000).toFixed(1)} s`}${r.compat_model ? ' · learned compatibility on' : ''}</span></div>
    <div class="results" id="results">${r.outfits.map((o, i) => outfitCard(o, i, { showAlgo: false }))}</div>
    <div class="row" style="justify-content:center;margin-top:16px"><button class="btn" data-act="more">${icon('refresh')} Show different options</button></div>`;
}

export async function render(view, _params, ctx) {
  view.dataset.title = 'Today';
  const s = ctx.stats;
  const [weather, prof, algos] = await Promise.all([api.get('/weather').catch(() => null), api.get('/profile').catch(() => ({})),
    api.get('/lab/algorithms').catch(() => ({ default: 'hybrid' }))]);
  state.algorithm = state.algorithm || storeGet('fitora.algorithm') || algos.default || 'hybrid';
  const p = prof.profile || {};
  const cats = s.categories || {};

  const paint = () => {
    view.innerHTML = html`
      <div class="hello"><div><p class="muted">${new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })}</p>
        <h1>${greeting()}${p.name ? `, ${p.name}` : ''}</h1></div>${weatherChip(weather)}</div>
      <div class="stats">
        <a class="card stat" href="#/wardrobe" style="color:inherit;text-decoration:none"><span class="label">${icon('hanger')} Wardrobe</span><span class="num">${s.active_items ?? 0}</span>
          <span class="hint">${cats.top || 0} tops · ${cats.bottom || 0} bottoms · ${cats.footwear || 0} shoes</span></a>
        <a class="card stat" href="#/review" style="color:inherit;text-decoration:none"><span class="label">${icon('review')} Tags to check</span><span class="num">${s.flagged ?? 0}</span>
          <span class="hint">${s.confirmed || 0} confirmed by you</span></a>
        <a class="card stat" href="#/looks" style="color:inherit;text-decoration:none"><span class="label">${icon('looks')} Worn this month</span><span class="num">${s.looks_worn_30d ?? 0}</span>
          <span class="hint">Acceptance ${pct(s.acceptance_rate)}</span></a>
        <div class="card stat"><span class="label">${icon('chart')} Wardrobe used</span><span class="num grad-text">${pct(s.utilization_30d)}</span>
          <span class="hint">of your clothes worn in 30 days</span></div>
      </div>
      <div style="margin-top:14px">${nextStep(s, p)}</div>
      <section class="card composer">
        <h2>What's today about?</h2>
        <div class="chips" role="group" aria-label="Occasion">${OCCASIONS.map(([k, l]) => html`<button class="chip ${k === state.occasion ? 'on' : ''}" data-occ="${k}">${l}</button>`)}</div>
        <label class="field">Tell Fitora about your day <em>(optional)</em>
          <textarea id="context" rows="2" placeholder="e.g. Client pitch at 11, then drinks on a rooftop. Office AC is cold.">${state.context}</textarea></label>
        <div class="composer-foot">
          <div class="row"><span class="muted small">Algorithm</span>
            <div class="segment" role="group" aria-label="Algorithm">${Object.entries(ALGO_LABEL).map(([k, l]) => html`<button class="${k === state.algorithm ? 'on' : ''}" data-algo="${k}" title="${l}">${l}</button>`)}</div></div>
          <button class="btn primary" data-act="style" ${state.busy ? 'disabled' : ''}>${icon('sparkles')} Style me</button>
        </div>
      </section>
      <div id="out" style="margin-top:14px">${resultsBlock()}</div>`.toString();
  };

  const run = async (more = false) => {
    state.context = view.querySelector('#context')?.value || '';
    if (!more) state.shownTops = [];
    state.busy = true; paint();
    try {
      state.result = await api.post('/looks/recommend', { occasion: state.occasion, context: state.context, algorithm: state.algorithm, exclude_ids: state.shownTops });
      state.result.outfits.forEach((o) => state.shownTops.push(o.item_ids[0]));
    } catch (e) {
      state.result = { outfits: [], error: e.message, algorithm: state.algorithm };
    } finally { state.busy = false; paint(); }
  };

  paint();
  on(view, 'click', '[data-occ]', (e, b) => { state.context = view.querySelector('#context').value; state.occasion = b.dataset.occ; storeSet('fitora.occasion', state.occasion); paint(); });
  on(view, 'click', '[data-algo]', (e, b) => { state.context = view.querySelector('#context').value; state.algorithm = b.dataset.algo; storeSet('fitora.algorithm', state.algorithm); paint(); });
  on(view, 'click', '[data-act=style]', () => run(false));
  on(view, 'click', '[data-act=more]', () => run(true));
  wireOutfits(view, (lookId, look) => {
    const i = state.result.outfits.findIndex((o) => String(o.look_id) === String(lookId));
    if (i >= 0) {
      const old = state.result.outfits[i];
      state.result.outfits[i] = { ...old, ...look, look_id: look.id, items: look.items, scores: look.scores || old.scores, reasons: look.reasons || old.reasons };
      paint();
    }
  });
  if (isDemo && !state.result) run(false);
}
