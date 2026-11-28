// Style profile: photos of you → AI style analysis; explicit preferences that steer the ranking.
import { STYLES, act, api, callout, confirmDialog, html, icon, isDemo, on, thumb, toast } from '../core.js';
import { jobCard, watchJob } from '../jobs.js';

const list = (s) => String(s || '').split(',').map((x) => x.trim()).filter(Boolean);
const chips = (arr) => html`<div class="chips">${(arr || []).map((c) => html`<span class="badge plain">${c}</span>`)}</div>`;

export async function render(view, _p, ctx) {
  view.dataset.title = 'Style profile';
  const { profile: p, photos, analysis_job: lastJob } = await api.get('/profile');
  const a = p.analysis || {};
  const running = lastJob && ['queued', 'running'].includes(lastJob.status) ? lastJob : null;
  view.innerHTML = html`
    <div class="page-head"><div><h1>Style profile</h1><p>Your photos stay on this computer. Only the local AI reads them, unless you switch to a cloud model.</p></div></div>
    <div class="two-col">
      <section class="card stack">
        <h2>Photos of you</h2>
        <p class="muted small">1–3 clear, well-lit photos. Full body helps. Fitora uses the latest three.</p>
        <div class="photos">${photos.length ? photos.map((ph) => html`<figure><img src="${thumb(ph.image)}" alt="You">
          <button class="btn icon sm" data-del="${ph.id}" aria-label="Remove photo">${icon('x')}</button></figure>`) : html`<p class="muted">No photos yet.</p>`}</div>
        <div class="row"><label class="btn">${icon('upload')} Add photos<input type="file" id="ph" accept="image/*,.heic" multiple hidden></label>
          <button class="btn primary" data-act="analyze" ${photos.length && !running ? '' : 'disabled'}>${icon('sparkles')} Analyse my look</button></div>
        <div id="job">${running ? jobCard(running, 'Reading your photos') : lastJob?.status === 'failed' ? jobCard(lastJob, 'Style analysis') : ''}</div>
      </section>
      <section class="card stack">
        <h2>Preferences</h2>
        <form id="prefs" class="stack">
          <div class="form-grid"><label class="field">Name<input name="name" value="${p.name || ''}"></label>
            <label class="field">City <em>(for today's weather)</em><input name="city" value="${p.city || ''}" placeholder="e.g. London"></label></div>
          <label class="field">Favourite colours <em>(comma separated)</em><input name="favorite_colors" value="${(p.favorite_colors || []).join(', ')}" placeholder="navy, olive, white"></label>
          <label class="field">Colours to avoid<input name="avoid_colors" value="${(p.avoid_colors || []).join(', ')}" placeholder="neon yellow"></label>
          <div class="field">Styles I like<div class="checks">${STYLES.map(([k, l]) => html`<label><input type="checkbox" name="styles" value="${k}" ${(p.styles || []).includes(k) ? 'checked' : ''}>${l}</label>`)}</div></div>
          <label class="field">Notes for the AI stylist<textarea name="preferences" rows="2" placeholder="I tuck in shirts at work; no shorts outside home.">${p.preferences || ''}</textarea></label>
          <div><button class="btn primary" type="submit">${icon('check')} Save preferences</button></div>
        </form>
      </section>
    </div>
    <section class="card stack" style="margin-top:14px">
      <div class="row"><h2>What the AI sees</h2><span class="badge violet">AI suggestion</span></div>
      ${a.summary ? html`<p>${a.summary}</p><dl class="kv">
        <dt>Skin tone</dt><dd>${a.skin_tone} · ${a.undertone} undertone</dd><dt>Hair</dt><dd>${a.hair}</dd>
        <dt>Build</dt><dd>${a.build} · ${a.height_impression}</dd><dt>Current style</dt><dd>${a.current_style}</dd>
        <dt>Colours that flatter</dt><dd>${chips(a.flattering_colors)}</dd><dt>Use carefully</dt><dd>${chips(a.colors_to_use_carefully)}</dd>
        <dt>Fit advice</dt><dd><ul class="tips">${(a.fit_advice || []).map((t) => html`<li>${t}</li>`)}</ul></dd></dl>
        <p class="muted small">Flattering colours add a small bonus in the “Your taste” signal.</p>`
    : callout('next', html`<b>Next:</b> add photos and click <b>Analyse my look</b>.`)}
    </section>`.toString();

  view.querySelector('#ph').addEventListener('change', async (e) => {
    try { await api.upload('/profile/photos', e.target.files); toast('Photos added'); ctx.refresh(); } catch (err) { toast(err.message, err.code === 'demo' ? 'info' : 'error'); }
  });
  on(view, 'click', '[data-del]', async (e, b) => {
    if (await confirmDialog({ title: 'Remove this photo?', body: 'It is deleted from Fitora. The style analysis stays until you analyse again.', confirm: 'Remove', danger: true })
      && await act(api.del(`/profile/photos/${b.dataset.del}`))) ctx.refresh();
  });
  on(view, 'click', '[data-act=analyze]', async (e, b) => {
    b.disabled = true;
    const r = await act(api.post('/profile/analyze'));
    if (!r) { b.disabled = false; return; }
    await watchJob(ctx, r.job_id, (j) => { view.querySelector('#job').innerHTML = jobCard(j, 'Reading your photos').toString(); });
    ctx.refresh();
  });
  view.querySelector('#prefs').addEventListener('submit', async (e) => {
    e.preventDefault();
    const f = e.target;
    const body = { name: f.name.value, city: f.city.value, preferences: f.preferences.value, favorite_colors: list(f.favorite_colors.value),
      avoid_colors: list(f.avoid_colors.value), styles: [...f.querySelectorAll('[name=styles]:checked')].map((x) => x.value) };
    if (await act(api.put('/profile', body), 'Saved')) ctx.refresh();
  });
  if (running) watchJob(ctx, running.id, (j) => { view.querySelector('#job').innerHTML = jobCard(j, 'Reading your photos').toString(); }).then(() => ctx.refresh());
  if (isDemo) view.querySelectorAll('button[type=submit]').forEach((b) => { b.title = 'Read-only demo'; });
}
