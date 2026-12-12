import { h, $, api, waitJob, toast, fmt, ProgressBar, agentForm, ALGO_COLORS } from './util.js';
import { barChart, winRateChart } from './charts.js';

export class ArenaView {
  constructor() {
    this.a = agentForm({ algorithm: 'expectiminimax', depth: 2 });
    this.b = agentForm({ algorithm: 'expectiminimax_pruned', depth: 2 });
    $('#arena-a').append(this.a.el);
    $('#arena-b').append(this.b.el);
    this.progress = new ProgressBar($('#arena-progress'));
    $('#arena-run').addEventListener('click', () => this.run());
    $('#arena-cancel').addEventListener('click', () => this.jobId && api(`/api/job/${this.jobId}/cancel`, {}));
    const upd = () => this.estimate();
    ['change', 'input'].forEach(ev => [$('#arena-a'), $('#arena-b'), $('#arena-games'), $('#arena-pruning')].forEach(el => el.addEventListener(ev, upd)));
    this.estimate();
  }

  estimate() {
    const per = spec => {
      if (spec.algorithm === 'random') return 0.0001;
      if (spec.algorithm === 'mcts') return spec.simulations / 120 * (spec.playout_limit ? Math.min(1, spec.playout_limit / 60) : 1);
      return { 1: 0.001, 2: 0.25, 3: 4, 4: 90 }[spec.depth] * (spec.algorithm === 'expectiminimax' ? 1.5 : 1);
    };
    const a = this.a.get(), b = this.b.get();
    const games = +$('#arena-games').value || 1;
    let perMove = (per(a) + per(b)) / 2;
    if ($('#arena-pruning').checked) for (const sp of [a, b]) if (sp.algorithm?.startsWith('expectiminimax') && sp.depth >= 2) perMove += per({ ...sp, algorithm: sp.algorithm === 'expectiminimax' ? 'expectiminimax_pruned' : 'expectiminimax' }) / 2;
    const secs = perMove * 90 * games;
    $('#arena-estimate').textContent = `Rough duration estimate: ${secs < 60 ? Math.ceil(secs) + ' s' : (secs / 60).toFixed(1) + ' min'} (≈90 turns per game).`;
  }

  async run() {
    const body = { a: this.a.get(), b: this.b.get(), games: +$('#arena-games').value, seed: +$('#arena-seed').value, measure_pruning: $('#arena-pruning').checked };
    $('#arena-run').disabled = true;
    $('#arena-results').replaceChildren();
    try {
      const { job } = await api('/api/arena', body);
      this.jobId = job;
      this.progress.show('Starting…');
      const live = h('div', { class: 'card', style: { marginTop: '12px' } });
      $('#arena-results').append(live);
      const res = await waitJob(job, j => {
        this.progress.set(j.progress, j.message);
        const recs = (j.partial && j.partial.records) || [];
        if (recs.length) {
          const aw = recs.filter(r => r.winner_is === 'A').length;
          live.replaceChildren(h('b', {}, `Live: ${recs.length} game(s) finished — A ${aw} : ${recs.length - aw} B`), this.gameTable(recs));
        }
      }, 400);
      this.progress.hide();
      this.render(res);
    } catch (e) {
      this.progress.hide();
      toast(e.message, e.message !== 'cancelled');
    } finally { $('#arena-run').disabled = false; this.jobId = null; }
  }

  gameTable(recs) {
    return h('div', { class: 'table-wrap' }, h('table', { class: 'data' },
      h('thead', {}, h('tr', {}, ...['Game', 'Pair', 'White (moves first)', 'Black', 'Winner', 'Points', 'Turns', 'Off W/B'].map(t => h('th', {}, t)))),
      h('tbody', {}, recs.map(r => h('tr', {},
        h('td', {}, r.game), h('td', {}, r.pair), h('td', {}, r.white), h('td', {}, r.black),
        h('td', { class: r.winner_is === 'A' ? 'win-a' : 'win-b' }, r.winner_is ? `${r.winner_is} (${r.winner === 0 ? 'White' : 'Black'})` : '—'),
        h('td', {}, r.points === 2 ? '2 (mars)' : r.points), h('td', {}, r.plies), h('td', {}, `${r.off[0]}/${r.off[1]}`))))));
  }

  render(res) {
    const [A, B] = res.agents;
    const colors = ['#2f5d8a', '#7a5aa6'];
    const metricRow = (k, fa, fb) => h('tr', {}, h('td', {}, k), h('td', { class: 'num' }, fa), h('td', { class: 'num' }, fb));
    const unit = sp => sp.algorithm === 'mcts' ? 'simulations' : sp.algorithm === 'random' ? '—' : 'nodes';
    const table = h('table', { class: 'data' },
      h('thead', {}, h('tr', {}, h('th', {}, 'Metric'), h('th', { class: 'num' }, 'A: ' + A.name), h('th', { class: 'num' }, 'B: ' + B.name))),
      h('tbody', {},
        metricRow('Wins / games', `${A.wins} / ${res.games}`, `${B.wins} / ${res.games}`),
        metricRow('Win rate (95% CI)', `${fmt.pct(A.win_rate)} (${fmt.pct(A.win_rate_ci95[0], 0)}–${fmt.pct(A.win_rate_ci95[1], 0)})`, `${fmt.pct(B.win_rate)} (${fmt.pct(B.win_rate_ci95[0], 0)}–${fmt.pct(B.win_rate_ci95[1], 0)})`),
        metricRow('Points (mars = 2)', `${A.points} (${A.mars_wins} mars)`, `${B.points} (${B.mars_wins} mars)`),
        metricRow('Moves decided', fmt.int(A.moves), fmt.int(B.moves)),
        metricRow('Time per move: mean', fmt.ms(A.time_ms.mean), fmt.ms(B.time_ms.mean)),
        metricRow('Time per move: min / max', `${fmt.ms(A.time_ms.min)} / ${fmt.ms(A.time_ms.max)}`, `${fmt.ms(B.time_ms.min)} / ${fmt.ms(B.time_ms.max)}`),
        metricRow('Work per move: mean', `${fmt.int(A.work.mean)} ${unit(A.spec)}`, `${fmt.int(B.work.mean)} ${unit(B.spec)}`),
        metricRow('Work per move: max', fmt.int(A.work.max), fmt.int(B.work.max))));
    const cards = [
      h('div', { class: 'card' }, h('h3', {}, 'Win rate'), winRateChart(res.agents, colors),
        h('p', { class: 'small muted' }, `${res.games} games, ${Math.ceil(res.games / 2)} pair(s) with identical dice and swapped colours. A confidence interval that contains 50% means the difference is not statistically significant at this sample size.`)),
      h('div', { class: 'card' }, h('h3', {}, 'Metrics'), table,
        h('p', { class: 'small muted' }, `Game length: mean ${fmt.num(res.game_length.mean, 1)} turns (min ${res.game_length.min}, max ${res.game_length.max}).`)),
    ];
    const pruneCards = res.agents.filter(a => a.pruning).map((a, i) => {
      const p = a.pruning;
      return h('div', { class: 'card' }, h('h3', {}, `Pruning efficiency — positions faced by ${a.name}`),
        h('div', { class: 'eff-box' }, h('div', { class: 'big' }, fmt.pct100(p.efficiency_percent)),
          h('div', { class: 'small' }, `(${fmt.int(p.nodes_plain)} − ${fmt.int(p.nodes_pruned)}) / ${fmt.int(p.nodes_plain)} × 100 over ${p.positions} identical positions`),
          h('div', { class: 'small' }, `Total search time: ${fmt.ms(p.time_plain_ms)} without pruning → ${fmt.ms(p.time_pruned_ms)} with pruning`),
          h('div', { class: 'small' }, p.value_mismatches === 0 ? '✓ Same root value on every position (pruning never changed the answer).' : `✗ ${p.value_mismatches} value mismatches!`)),
        barChart({ categories: ['Nodes'], series: [{ name: 'without pruning', color: ALGO_COLORS.expectiminimax, values: [p.nodes_plain] }, { name: 'with pruning', color: ALGO_COLORS.expectiminimax_pruned, values: [p.nodes_pruned] }], yLabel: 'nodes', format: v => fmt.int(v), height: 200 }));
    });
    const timeChart = h('div', { class: 'card' }, h('h3', {}, 'Speed per move'),
      barChart({ categories: ['mean', 'max'], series: res.agents.map((a, i) => ({ name: a.name, color: colors[i], values: [a.time_ms.mean, a.time_ms.max] })), yLabel: 'ms', format: v => fmt.ms(v), log: true }));
    $('#arena-results').replaceChildren(
      h('div', { class: 'results-grid' }, ...cards, timeChart, ...pruneCards),
      h('div', { class: 'card', style: { marginTop: '14px' } }, h('h3', {}, 'Fairness controls'), h('ul', { class: 'notes' }, res.controls.map(c => h('li', {}, c)))),
      h('div', { class: 'card', style: { marginTop: '14px' } }, h('h3', {}, 'Games'), this.gameTable(res.records),
        h('p', { class: 'small muted' }, 'Results are also saved as JSON in the project\'s results/ folder.')));
  }
}
