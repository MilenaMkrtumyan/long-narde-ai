import { h, s, fmt, algoBadge } from './util.js';

export function valueColor(v) {
  if (v === null || v === undefined) return '#b8b2a7';
  const t = Math.max(-1, Math.min(1, v));
  if (t >= 0) return `hsl(210, ${35 + 30 * t}%, ${62 - 22 * t}%)`;
  return `hsl(5, ${35 - 30 * t}%, ${62 + 22 * t}%)`;
}

function stat(k, v, sub) {
  return h('div', { class: 'stat' }, h('div', { class: 'k' }, k), h('div', { class: 'v' }, v), sub ? h('div', { class: 's' }, sub) : null);
}

export function statsCards(res) {
  const st = res.stats;
  const a = res.config.algorithm;
  const cards = [stat('Decision time', fmt.ms(res.time_ms))];
  if (a.startsWith('expectiminimax')) {
    cards.push(
      stat('Nodes explored', fmt.int(st.nodes), `${fmt.int(st.nodes_per_second)} / s`),
      stat('Chance nodes', fmt.int(st.chance_nodes)),
      stat('MAX / MIN nodes', `${fmt.int(st.max_nodes)} / ${fmt.int(st.min_nodes)}`),
      stat('Leaves evaluated', fmt.int(st.leaf_nodes), `${fmt.int(st.terminal_nodes)} terminal`),
      stat('Avg branching', fmt.num(st.avg_branching, 1), 'legal turns / decision'),
      stat('Depth limit', String(st.depth), 'decision plies'),
      stat('Legal moves', fmt.int(st.legal_turns)),
    );
    if (res.config.pruning) {
      cards.push(
        stat('α-β cut-offs', fmt.int(st.decision_cutoffs), `${fmt.int(st.pruned_moves)} moves skipped`),
        stat('Star1 cut-offs', fmt.int(st.chance_cutoffs), `${fmt.int(st.pruned_rolls)} rolls skipped`),
        stat('Ordering evals', fmt.int(st.ordering_evaluations), 'extra cost of ordering'),
      );
    }
  } else if (a === 'mcts') {
    cards.push(
      stat('Simulations', fmt.int(st.simulations), `${fmt.int(st.simulations_per_second)} / s`),
      stat('Tree nodes', fmt.int(st.tree_nodes)),
      stat('Max tree depth', fmt.int(st.max_tree_depth), 'decision levels'),
      stat('Avg playout', fmt.num(st.avg_playout_plies, 1), 'turns'),
      stat('Moves tried', `${fmt.int(st.root_children_expanded)} / ${fmt.int(st.legal_turns)}`),
      stat('Exploration C', fmt.num(st.exploration, 2)),
      stat('Cut-off playouts', fmt.int(st.cutoff_playouts), st.playout_limit ? `limit ${st.playout_limit} turns` : 'full games'),
    );
  } else {
    cards.push(stat('Legal moves', fmt.int(st.legal_turns)));
  }
  return h('div', { class: 'stats-grid' }, cards);
}

export function candidateTable(res, { onPreview, limit = 60 } = {}) {
  const a = res.config.algorithm;
  const isMcts = a === 'mcts';
  const cands = res.candidates.slice(0, limit);
  const maxNodes = Math.max(1, ...cands.map(c => (isMcts ? c.visits : c.nodes) || 0));
  const head = isMcts
    ? h('tr', {}, h('th', {}, '#'), h('th', {}, 'Move'), h('th', {}, 'Simulations'), h('th', {}, 'Est. win rate'))
    : h('tr', {}, h('th', {}, '#'), h('th', {}, 'Move'), h('th', { class: 'num' }, 'Expectiminimax value'), h('th', { class: 'num' }, '≈ win'), h('th', {}, 'Nodes in subtree'));
  const rows = cands.map((c, i) => {
    const tr = h('tr', { class: (c.chosen ? 'chosen ' : '') + (onPreview ? 'clickable' : ''), title: onPreview ? 'Show this move on the board' : '' });
    if (onPreview) tr.addEventListener('click', () => onPreview(c));
    if (isMcts) {
      const w = c.visits ? (c.visits / maxNodes) * 90 : 0;
      tr.append(
        h('td', {}, String(i + 1)), h('td', { class: 'mono' }, c.label + (c.chosen ? '  ✓' : '')),
        h('td', {}, h('span', { class: 'minibar purple', style: { width: `${w}px` } }), fmt.int(c.visits)),
        h('td', {}, c.win_probability === null ? h('span', { class: 'muted' }, 'not tried') : fmt.pct(c.win_probability)));
    } else if (a === 'random') {
      tr.append(h('td', {}, String(i + 1)), h('td', { class: 'mono' }, c.label + (c.chosen ? '  ✓' : '')), h('td', {}, '—'), h('td', {}, '—'), h('td', {}, '—'));
    } else {
      const upper = c.bound === 'upper';
      const w = c.nodes ? (c.nodes / maxNodes) * 90 : 0;
      tr.append(
        h('td', {}, String(i + 1)), h('td', { class: 'mono' }, c.label + (c.chosen ? '  ✓' : '')),
        h('td', { class: 'num' }, upper ? h('span', { class: 'bound', title: 'Upper bound: pruned, exact value never computed' }, '≤ ') : null, fmt.val(c.value)),
        h('td', { class: 'num' }, (upper ? '≤ ' : '') + fmt.pct(c.win_probability)),
        h('td', {}, h('span', { class: 'minibar', style: { width: `${w}px` } }), fmt.int(c.nodes)));
    }
    return tr;
  });
  const more = res.candidates.length > limit ? h('div', { class: 'muted small' }, `… and ${res.candidates.length - limit} more`) : null;
  return h('div', {}, h('div', { class: 'table-wrap' }, h('table', { class: 'data' }, h('thead', {}, head), h('tbody', {}, rows))), more);
}

function shape(type, x, y, r, fill, stroke = '#1f2430', extra = {}) {
  if (type === 'MAX') return s('path', { d: `M${x},${y - r} L${x + r},${y + r * 0.8} L${x - r},${y + r * 0.8} Z`, fill, stroke, 'stroke-width': 1.5, class: 'shape', ...extra });
  if (type === 'MIN') return s('path', { d: `M${x},${y + r} L${x + r},${y - r * 0.8} L${x - r},${y - r * 0.8} Z`, fill, stroke, 'stroke-width': 1.5, class: 'shape', ...extra });
  if (type === 'CHANCE') return s('circle', { cx: x, cy: y, r: r * 0.9, fill, stroke, 'stroke-width': 1.5, class: 'shape', ...extra });
  return s('rect', { x: x - r * 0.8, y: y - r * 0.8, width: r * 1.6, height: r * 1.6, rx: 3, fill, stroke, 'stroke-width': 1.5, class: 'shape', ...extra });
}

function legend(items) {
  return h('div', { class: 'tree-legend' }, items.map(([type, label, fill]) => {
    const svg = s('svg', { width: 18, height: 18, viewBox: '0 0 18 18' });
    svg.append(shape(type, 9, 9, 7, fill || '#fff'));
    return h('span', {}, svg, label);
  }));
}

function centerScroll(box) {
  if (box.dataset.scrolled) return;
  requestAnimationFrame(() => {
    if (box.scrollWidth > box.clientWidth) { box.scrollLeft = (box.scrollWidth - box.clientWidth) / 2; box.dataset.scrolled = '1'; }
  });
}

export function openTreeDialog(title, build) {
  const dlg = h('dialog', { style: { maxWidth: '1500px', width: '96vw' } });
  const close = h('button', { class: 'btn', onclick: () => { dlg.close(); dlg.remove(); } }, 'Close');
  dlg.append(h('div', { class: 'dlg' }, h('div', { class: 'btn-row', style: { justifyContent: 'space-between' } }, h('h2', {}, title), close),
    build(Math.max(900, Math.min(1400, window.innerWidth - 120)))));
  dlg.addEventListener('close', () => dlg.remove());
  document.body.append(dlg);
  dlg.showModal();
}

function short(label, n = 18) { return label.length > n ? label.slice(0, n - 1) + '…' : label; }

function textEl(x, y, str, cls = 'tree-text', anchor = 'middle', extra = {}) {
  return s('text', { x, y, class: cls, 'text-anchor': anchor, ...extra }, str);
}

export function emmTreeView(res, opts = {}) {
  const tree = res.tree;
  const wrap = h('div', {});
  if (!tree) return wrap;
  const state = { move: null, roll: null };
  const kids = [...tree.children].sort((a, b) => (b.chosen - a.chosen) || ((b.bound === 'exact') - (a.bound === 'exact')) || (b.value - a.value));
  const shown = kids.slice(0, 8);
  state.move = shown[0];
  if (state.move && state.move.rolls) state.roll = state.move.rolls[0];
  const box = h('div', { class: 'tree-box' });
  const caption = h('div', { class: 'muted small' });
  const draw = () => {
    const W = opts.width || 900, H = tree.depth > 1 ? 470 : 200;
    const svg = s('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}` });
    const rootX = W / 2, rootY = 34;
    svg.append(shape('MAX', rootX, rootY, 16, valueColor(tree.value)));
    svg.append(textEl(rootX + 26, rootY + 2, `root (MAX) · dice ${tree.dice.join('-')} · value ${fmt.val(tree.value)}`, 'tree-text', 'start'));

    const y1 = 120;
    const n = shown.length + (kids.length > shown.length ? 1 : 0);
    const step1 = W / (n + 1);
    shown.forEach((c, i) => {
      const x = step1 * (i + 1);
      const sel = state.move === c;
      svg.append(s('line', { x1: rootX, y1: rootY + 14, x2: x, y2: y1 - 16, stroke: c.chosen ? '#2e7d4f' : '#c9c1b2', 'stroke-width': c.chosen ? 3 : 1.5 }));
      const g = s('g', { class: 'tree-node' });
      const type = tree.depth > 1 ? 'CHANCE' : 'LEAF';
      g.append(shape(type, x, y1, 15, valueColor(c.value), sel ? '#f5a524' : '#1f2430', { 'stroke-width': sel ? 3.5 : 1.5 }));
      g.append(textEl(x, y1 + 30, short(c.label), 'tree-text'));
      g.append(textEl(x, y1 + 43, (c.bound === 'upper' ? '≤ ' : '') + fmt.val(c.value), 'tree-sub'));
      g.append(textEl(x, y1 + 55, `${fmt.int(c.nodes)} nodes`, 'tree-sub'));
      g.append(s('title', {}, `${c.label}\nvalue ${c.bound === 'upper' ? '≤ ' : ''}${fmt.val(c.value)}\n${c.nodes} nodes in subtree`));
      g.addEventListener('click', () => { state.move = c; state.roll = c.rolls ? c.rolls[0] : null; draw(); if (opts.onPreview) opts.onPreview(c); });
      svg.append(g);
    });
    if (kids.length > shown.length) {
      const x = step1 * n;
      svg.append(textEl(x, y1 + 4, `+${kids.length - shown.length} more`, 'tree-sub'));
    }
    let cap = '';

    if (state.move && state.move.rolls) {
      const rolls = state.move.rolls;
      const y2 = 260;
      const mx = step1 * (shown.indexOf(state.move) + 1);
      const step2 = W / (rolls.length + 1);
      rolls.forEach((r, i) => {
        const x = step2 * (i + 1);
        const pruned = r.status === 'pruned';
        svg.append(s('line', { x1: mx, y1: y1 + 60, x2: x, y2: y2 - 14, stroke: pruned ? '#e2ddd3' : '#c9c1b2', 'stroke-width': 1, 'stroke-dasharray': pruned ? '3 3' : null }));
        const g = s('g', { class: 'tree-node' });
        const type = r.node_type || 'MIN';
        const sel = state.roll === r;
        g.append(shape(type, x, y2, 12, pruned ? '#ece8e0' : valueColor(r.value), sel ? '#f5a524' : (pruned ? '#b8b2a7' : '#1f2430'), { 'stroke-width': sel ? 3 : 1.2 }));
        if (pruned) g.append(textEl(x, y2 + 4, '✕', 'tree-sub', 'middle', { fill: '#b4423a' }));
        g.append(textEl(x, y2 + 26, `${r.roll[0]}-${r.roll[1]}`, 'tree-text', 'middle', { 'font-size': 10 }));
        g.append(textEl(x, y2 + 38, pruned ? 'pruned' : ((r.status === 'upper' ? '≤' : r.status === 'lower' ? '≥' : '') + (r.value === null ? '' : r.value.toFixed(2))), 'tree-sub', 'middle', { 'font-size': 9 }));
        g.append(textEl(x, y2 + 49, `p=${(r.probability * 36).toFixed(0)}/36`, 'tree-sub', 'middle', { 'font-size': 8.5 }));
        g.append(s('title', {}, `Opponent rolls ${r.roll.join('-')} (probability ${(r.probability * 36).toFixed(0)}/36)\n${pruned ? 'Not searched: Star1 proved the remaining rolls cannot change the decision.' : `value ${r.value?.toFixed(4)} (${r.status})`}`));
        if (!pruned) g.addEventListener('click', () => { state.roll = r; draw(); });
        svg.append(g);
      });
      const nPruned = rolls.filter(r => r.status === 'pruned').length;
      cap = `Chance node for ${state.move.label}: expected value over the opponent's 21 rolls = Σ P(roll)·value.` +
        (nPruned ? ` ${nPruned} roll(s) were pruned by Star1 (bounded values let the search stop early).` : '');

      if (state.roll && state.roll.replies) {
        const r = state.roll;
        const y3 = 380;
        const rx = step2 * (rolls.indexOf(r) + 1);
        const reps = r.replies;
        const step3 = W / (reps.length + 2);
        reps.forEach((rep, i) => {
          const x = step3 * (i + 1);
          svg.append(s('line', { x1: rx, y1: y2 + 54, x2: x, y2: y3 - 14, stroke: i === 0 ? '#b4423a' : '#c9c1b2', 'stroke-width': i === 0 ? 2.5 : 1 }));
          const type = tree.depth > 2 ? 'CHANCE' : 'LEAF';
          svg.append(shape(type, x, y3, 12, valueColor(rep.value)));
          svg.append(textEl(x, y3 + 27, short(rep.label, 16), 'tree-text', 'middle', { 'font-size': 10 }));
          svg.append(textEl(x, y3 + 40, (rep.bound === 'upper' ? '≤' : rep.bound === 'lower' ? '≥' : '') + fmt.val(rep.value), 'tree-sub'));
        });
        const x = step3 * (reps.length + 1);
        const prunedN = r.replies_total - r.replies_searched;
        svg.append(textEl(x, y3 - 4, `${r.replies_searched}/${r.replies_total} searched`, 'tree-sub'));
        if (prunedN > 0) svg.append(textEl(x, y3 + 10, `${prunedN} pruned (α-β)`, 'tree-sub', 'middle', { fill: '#b4423a' }));
        svg.append(textEl(16, y3 + 62, `${r.node_type === 'MIN' ? 'Opponent (MIN)' : 'MAX'} after roll ${r.roll.join('-')}: ` +
          `${r.node_type === 'MIN' ? 'minimum' : 'maximum'} over its replies (${tree.depth > 2 ? 'chance-node values' : 'evaluation at the depth cut-off'}). Best ${Math.min(6, r.replies.length)} shown.`, 'tree-sub', 'start'));
      }
    } else if (tree.depth === 1) {
      cap = 'Depth 1: each move is scored directly by the evaluation function (greedy one-ply search).';
    }
    caption.textContent = cap;
    box.replaceChildren(svg);
    centerScroll(box);
  };
  draw();
  wrap.append(
    legend([['MAX', 'MAX (AI to move)'], ['MIN', 'MIN (opponent to move)'], ['CHANCE', 'Chance (dice roll)'], ['LEAF', 'Leaf: evaluation at cut-off']]),
    h('div', { class: 'muted small' }, 'Click a move to see its 21 dice outcomes; click an outcome to see the opponent\'s best replies. Colour = value (blue good for the AI, red bad).'),
    box, caption);
  return wrap;
}

export function mctsTreeView(res, opts = {}) {
  const tree = res.tree;
  const wrap = h('div', {});
  if (!tree) return wrap;
  const st = { move: tree.children[0] || null, roll: null };
  if (st.move && st.move.rolls.length) st.roll = st.move.rolls[0];
  const box = h('div', { class: 'tree-box' });
  const toVal = q => (q === null || q === undefined) ? null : 2 * q - 1;
  const maxVisits = Math.max(1, ...tree.children.map(c => c.visits));
  const draw = () => {
    const W = opts.width || 900, H = 450;
    const svg = s('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}` });
    const rx = W / 2, ry = 34;
    svg.append(shape('MAX', rx, ry, 16, valueColor(toVal(tree.win_rate))));
    svg.append(textEl(rx + 26, ry + 2, `root · dice ${tree.dice.join('-')} · ${fmt.int(tree.visits)} simulations`, 'tree-text', 'start'));
    const kids = tree.children;
    const y1 = 125, step1 = W / (kids.length + 1);
    kids.forEach((c, i) => {
      const x = step1 * (i + 1);
      const r = 8 + 14 * Math.sqrt(c.visits / maxVisits);
      svg.append(s('line', { x1: rx, y1: ry + 14, x2: x, y2: y1 - r, stroke: '#c9c1b2', 'stroke-width': 1 + 5 * c.visits / maxVisits }));
      const g = s('g', { class: 'tree-node' });
      const sel = st.move === c;
      g.append(shape('CHANCE', x, y1, r, valueColor(toVal(c.win_rate)), sel ? '#f5a524' : '#1f2430', { 'stroke-width': sel ? 3.5 : 1.5 }));
      g.append(textEl(x, y1 + r + 16, short(c.label), 'tree-text'));
      g.append(textEl(x, y1 + r + 29, `${fmt.int(c.visits)} sims · ${fmt.pct(c.win_rate, 0)}`, 'tree-sub'));
      g.addEventListener('click', () => { st.move = c; st.roll = c.rolls[0] || null; draw(); if (opts.onPreview) opts.onPreview(c); });
      svg.append(g);
    });
    if (tree.children_total > kids.length) svg.append(textEl(W - 50, y1, `${tree.children_total - kids.length} more`, 'tree-sub'));
    if (st.move) {
      const mi = kids.indexOf(st.move);
      const mx = step1 * (mi + 1);
      const rolls = st.move.rolls;
      const y2 = 265, step2 = W / (rolls.length + 2);
      rolls.forEach((dn, i) => {
        const x = step2 * (i + 1);
        svg.append(s('line', { x1: mx, y1: y1 + 40, x2: x, y2: y2 - 14, stroke: '#c9c1b2' }));
        const g = s('g', { class: 'tree-node' });
        const sel = st.roll === dn;
        g.append(shape(dn.node_type, x, y2, 12, valueColor(toVal(dn.win_rate)), sel ? '#f5a524' : '#1f2430', { 'stroke-width': sel ? 3 : 1.2 }));
        g.append(textEl(x, y2 + 26, `roll ${dn.roll.join('-')}`, 'tree-text', 'middle', { 'font-size': 10 }));
        g.append(textEl(x, y2 + 39, `${dn.visits} visits · ${fmt.pct(dn.win_rate, 0)}`, 'tree-sub'));
        g.addEventListener('click', () => { st.roll = dn; draw(); });
        svg.append(g);
      });
      svg.append(textEl(step2 * (rolls.length + 1), y2, `${st.move.rolls_sampled}/21 rolls sampled`, 'tree-sub'));
      if (st.roll) {
        const ri = rolls.indexOf(st.roll);
        const rxx = step2 * (ri + 1);
        const reps = st.roll.children;
        const y3 = 380, step3 = W / (reps.length + 2);
        reps.forEach((c, i) => {
          const x = step3 * (i + 1);
          svg.append(s('line', { x1: rxx, y1: y2 + 44, x2: x, y2: y3 - 14, stroke: '#c9c1b2' }));
          svg.append(shape('CHANCE', x, y3, 11, valueColor(toVal(c.win_rate))));
          svg.append(textEl(x, y3 + 26, short(c.label, 16), 'tree-text', 'middle', { 'font-size': 10 }));
          svg.append(textEl(x, y3 + 39, `${c.visits} visits · ${fmt.pct(c.win_rate, 0)}`, 'tree-sub'));
        });
        if (!reps.length) svg.append(textEl(rxx, y3, 'leaf: playout started here', 'tree-sub'));
        svg.append(textEl(16, y3 + 60, `After roll ${st.roll.roll.join('-')} the ${st.roll.node_type === 'MIN' ? 'opponent' : 'AI'} chooses with UCB1; win rates are always for the AI (root player).`, 'tree-sub', 'start'));
      }
    }
    box.replaceChildren(svg);
    centerScroll(box);
  };
  draw();
  wrap.append(
    legend([['MAX', 'AI decision'], ['MIN', 'Opponent decision'], ['CHANCE', 'Position after a move (dice sampled here)']]),
    h('div', { class: 'muted small' }, 'Node size = number of simulations through it; colour = estimated win rate for the AI. Click a move to see which dice rolls were sampled after it, then a roll to see the replies explored.'),
    box);
  return wrap;
}

export function analysisPanel(res, { onPreview, title } = {}) {
  const a = res.config.algorithm;
  const head = h('div', { class: 'an-head' },
    h('div', {},
      h('div', { class: 'an-title' }, title || `${res.player === 1 ? 'Black' : 'White'} · ${res.name || res.algorithm}`),
      h('div', { class: 'an-move' }, res.move.label),
      algoBadge(res.config)),
    res.win_probability !== null ? h('div', { style: { minWidth: '170px' } },
      h('div', { class: 'an-title' }, a === 'mcts' ? 'Estimated win rate (simulations)' : 'Estimated win probability (evaluation)'),
      h('div', { style: { fontSize: '20px', fontWeight: 700 } }, fmt.pct(res.win_probability)),
      h('div', { class: 'winbar' }, h('div', { style: { width: `${(res.win_probability * 100).toFixed(1)}%` } }))) : null);
  const parts = [head, statsCards(res)];
  if (res.notes && res.notes.length) parts.push(h('ul', { class: 'notes' }, res.notes.map(n => h('li', {}, n))));
  parts.push(h('h4', {}, a === 'mcts' ? 'Candidate moves — simulations and win rate' : 'Candidate moves — values and work'));
  parts.push(candidateTable(res, { onPreview: onPreview ? (c) => onPreview(c.steps, c.label) : null }));
  if (a.startsWith('expectiminimax')) {
    parts.push(h('div', { class: 'btn-row', style: { justifyContent: 'space-between', marginTop: '10px' } }, h('h4', { style: { margin: 0 } }, 'Search tree (first levels)'),
      h('button', { class: 'btn tiny', onclick: () => openTreeDialog(`Expectiminimax search tree — ${res.move.label}`, w => emmTreeView(res, { width: w })) }, '⤢ Enlarge')));
    parts.push(emmTreeView(res, { onPreview: onPreview ? (c) => { const cand = res.candidates.find(x => x.label === c.label); if (cand) onPreview(cand.steps, cand.label); } : null }));
  } else if (a === 'mcts') {
    parts.push(h('div', { class: 'btn-row', style: { justifyContent: 'space-between', marginTop: '10px' } }, h('h4', { style: { margin: 0 } }, 'Search tree (most visited branches)'),
      h('button', { class: 'btn tiny', onclick: () => openTreeDialog(`MCTS search tree — ${res.move.label}`, w => mctsTreeView(res, { width: w })) }, '⤢ Enlarge')));
    parts.push(mctsTreeView(res, { onPreview: onPreview ? (c) => { const cand = res.candidates.find(x => x.label === c.label); if (cand) onPreview(cand.steps, cand.label); } : null }));
  }
  parts.push(explainBox(a));
  return h('div', {}, parts);
}

export function explainBox(algo) {
  const txt = {
    expectiminimax: 'Expectiminimax explores every legal move, then every one of the 21 dice rolls (weighted by probability: 1/36 for doubles, 2/36 otherwise), then every opponent reply, down to the depth limit, where positions are scored by the evaluation function. MAX picks the move with the highest expected value.',
    expectiminimax_pruned: 'Same values as plain expectiminimax, less work. Alpha-beta cuts off moves at MAX/MIN nodes once they are proven worse than an alternative; at chance nodes Star1 uses the fact that every value lies in [−1, +1] to bound the average and stop early. Moves marked ≤ were proven inferior without computing their exact value.',
    mcts: 'MCTS repeatedly selects a path with UCB1 (balancing good and rarely-tried moves), samples dice at chance nodes, adds one node, plays a random game to the end and backs the result up. The move with the most simulations is played; its win rate is an estimate whose precision grows with the number of simulations.',
    random: 'Baseline agent: plays a uniformly random legal move.',
  }[algo];
  return h('div', { class: 'card', style: { marginTop: '12px', background: '#faf8f4' } }, h('b', {}, 'How this algorithm decides. '), txt);
}
