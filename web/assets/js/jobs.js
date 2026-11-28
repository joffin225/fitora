// Background job card: live stages, progress, failure with "Retry from the failed step".
import { act, api, html, icon } from './core.js';

const STAGE_LABEL = { embed: 'Understand the photo', tag: 'Describe the item', check: 'Check the tags', analyze: 'Read your photos',
  train: 'Learn', collect: 'Collect examples', evaluate: 'Validate', generate: 'Ask the AI stylist' };

export function jobCard(job, title) {
  if (!job) return '';
  const running = job.status === 'queued' || job.status === 'running';
  const pctDone = job.progress != null ? Math.round(job.progress * 100) : null;
  return html`<div class="card stack" aria-live="polite">
    <div class="row"><b>${title}</b><span class="spacer"></span>
      <span class="badge ${job.status === 'done' ? 'green' : job.status === 'failed' ? 'red' : 'blue'}">${{ queued: 'Waiting', running: 'Running', done: 'Done', failed: 'Failed' }[job.status] || job.status}</span></div>
    ${running ? html`<div class="progress ${pctDone == null ? 'indeterminate' : ''}"><i style="width:${pctDone ?? 35}%"></i></div>` : ''}
    ${job.message ? html`<p class="muted small">${job.message}</p>` : ''}
    <div class="steps">${(job.stages || []).map((s) => html`<div class="step ${s.status}"><span class="dot"></span><span class="grow">${STAGE_LABEL[s.name] || s.name}</span>${s.ms ? html`<span class="mono muted">${(s.ms / 1000).toFixed(1)}s</span>` : ''}</div>`)}</div>
    ${job.status === 'failed' ? html`<div class="callout error">${icon('alert')}<div class="grow">${job.error || 'Failed'}</div>
      <button class="btn sm" data-retry="${job.id}">${icon('refresh')} Retry from the failed step</button></div>` : ''}
  </div>`;
}

/** Poll a job every 2 s; calls onUpdate(job) and resolves when it stops running. */
export function watchJob(ctx, jobId, onUpdate) {
  return new Promise((resolve) => {
    const tick = async () => {
      const j = await api.get(`/jobs/${jobId}`).catch(() => null);
      if (!j) return;
      onUpdate(j);
      if (j.status === 'done' || j.status === 'failed') { clearInterval(id); resolve(j); }
    };
    const id = ctx.every(tick, 2000);
    tick();
  });
}

export async function retry(jobId) {
  return act(api.post(`/jobs/${jobId}/retry`), 'Retrying from the failed step');
}
