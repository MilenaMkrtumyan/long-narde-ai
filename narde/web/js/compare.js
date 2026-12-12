import { h, $, api, waitJob, toast, fmt, ProgressBar, ALGO_COLORS, algoBadge } from './util.js';
import { BoardView } from './board.js';
import { analysisPanel, candidateTable } from './analysis.js';

const DEFAULTS = [
  { key: 'expectiminimax', name: 'Expectiminimax', checked: true, params: { depth: 2 } },
  { key: 'expectiminimax_pruned', name: 'Expectiminimax + pruning (α-β + Star1)', checked: true, params: { depth: 2 } },
  { key: 'mcts', name: 'Monte Carlo Tree Search', checked: true, params: { simulations: 300, playout_limit: 0 } },
];

export function algoChooser(container, defaults = DEFAULTS) {
  const rows = defaults.map(d => {
    const cb = h('input', { type: 'checkbox', checked: d.checked });
    const inputs = {};
    const params = h('div', { class: 'params' });
    if ('depth' in d.params) {
      inputs.depth = h('select', {}, ...[1, 2, 3, 4].map(x => h('option', { value: x }, String(x))));
      inputs.depth.value = String(d.params.depth);
      params.append(h('label', {}, 'depth ', inputs.depth));
    }
    if ('simulations' in d.params) {
      inputs.simulations = h('input', { type: 'number', min: 10, max: 20000, step: 10, value: d.params.simulations });
      inputs.playout_limit = h('input', { type: 'number', min: 0, max: 500, value: d.params.playout_limit });
      params.append(h('label', {}, 'simulations ', inputs.simulations), h('label', {}, 'playout cutoff ', inputs.playout_limit));
    }
    const row = h('div', { class: 'algo-row' }, cb, h('div', {}, h('div', { class: 'algo-name' }, h('span', { class: 'swatch', style: { background: ALGO_COLORS[d.key], display: 'inline-block', width: '10px', height: '10px', borderRadius: '2px', marginRight: '6px' } }), d.name), params));
    return { d, cb, inputs, row };
  });
  container.replaceChildren(...rows.map(r => r.row));
  return () => rows.filter(r => r.cb.checked).map(r => {
    const spec = { algorithm: r.d.key };
    for (const [k, el] of Object.entries(r.inputs)) spec[k] = +el.value;
    return spec;
  });
}

export class CompareView {
  constructor() {
    this.board = new BoardView($('#cmp-board'));
    this.position = null;
    this.result = null;
    this.progress = new ProgressBar($('#cmp-progress'));
    this.getSpecs = algoChooser($('#cmp-algos'));
    for (const id of ['#cmp-d1', '#cmp-d2']) {
      const sel = $(id);
      for (let i = 1; i <= 6; i++) sel.append(h('option', { value: i }, String(i)));
      sel.addEventListener('change', () => { if (this.position) { this.position.dice = [+$('#cmp-d1').value, +$('#cmp-d2').value]; this.renderBoard(); } });
    }
    $('#cmp-random').addEventListener('click', () => this.randomPosition());
    $('#cmp-roll').addEventListener('click', () => {
      $('#cmp-d1').value = 1 + Math.floor(Math.random() * 6);
      $('#cmp-d2').value = 1 + Math.floor(Math.random() * 6);
      $('#cmp-d1').dispatchEvent(new Event('change'));
    });
    $('#cmp-run').addEventListener('click', () => this.run());
    $('#cmp-cancel').addEventListener('click', () => this.jobId && api(`/api/job/${this.jobId}/cancel`, {}));
  }

  async init() { if (!this.position) await this.randomPosition(); }

  async randomPosition() {
    try {
      const pos = await api('/api/position/random', { phase: $('#cmp-phase').value, seed: +$('#cmp-seed').value });
      this.position = pos;
      $('#cmp-d1').value = pos.dice[0];
      $('#cmp-d2').value = pos.dice[1];
      this.result = null;
      $('#cmp-results').replaceChildren();
      $('#cmp-explain').classList.add('hidden');
      $('#cmp-detail').replaceChildren();
      $('#cmp-pruning').replaceChildren();
      this.renderBoard();
      $('#cmp-seed').value = +$('#cmp-seed').value + 1;
    } catch (e) { toast(e.message, true); }
  }

  renderBoard(highlight = null) {
    const p = this.position;
    const arrows = [];
    if (this.result) {
      this.result.results.forEach((r, i) => {
        if (highlight !== null && highlight !== i) return;
        arrows.push({ steps: r.move.steps, color: ALGO_COLORS[r.config.algorithm], player: p.state.to_move, dashed: i > 0 && highlight === null });
      });
    }
    this.board.render({ board: p.state.board, off: p.state.off, toMove: p.state.to_move, arrows });
    const who = p.state.to_move === 0 ? 'White' : 'Black';
    $('#cmp-info').textContent = `${who} to play ${p.dice[0]}-${p.dice[1]} · pips W ${p.pips[0]} / B ${p.pips[1]} · ${p.phase}`;
  }

  async run() {
    const specs = this.getSpecs();
    if (specs.length < 2) { toast('Select at least two algorithms.', true); return; }
    const p = this.position;
    $('#cmp-run').disabled = true;
    try {
      const { job } = await api('/api/compare', { state: p.state, dice: p.dice, specs, seed: +$('#cmp-mseed').value });
      this.jobId = job;
      this.progress.show('Running…');
      this.result = await waitJob(job, j => this.progress.set(j.progress, j.message));
      this.progress.hide();
      this.renderResults();
    } catch (e) {
      this.progress.hide();
      toast(e.message, e.message !== 'cancelled');
    } finally { $('#cmp-run').disabled = false; this.jobId = null; }
  }

  renderResults() {
    const r = this.result;
    this.renderBoard();
    const best = {
      time: Math.min(...r.results.map(x => x.time_ms)),
    };
    const cards = r.results.map((res, i) => {
      const color = ALGO_COLORS[res.config.algorithm];
      const isMcts = res.config.algorithm === 'mcts';
      const top = { ...res, candidates: res.candidates.slice(0, 5) };
      const card = h('div', { class: 'card cmp-card' },
        h('h3', {}, h('span', { class: 'swatch', style: { background: color } }), res.name),
        algoBadge(res.config),
        h('div', { class: 'big-move' }, res.move.label),
        h('div', { class: 'stats-grid' },
          h('div', { class: 'stat' }, h('div', { class: 'k' }, isMcts ? 'Est. win rate' : 'Expected value'), h('div', { class: 'v' }, isMcts ? fmt.pct(res.win_probability) : fmt.val(res.value)), h('div', { class: 's' }, isMcts ? 'from simulations' : `≈ ${fmt.pct(res.win_probability)} win`)),
          h('div', { class: 'stat' }, h('div', { class: 'k' }, 'Time'), h('div', { class: 'v', style: { color: res.time_ms === best.time ? '#2e7d4f' : '' } }, fmt.ms(res.time_ms))),
          h('div', { class: 'stat' }, h('div', { class: 'k' }, isMcts ? 'Simulations' : 'Nodes'), h('div', { class: 'v' }, fmt.int(res.work))),
          h('div', { class: 'stat' }, h('div', { class: 'k' }, 'Legal moves'), h('div', { class: 'v' }, fmt.int(res.stats.legal_turns)))),
        h('h4', {}, 'Top candidates'),
        candidateTable(top, { limit: 5 }),
        h('div', { class: 'btn-row', style: { marginTop: '8px' } },
          h('button', { class: 'btn tiny', onclick: () => this.renderBoard(i) }, 'Show only this move'),
          h('button', { class: 'btn tiny', onclick: () => this.renderBoard() }, 'Show all'),
          h('button', { class: 'btn tiny', onclick: () => this.detail(i) }, 'Full analysis ↓')));
      return card;
    });
    $('#cmp-results').replaceChildren(...cards);
    const ex = $('#cmp-explain');
    ex.classList.remove('hidden');
    const moves = new Set(r.results.map(x => x.move.label));
    ex.replaceChildren(h('h3', {}, moves.size === 1 ? 'All algorithms agree' : 'Why the choices differ'),
      h('div', { class: 'explain' }, r.explanations.map(t => h('p', {}, t))),
      h('p', { class: 'muted small' }, 'Arrows on the board: solid = first algorithm, dashed = others, colours match the cards. Values are from the point of view of the side to move.'));
    const pe = r.pruning_efficiency;
    $('#cmp-pruning').replaceChildren(pe ? h('div', { class: 'eff-box' },
      h('div', {}, 'Pruning efficiency (same position, depth ', String(pe.depth), ')'),
      h('div', { class: 'big' }, fmt.pct100(pe.efficiency_percent)),
      h('div', { class: 'small' }, `(${fmt.int(pe.nodes_plain)} − ${fmt.int(pe.nodes_pruned)}) / ${fmt.int(pe.nodes_plain)} × 100 · time ${fmt.ms(pe.time_plain_ms)} → ${fmt.ms(pe.time_pruned_ms)}`),
      h('div', { class: 'small' }, pe.same_value ? '✓ Both searches returned exactly the same root value.' : '✗ Root values differ!'),
      pe.nodes_plain === pe.nodes_pruned ? h('div', { class: 'eff-note small' },
        h('b', {}, 'Note on timing: '),
        'nothing was pruned here, so both algorithms searched exactly the same nodes and really cost the same. ',
        'Any time difference is measurement noise: Expectiminimax runs first and pays a small warm-up cost ',
        '(memory allocation, caches), and background load on the machine makes any single timing vary by about ±10–20%. ',
        'Compare the node counts, which are exact.') : null) : '');
    this.detail(0);
  }

  detail(i) {
    const res = this.result.results[i];
    $('#cmp-detail').replaceChildren(h('div', { class: 'card' }, h('h3', {}, `Full analysis — ${res.name}`),
      analysisPanel(res, { title: res.name, onPreview: (steps) => {
        this.board.render({ board: this.position.state.board, off: this.position.state.off, toMove: this.position.state.to_move, arrows: [{ steps, color: ALGO_COLORS[res.config.algorithm], player: this.position.state.to_move }] });
        $('#cmp-board').scrollIntoView({ behavior: 'smooth', block: 'center' });
      } })));
  }
}
