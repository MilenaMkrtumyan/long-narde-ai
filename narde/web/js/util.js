export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'html') el.innerHTML = v;
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k === 'style' && typeof v === 'object') {
      for (const [sk, sv] of Object.entries(v)) {
        if (sk.startsWith('--')) el.style.setProperty(sk, sv); else el.style[sk] = sv;
      }
    }
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

const SVGNS = 'http://www.w3.org/2000/svg';
export function s(tag, attrs = {}, ...children) {
  const el = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function esc(str) {
  return String(str).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

export const fmt = {
  int: v => (v === null || v === undefined) ? '—' : Math.round(v).toLocaleString(),
  ms: v => (v === null || v === undefined) ? '—' : (v >= 1000 ? (v / 1000).toFixed(2) + ' s' : (v >= 10 ? v.toFixed(0) : v.toFixed(1)) + ' ms'),
  pct: (v, d = 1) => (v === null || v === undefined) ? '—' : (v * 100).toFixed(d) + '%',
  pct100: (v, d = 1) => (v === null || v === undefined) ? '—' : v.toFixed(d) + '%',
  val: v => (v === null || v === undefined) ? '—' : (v >= 0 ? '+' : '') + v.toFixed(3),
  num: (v, d = 2) => (v === null || v === undefined) ? '—' : Number(v).toFixed(d),
};

export function toast(msg, isError = false) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = 'toast show' + (isError ? ' error' : '');
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => { t.className = 'toast'; }, isError ? 4200 : 2600);
}

export async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  };
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({ error: 'invalid server response' }));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

export async function waitJob(jobId, onUpdate, interval = 250) {
  for (;;) {
    const job = await api(`/api/job/${jobId}`);
    if (onUpdate) onUpdate(job);
    if (job.status === 'done') return job.result;
    if (job.status === 'error') throw new Error(job.error || 'job failed');
    if (job.status === 'cancelled') throw new Error('cancelled');
    await new Promise(r => setTimeout(r, interval));
  }
}

export class ProgressBar {
  constructor(el) { this.el = el; this.bar = el.querySelector('.bar'); this.text = el.querySelector('span'); }
  show(msg = 'Working…') { this.el.classList.remove('hidden'); this.set(0, msg); }
  set(frac, msg) { this.bar.style.width = `${Math.round(frac * 100)}%`; if (msg !== undefined) this.text.textContent = msg; }
  hide() { this.el.classList.add('hidden'); }
}

export function algoBadge(spec) {
  const a = spec.algorithm;
  const cls = a === 'expectiminimax' ? 'emm' : a === 'expectiminimax_pruned' ? 'emmp' : a === 'mcts' ? 'mcts' : 'random';
  const txt = a === 'expectiminimax' ? 'Expectiminimax' : a === 'expectiminimax_pruned' ? 'EMM + pruning' : a === 'mcts' ? 'MCTS' : 'Random';
  return h('span', { class: `badge ${cls}` }, txt);
}

export function specLabel(spec) {
  if (!spec) return '';
  switch (spec.algorithm) {
    case 'expectiminimax': return `Expectiminimax · depth ${spec.depth}`;
    case 'expectiminimax_pruned': return `EMM + α-β/Star1 · depth ${spec.depth}`;
    case 'mcts': return `MCTS · ${spec.simulations} sims${spec.playout_limit ? ` · cutoff ${spec.playout_limit}` : ''}`;
    default: return 'Random';
  }
}

export const ALGO_COLORS = {
  expectiminimax: '#2f5d8a',
  expectiminimax_pruned: '#2e7d4f',
  mcts: '#7a5aa6',
  random: '#8a8173',
};

export function agentForm(initial = { algorithm: 'expectiminimax_pruned', depth: 2 }, { allowRandom = true } = {}) {
  const sel = h('select', {},
    h('option', { value: 'expectiminimax' }, 'Expectiminimax'),
    h('option', { value: 'expectiminimax_pruned' }, 'Expectiminimax + pruning'),
    h('option', { value: 'mcts' }, 'Monte Carlo Tree Search'),
    allowRandom ? h('option', { value: 'random' }, 'Random (baseline)') : null);
  sel.value = initial.algorithm;
  const depth = h('select', {}, ...[1, 2, 3, 4].map(d => h('option', { value: d }, String(d))));
  depth.value = String(initial.depth || 2);
  const sims = h('input', { type: 'number', min: 10, max: 20000, step: 10, value: initial.simulations || 300 });
  const cutoff = h('input', { type: 'number', min: 0, max: 500, value: initial.playout_limit || 0 });
  const expl = h('input', { type: 'number', min: 0, max: 5, step: 'any', value: initial.exploration || 1.41 });
  const ordering = h('input', { type: 'checkbox', checked: initial.move_ordering !== false });
  const depthRow = h('label', {}, 'Depth limit (decision plies) ', depth);
  const orderRow = h('label', { class: 'check' }, ordering, 'Move ordering (static evaluation)');
  const simRow = h('label', {}, 'Simulations ', sims);
  const cutRow = h('label', {}, 'Playout cutoff (turns, 0 = play to the end) ', cutoff);
  const explRow = h('label', {}, 'Exploration constant C ', expl);
  const el = h('div', { class: 'agent-form' }, h('label', {}, 'Algorithm ', sel), depthRow, orderRow, simRow, cutRow, explRow);
  function sync() {
    const a = sel.value;
    const emm = a.startsWith('expectiminimax');
    depthRow.classList.toggle('hidden', !emm);
    orderRow.classList.toggle('hidden', a !== 'expectiminimax_pruned');
    [simRow, cutRow, explRow].forEach(r => r.classList.toggle('hidden', a !== 'mcts'));
  }
  [sel, depth].forEach(x => x.addEventListener('change', sync));
  sync();
  return {
    el,
    get() {
      const a = sel.value;
      if (a === 'expectiminimax') return { algorithm: a, depth: +depth.value };
      if (a === 'expectiminimax_pruned') return { algorithm: a, depth: +depth.value, move_ordering: ordering.checked };
      if (a === 'mcts') return { algorithm: a, simulations: +sims.value, playout_limit: +cutoff.value, exploration: +expl.value };
      return { algorithm: 'random' };
    },
  };
}
