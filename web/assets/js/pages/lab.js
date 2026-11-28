// Algorithm Lab: compare algorithms blind, see the leaderboard, evaluate on your data, tune weights, train models.
import { ALGO_LABEL, OCCASIONS, act, api, callout, fmtDate, html, icon, isDemo, num, on, pct, thumb, toast } from '../core.js';
import { jobCard, retry, watchJob } from '../jobs.js';

const TABS = [['arena', 'Blind comparison'], ['board', 'Leaderboard'], ['evaluate', 'Evaluate'], ['weights', 'Ranking weights'], ['models', 'Models']];
const ALGO_TEXT = {
  hybrid: 'Retrieves candidates per slot, scores every combination on compatibility, occasion and weather, your taste and freshness, then diversifies (MMR).',
  hybrid_llm: 'The hybrid ranker builds and scores complete outfits; the AI stylist picks 3 and writes notes, but can never add items.',
  llm: 'The v0.1 approach: the vision-language model composes outfits from a shortlist. Slowest; good explanations.',
  rules: 'Hybrid without embeddings: attributes, colour theory and dress code only. A strong, fast baseline.',
  similarity: 'Pairs pieces that look alike. A deliberately naive baseline: similar ≠ compatible.',
};
const arena = { occasion: 'casual', context: '', data: null, reveal: null, busy: false };
let evalResult = null;

const lookTile = (o, label) => html`<div class="card stack">
  <div class="row"><span class="badge accent">${label}</span><b class="grow">${o.title}</b></div>
  <div class="look">${o.items.slice(0, 3).map((i) => html`<div class="piece"><img src="${thumb(i.image)}" alt="${i.name}" loading="lazy"><span class="cap">${i.name}</span></div>`)}</div>
  ${o.items.length > 3 ? html`<div class="extras">${o.items.slice(3).map((i) => html`<div class="piece"><img src="${thumb(i.image)}" alt="${i.name}" title="${i.name}"></div>`)}</div>` : ''}</div>`;

async function tabArena(box, ctx) {
  const paint = () => {
    const d = arena.data;
    box.innerHTML = html`
      ${callout('info', html`Two algorithms style the same request; you pick the better look without knowing which is which. Your votes rank the algorithms (Elo) and also train your taste.`)}
      <div class="card stack" style="margin-top:14px">
        <div class="chips">${OCCASIONS.map(([k, l]) => html`<button class="chip ${k === arena.occasion ? 'on' : ''}" data-occ="${k}">${l}</button>`)}</div>
        <div class="row"><input id="actx" placeholder="Optional context, e.g. rooftop dinner" value="${arena.context}" class="grow" style="max-width:520px">
          <button class="btn primary" data-act="compare" ${arena.busy ? 'disabled' : ''}>${icon('lab')} ${d ? 'New comparison' : 'Compare two algorithms'}</button></div>
      </div>
      ${arena.busy ? html`<div class="card row" style="margin-top:14px"><span class="spinner"></span>Styling with two algorithms… (an AI-stylist algorithm can take up to a minute)</div>` : ''}
      ${d && !arena.busy ? html`<div class="arena" style="margin-top:14px">${lookTile(d.a, 'Look A')}${lookTile(d.b, 'Look B')}</div>
        ${arena.reveal ? callout('ok', html`You picked <b>${arena.reveal.winner === 'tie' ? 'a tie' : `Look ${arena.reveal.winner.toUpperCase()}`}</b>. A was <b>${arena.reveal.a}</b>, B was <b>${arena.reveal.b}</b>.`)
    : html`<div class="vote-bar"><button class="btn" data-vote="a">${icon('back')} A is better</button><button class="btn" data-vote="tie">About the same</button>
            <button class="btn" data-vote="b">B is better ${icon('arrow')}</button></div>`}` : ''}`.toString();
  };
  paint();
  on(box, 'click', '[data-occ]', (e, b) => { arena.context = box.querySelector('#actx').value; arena.occasion = b.dataset.occ; paint(); });
  on(box, 'click', '[data-act=compare]', async () => {
    arena.context = box.querySelector('#actx').value;
    arena.busy = true; arena.reveal = null; paint();
    try { arena.data = await api.post('/lab/arena', { occasion: arena.occasion, context: arena.context }); } catch (e) { toast(e.message, e.code === 'demo' ? 'info' : 'error'); }
    arena.busy = false; paint();
  });
  on(box, 'click', '[data-vote]', async (e, b) => {
    const r = await act(api.post(`/lab/arena/${arena.data.id}/vote`, { winner: b.dataset.vote }));
    if (r) { arena.reveal = r; paint(); ctx.loadStats(); }
  });
}

async function tabBoard(box) {
  const b = await api.get('/lab/leaderboard');
  box.innerHTML = html`
    <p class="muted" style="margin-bottom:12px">${b.votes} vote(s) so far. Ratings start at 1000 and move with every blind comparison; a few dozen votes give a meaningful ranking.</p>
    <div class="table-wrap"><table><thead><tr><th>#</th><th>Algorithm</th><th>Elo</th><th>Games</th><th>Won</th><th>Lost</th><th>Tied</th><th>Win rate</th></tr></thead>
    <tbody>${b.board.map((r, i) => html`<tr><td class="mono">${i + 1}</td><td><b>${r.label}</b></td><td class="metric-num">${r.elo}</td><td>${r.games}</td><td>${r.wins}</td><td>${r.losses}</td><td>${r.ties}</td><td>${pct(r.win_rate)}</td></tr>`)}</tbody></table></div>
    <div class="section-title"><h2>The algorithms</h2></div>
    <div class="algo-key">${Object.entries(ALGO_LABEL).map(([k, l]) => html`<div class="card tight"><b>${l}</b><p class="muted small" style="margin-top:4px">${ALGO_TEXT[k]}</p></div>`)}</div>`.toString();
}

function evalTable(res) {
  const rows = [res.current, ...(res.ablations || [])];
  return html`<div class="table-wrap"><table><thead><tr><th>Setting</th><th>Fill-in-the-blank hit@1</th><th>hit@3</th><th>MRR</th><th>Compatibility AUC</th><th>Agrees with your votes</th></tr></thead>
    <tbody>${rows.map((r, i) => html`<tr ${i === 0 ? 'style="font-weight:600"' : ''}><td>${r.label}</td><td class="metric-num">${pct(r.fitb['hit@1'])}</td><td class="metric-num">${pct(r.fitb['hit@3'])}</td>
      <td class="metric-num">${num(r.fitb.mrr)}</td><td class="metric-num">${num(r.compat.auc)}</td><td class="metric-num">${r.votes.n ? pct(r.votes.agreement) : '–'}</td></tr>`)}</tbody></table></div>`;
}

async function tabEvaluate(box) {
  const paint = (busy) => {
    const c = evalResult?.catalog;
    box.innerHTML = html`
      ${callout('info', html`Evaluated on <b>your</b> data: looks you wore, liked or saved (positives), looks you disliked, and your Lab votes.
        <b>Fill-in-the-blank</b> hides one piece of each positive look and checks whether Fitora ranks it first. <b>Ablations</b> remove one signal at a time to show what each contributes.`)}
      <div class="row" style="margin:14px 0"><button class="btn primary" data-act="eval" ${busy ? 'disabled' : ''}>${icon('chart')} ${busy ? 'Evaluating…' : 'Run evaluation'}</button></div>
      ${evalResult ? html`
        <div class="stats" style="margin-bottom:14px">
          <div class="card stat"><span class="label">Positive looks</span><span class="num">${c.positive_looks}</span><span class="hint">${c.disliked_looks} disliked · ${c.votes} votes</span></div>
          <div class="card stat"><span class="label">Diversity</span><span class="num">${pct(c.diversity)}</span><span class="hint">different pieces between options</span></div>
          <div class="card stat"><span class="label">Coverage</span><span class="num">${pct(c.coverage)}</span><span class="hint">of wardrobe recommended (60 days)</span></div>
          <div class="card stat"><span class="label">Utilisation</span><span class="num">${pct(c.utilization_30d)}</span><span class="hint">of wardrobe worn (30 days)</span></div>
        </div>
        ${evalTable(evalResult)}
        ${c.positive_looks < 20 ? html`<div style="margin-top:12px">${callout('warn', html`Only ${c.positive_looks} positive look(s): treat these numbers as early signals. Wear, like and save looks (or vote in Blind comparison) to make them reliable.`)}</div>` : ''}` : ''}`.toString();
  };
  paint(false);
  on(box, 'click', '[data-act=eval]', async () => {
    paint(true);
    try { evalResult = await api.post('/lab/evaluate', {}); } catch (e) { toast(e.message, 'error'); }
    paint(false);
  });
}

async function tabWeights(box) {
  const w = await api.get('/lab/weights');
  const NAMES = { compatibility: 'Compatibility', context: 'Occasion & weather', preference: 'Your taste', availability: 'Freshness' };
  box.innerHTML = html`
    ${callout('info', html`Final score = weighted sum of the four signals (weights are normalised). Change them, then run <b>Evaluate</b> to see the effect on your own data.`)}
    <form class="card weights" id="wf" style="margin-top:14px">
      ${Object.entries(NAMES).map(([k, l]) => html`<div class="weight"><label for="w-${k}">${l}</label>
        <input type="range" id="w-${k}" name="${k}" min="0" max="1" step="0.05" value="${w.weights[k]}"><span class="v" data-v="${k}">${num(w.weights[k])}</span></div>`)}
      <div class="row"><button class="btn primary" type="submit">${icon('check')} Save weights</button>
        <button class="btn" type="button" data-act="reset">Reset to defaults</button></div>
    </form>`.toString();
  const f = box.querySelector('#wf');
  f.addEventListener('input', (e) => { const v = box.querySelector(`[data-v=${e.target.name}]`); if (v) v.textContent = num(+e.target.value); });
  f.addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(Object.keys(NAMES).map((k) => [k, +f[k].value]));
    await act(api.put('/lab/weights', body), 'Weights saved. New recommendations use them.');
  });
  on(box, 'click', '[data-act=reset]', async () => {
    const d = { compatibility: 0.4, context: 0.3, preference: 0.2, availability: 0.1 };
    Object.entries(d).forEach(([k, v]) => { f[k].value = v; box.querySelector(`[data-v=${k}]`).textContent = num(v); });
    await act(api.put('/lab/weights', d), 'Defaults restored');
  });
}

async function tabModels(box, ctx) {
  const { models, jobs } = await api.get('/lab/models');
  const live = jobs.find((j) => ['queued', 'running'].includes(j.status));
  box.innerHTML = html`
    ${callout('info', html`The <b>learned compatibility model</b> is a small set-transformer over fashion embeddings (OutfitTransformer-style). Until one is trained and validated, Fitora uses zero-shot compatibility (colour theory, formality, patterns, style coherence). A model switches on automatically only if its validation AUC is at least 0.60.`)}
    <div class="two-col" style="margin-top:14px">
      <div class="card stack"><h3>${icon('up')} Learn from your feedback</h3>
        <p class="muted small">Looks you wore, liked or saved are positives; disliked looks plus automatically generated look-alike swaps are negatives. Needs 8+ positive looks.</p>
        <div><button class="btn primary" data-train="feedback">Train from my feedback</button></div></div>
      <div class="card stack"><h3>${icon('sparkles')} Teach from the AI stylist</h3>
        <p class="muted small">The local vision-language model styles your wardrobe for 10 typical occasions (about 5–10 minutes). Those looks become training data, so Fitora learns a fast model with no external dataset.</p>
        <div><button class="btn" data-train="distill">Teach from the AI stylist</button></div></div>
    </div>
    <div id="job" style="margin-top:14px">${live ? jobCard(live, 'Training') : jobs[0]?.status === 'failed' ? jobCard(jobs[0], 'Last training') : ''}</div>
    <div class="section-title"><h2>Trained models</h2></div>
    ${models.length ? html`<div class="table-wrap"><table><thead><tr><th>Model</th><th>Trained</th><th>Data</th><th>Positives</th><th>Negatives</th><th>Validation AUC</th><th>Status</th><th></th></tr></thead>
      <tbody>${models.map((m) => html`<tr><td class="mono">#${m.id}</td><td>${fmtDate(m.created_at)}</td><td>${m.source}</td><td>${m.n_pos}</td><td>${m.n_neg}</td>
        <td class="metric-num">${num(m.metrics?.val_auc)}</td><td>${m.active ? html`<span class="badge green">In use</span>` : html`<span class="badge">Off</span>`}</td>
        <td><button class="btn sm" data-activate="${m.id}" data-on="${m.active ? 0 : 1}">${m.active ? 'Turn off' : 'Use this model'}</button></td></tr>`)}</tbody></table></div>`
    : html`<p class="muted">No trained models yet.</p>`}
    <div class="section-title"><h2>Train on Polyvore (optional, research)</h2></div>
    <div class="card stack small"><p>For a general fashion-compatibility prior, train the same model on the Polyvore Outfits dataset on a GPU, then copy the checkpoint into Fitora's models folder:</p>
      <code class="mono">python scripts/train_polyvore.py --data /path/to/polyvore_outfits --split nondisjoint --out polyvore.pt</code>
      <p class="muted">Polyvore is licensed for non-commercial research. Check its terms before shipping a model trained on it.</p></div>`.toString();
  const follow = (id) => watchJob(ctx, id, (j) => { box.querySelector('#job').innerHTML = jobCard(j, 'Training').toString(); }).then(() => ctx.refresh());
  on(box, 'click', '[data-train]', async (e, b) => {
    const r = await act(api.post('/lab/train', { source: b.dataset.train }), 'Training started in the background');
    if (r) follow(r.job_id);
  });
  on(box, 'click', '[data-activate]', async (e, b) => { if (await act(api.post(`/lab/models/${b.dataset.activate}/activate`, { active: b.dataset.on === '1' }), 'Updated')) ctx.refresh(); });
  on(box, 'click', '[data-retry]', async (e, b) => { const r = await retry(b.dataset.retry); if (r) follow(r.job_id); });
  if (live) follow(live.id);
}

export async function render(view, params, ctx) {
  const tab = TABS.some(([k]) => k === params[0]) ? params[0] : 'arena';
  view.dataset.title = 'Algorithm Lab';
  view.innerHTML = html`
    <div class="page-head"><div><h1>Algorithm Lab</h1><p>Compare recommendation algorithms on your own wardrobe, measure them, and train Fitora's models.</p></div></div>
    <nav class="tabs">${TABS.map(([k, l]) => html`<a href="#/lab/${k}" class="${k === tab ? 'active' : ''}">${l}</a>`)}</nav>
    <div id="tab"></div>`.toString();
  const box = view.querySelector('#tab');
  await ({ arena: tabArena, board: tabBoard, evaluate: tabEvaluate, weights: tabWeights, models: tabModels }[tab])(box, ctx);
  if (isDemo) view.querySelectorAll('form button[type=submit]').forEach((b) => { b.title = 'Read-only demo'; });
}
