// Settings: health checks with fixes, AI models (local / cloud with explicit opt-in), embeddings, tagging, privacy, data.
import { ALGO_LABEL, act, api, callout, html, icon, isDemo, on } from '../core.js';

const check = (title, c, fix) => callout(c?.ok ? 'ok' : 'error', html`<b>${title}</b> · ${c?.message || (c?.ok ? 'OK' : 'Unavailable')}${!c?.ok && fix ? html`<div class="small" style="margin-top:4px">${fix}</div>` : ''}`);

export async function render(view, _p, ctx) {
  view.dataset.title = 'Settings';
  const [h, s] = await Promise.all([api.get('/system/health'), api.get('/system/settings')]);
  const llm = s.llm;
  view.innerHTML = html`
    <div class="page-head"><div><h1>Settings</h1><p>Fitora ${h.version}${h.desktop ? ' · desktop app' : ''}</p></div></div>
    <div class="stack">
      <section class="stack"><h2>System health</h2>
        ${check(`AI model (${h.checks.llm.provider})`, h.checks.llm, html`Local: install Ollama from ollama.com, then <span class="mono">ollama pull ${llm.model}</span>. Or set Tagging to “Quick tags” below to run without it.`)}
        ${check(`Fashion embeddings (${h.checks.embedder.label})`, h.checks.embedder, 'Install the Python requirements (PyTorch). The model downloads once on first use (~0.8 GB).')}
        ${check('Storage', h.checks.storage, 'Free up disk space.')}
      </section>
      <form class="card stack" id="ai">
        <h2>AI models</h2>
        <div class="form-grid">
          <label class="field">Vision-language model provider<select name="provider">
            ${[['ollama', 'Ollama (local, private, free)'], ['gemini', 'Google Gemini (cloud)'], ['openai', 'OpenAI-compatible API (cloud or local server)']].map(([k, l]) => html`<option value="${k}" ${k === llm.provider ? 'selected' : ''}>${l}</option>`)}</select></label>
          <label class="field">Model<input name="model" value="${llm.model}" placeholder="qwen3-vl:8b-instruct"></label>
          <label class="field">Server URL <em>(cloud / OpenAI-compatible)</em><input name="base_url" value="${llm.base_url}"></label>
          <label class="field">API key <em>${llm.api_key_set ? '(saved; leave blank to keep)' : ''}</em><input name="api_key" type="password" autocomplete="off" placeholder="${llm.api_key_set ? '••••••••' : 'only for cloud providers'}"></label>
        </div>
        ${callout(llm.allow_external ? 'warn' : 'ok', llm.allow_external
    ? html`<b>Cloud AI allowed.</b> With a cloud provider, garment photos and photos of you are sent to that provider.`
    : html`<b>Private mode.</b> Cloud providers are blocked; everything runs on this computer.`)}
        <label class="row"><input type="checkbox" name="allow_external" ${llm.allow_external ? 'checked' : ''}> Allow cloud AI providers (sends photos to the provider)</label>
        <div class="form-grid">
          <label class="field">Fashion embedding model<select name="embedder">${s.vision.options.map((o) => html`<option value="${o.key}" ${o.key === s.vision.embedder ? 'selected' : ''}>${o.label} · ${o.licence}</option>`)}</select></label>
          <label class="field">Tagging<select name="tagging">
            <option value="vlm" ${s.tagging.strategy === 'vlm' ? 'selected' : ''}>Detailed tags (vision-language model, ~15 s per item)</option>
            <option value="zero-shot" ${s.tagging.strategy === 'zero-shot' ? 'selected' : ''}>Quick tags (embeddings only, instant, no LLM needed)</option></select></label>
          <label class="field">Default algorithm<select name="algorithm">${Object.entries(ALGO_LABEL).map(([k, l]) => html`<option value="${k}" ${k === s.recommend.algorithm ? 'selected' : ''}>${l}</option>`)}</select></label>
          <label class="field">Weather<select name="weather"><option value="1" ${s.weather.enabled ? 'selected' : ''}>On (Open-Meteo, sends your city name)</option><option value="0" ${s.weather.enabled ? '' : 'selected'}>Off</option></select></label>
        </div>
        <p class="muted small">Changing the embedding model re-embeds your wardrobe in the background. Trained compatibility models belong to one embedding model.</p>
        <div><button class="btn primary" type="submit">${icon('check')} Save settings</button></div>
      </form>
      <section class="card stack"><h2>Data & privacy</h2>
        <dl class="kv"><dt>Data folder</dt><dd class="mono">${s.storage.home}</dd><dt>Import folder</dt><dd class="mono">${s.storage.seed_dir}</dd>
          <dt>Password</dt><dd>${s.security.password_set ? 'Set: sign-in required' : 'Not set (fine on your own computer; set FITORA_UI_PASSWORD before putting Fitora online)'}</dd></dl>
        <p class="muted small">Photos are stored resized and without location data. Back up by copying the data folder. Delete it to start fresh.</p>
        ${window.pywebview?.api ? html`<div class="row"><button class="btn sm" data-reveal="data">${icon('folder')} Open data folder</button><button class="btn sm" data-reveal="logs">Show logs</button></div>` : ''}
      </section>
    </div>`.toString();
  view.querySelector('#ai').addEventListener('submit', async (e) => {
    e.preventDefault();
    const f = e.target;
    const body = {
      llm: { provider: f.provider.value, model: f.model.value.trim(), base_url: f.base_url.value.trim(), api_key: f.api_key.value, allow_external: f.allow_external.checked },
      vision: { embedder: f.embedder.value }, tagging: { strategy: f.tagging.value }, recommend: { algorithm: f.algorithm.value },
      weather: { enabled: f.weather.value === '1' },
    };
    if (await act(api.put('/system/settings', body), 'Settings saved')) ctx.refresh();
  });
  on(view, 'click', '[data-reveal]', (e, b) => window.pywebview.api.reveal(b.dataset.reveal));
  if (isDemo) view.querySelectorAll('button[type=submit]').forEach((b) => { b.title = 'Read-only demo'; });
}
