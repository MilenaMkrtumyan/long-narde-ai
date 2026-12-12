import { h, $, api, waitJob, toast, fmt, ProgressBar, ALGO_COLORS } from './util.js';
import { barChart } from './charts.js';
import { algoChooser } from './compare.js';

const PHASES = ['opening', 'middlegame', 'endgame'];
const PALETTE = ['#2f5d8a', '#2e7d4f', '#7a5aa6', '#b7791f', '#b4423a', '#4b5563'];

export class BenchmarkView {
  constructor() {
    this.getSpecs = algoChooser($('#bench-algos'), [
      { key: 'expectiminimax', name: 'Expectiminimax', checked: true, params: { depth: 2 } },
      { key: 'expectiminimax_pruned', name: 'Expectiminimax + pruning', checked: true, params: { depth: 2 } },
      { key: 'mcts', name: 'Monte Carlo Tree Search', checked: true, params: { simulations: 300, playout_limit: 0 } },
    ]);
    this.progress = new ProgressBar($('#bench-progress'));
    $('#bench-run').addEventListener('click', () => this.run());
    $('#bench-cancel').addEventListener('click', () => this.jobId && api(`/api/job/${this.jobId}/cancel`, {}));
  }

  async run() {
    const specs = this.getSpecs();
    if (!specs.length) { toast('Select at least one algorithm.', true); return; }
    $('#bench-run').disabled = true;
    try {
      const { job } = await api('/api/benchmark', { specs, per_phase: +$('#bench-per').value, seed: +$('#bench-seed').value, reference_depth: +$('#bench-ref').value });
      this.jobId = job;
      this.progress.show('Building test suite…');
      const res = await waitJob(job, j => this.progress.set(j.progress, j.message), 500);
      this.progress.hide();
      this.render(res);
    } catch (e) {
      this.progress.hide();
      toast(e.message, e.message !== 'cancelled');
    } finally { $('#bench-run').disabled = false; this.jobId = null; }
  }

  render(res) {
    const names = res.algorithms;
    const color = i => ALGO_COLORS[res.specs[i].algorithm] && names.filter((_, j) => res.specs[j].algorithm === res.specs[i].algorithm).length === 1 ? ALGO_COLORS[res.specs[i].algorithm] : PALETTE[i % PALETTE.length];
    const S = res.summary;
    const hasRef = !!res.reference_depth;

    const head = ['Algorithm', 'Mean time', 'Min / max time', 'Mean work', 'Max work'];
    if (hasRef) head.push('Matches reference', 'Mean decision loss');
    const sumTable = h('table', { class: 'data' },
      h('thead', {}, h('tr', {}, head.map(t => h('th', {}, t)))),
      h('tbody', {}, names.map((n, i) => {
        const b = S.by_algorithm[n];
        const unit = res.specs[i].algorithm === 'mcts' ? 'sims' : 'nodes';
        return h('tr', {},
          h('td', {}, h('span', { class: 'swatch', style: { background: color(i), display: 'inline-block', width: '10px', height: '10px', borderRadius: '2px', marginRight: '6px' } }), n),
          h('td', {}, fmt.ms(b.time_ms.mean)), h('td', {}, `${fmt.ms(b.time_ms.min)} / ${fmt.ms(b.time_ms.max)}`),
          h('td', {}, `${fmt.int(b.work.mean)} ${unit}`), h('td', {}, fmt.int(b.work.max)),
          hasRef ? h('td', {}, fmt.pct(b.matches_reference)) : null,
          hasRef ? h('td', {}, b.decision_loss ? fmt.num(b.decision_loss.mean, 4) : '—') : null);
      })));
    const series = (fn) => names.map((n, i) => ({ name: n, color: color(i), values: PHASES.map(p => fn(S.by_phase[p][n])) }));
    const charts = [
      barChart({ title: 'Mean decision time by game phase', categories: PHASES, series: series(b => b.time_ms.mean), yLabel: 'ms', format: v => fmt.ms(v), log: true }),
      barChart({ title: 'Mean work by game phase (nodes or simulations)', categories: PHASES, series: series(b => b.work.mean), yLabel: 'work', format: v => fmt.int(v), log: true }),
    ];
    if (hasRef) {
      charts.push(barChart({ title: `Agreement with the depth-${res.reference_depth} reference`, categories: PHASES, series: series(b => (b.matches_reference ?? 0) * 100), yLabel: '% instances', format: v => v.toFixed(0) + '%' }));
      charts.push(barChart({ title: 'Mean decision loss (lower is better)', categories: PHASES, series: series(b => b.decision_loss ? b.decision_loss.mean : 0), yLabel: 'value units', format: v => v.toFixed(3) }));
    }
    const cards = [h('div', { class: 'card', style: { gridColumn: '1 / -1' } }, h('h3', {}, `Summary over ${res.instances.length} shared instances`), sumTable,
      h('p', { class: 'small muted' }, `Suite seed ${res.base_seed}; ${res.per_phase} instances per phase. Every algorithm saw exactly the same positions and rolls. Work is hardware-independent; time depends on this computer.`))];
    for (const c of charts) cards.push(h('div', { class: 'card' }, c));
    if (S.pruning && S.pruning.all) {
      const p = S.pruning;
      cards.push(h('div', { class: 'card' }, h('h3', {}, 'Pruning efficiency per instance'),
        h('div', { class: 'eff-box' }, h('div', { class: 'big' }, fmt.pct100(p.all.mean)),
          h('div', { class: 'small' }, `mean over ${p.all.n} instances · min ${fmt.pct100(p.all.min)} · max ${fmt.pct100(p.all.max)} · median ${fmt.pct100(p.all.median)}`),
          h('div', { class: 'small' }, `Identical root values on ${p.identical_values}/${p.instances} instances.`)),
        barChart({ categories: PHASES, series: [{ name: 'mean efficiency', color: ALGO_COLORS.expectiminimax_pruned, values: PHASES.map(ph => p[ph] ? p[ph].mean : null) }], yLabel: '%', format: v => v.toFixed(0) + '%', height: 200 })));
    }
    const agr = Object.entries(S.agreement);
    if (agr.length) {
      cards.push(h('div', { class: 'card' }, h('h3', {}, 'Move agreement between algorithms'),
        h('table', { class: 'data' }, h('tbody', {}, agr.map(([k, v]) => h('tr', {}, h('td', {}, k), h('td', { class: 'num' }, `${v.agree}/${v.n}`), h('td', { class: 'num' }, fmt.pct(v.rate)))))),
        h('p', { class: 'small muted' }, 'Plain and pruned expectiminimax at the same depth should agree except where several moves tie exactly.')));
    }

    const rowsByInst = {};
    for (const r of res.rows) (rowsByInst[r.instance] ||= []).push(r);
    const inst = h('table', { class: 'data' },
      h('thead', {}, h('tr', {}, ['Instance', 'Phase', 'Dice', 'Legal', 'Algorithm', 'Move', 'Time', 'Work', hasRef ? 'Loss' : null].filter(Boolean).map(t => h('th', {}, t)))),
      h('tbody', {}, res.rows.map(r => h('tr', {},
        h('td', {}, r.instance), h('td', {}, r.phase), h('td', {}, r.dice), h('td', {}, r.legal_turns), h('td', {}, r.algorithm),
        h('td', { class: 'mono' }, r.move), h('td', {}, fmt.ms(r.time_ms)), h('td', {}, fmt.int(r.work)),
        hasRef ? h('td', {}, r.decision_loss === null || r.decision_loss === undefined ? '—' : r.decision_loss.toFixed(4)) : null))));
    const dl = h('button', { class: 'btn', onclick: () => {
      const blob = new Blob([res.csv], { type: 'text/csv' });
      const a = h('a', { href: URL.createObjectURL(blob), download: `benchmark_seed${res.base_seed}.csv` });
      document.body.append(a); a.click(); a.remove();
    } }, 'Download CSV');
    $('#bench-results').replaceChildren(
      h('div', { class: 'results-grid' }, ...cards),
      h('div', { class: 'card', style: { marginTop: '14px' } }, h('div', { class: 'btn-row', style: { justifyContent: 'space-between' } }, h('h3', {}, 'Per-instance results'), dl),
        h('div', { class: 'table-wrap tall' }, inst),
        h('p', { class: 'small muted' }, 'A JSON and CSV copy is saved in the project\'s results/ folder.')));
  }
}
