import { RULES_HTML } from './play.js';

const SECTIONS = [
  ['rules', 'Rules of Long Narde', `
    ${RULES_HTML}
    <h4>Interpretations chosen where sources differ</h4>
    <ul class="rules-list">
      <li><b>First-turn head exception</b> applies to <i>each</i> player's first turn, only for 6-6, 4-4 and 3-3 (the only rolls a single head checker cannot play fully). It is mandatory whenever it lets more dice be played (maximal-usage rule).</li>
      <li><b>Six-block rule</b> is checked after every single checker move (a block may not even exist temporarily during a turn). "In front" means an opposing checker stands further along the <i>opponent's</i> path than the block's last point; blocks that wrap from point 24 to point 1 count because the opponent's path continues there.</li>
      <li><b>Bearing off with a higher number</b> is allowed only from the rearmost occupied home point (no own checker further from the exit). Moving inside home instead of bearing off is allowed.</li>
      <li><b>Starting player</b>: each side rolls one die, the higher starts (ties re-rolled) and then rolls both dice afresh.</li>
      <li>The optional tournament "last-roll draw" and informal koks/home-mars scores are not used.</li>
    </ul>`],
  ['emm', 'Expectiminimax', `
    <p>Long Narde is a <b>stochastic, two-player, zero-sum game with perfect information</b>. AIMA (§5.5) extends minimax with <b>chance nodes</b> for the dice:</p>
    <div class="formula">EXPECTIMINIMAX(s) =
  UTILITY(s, MAX)                         if s is terminal
  EVAL(s)                                 if the depth limit is reached
  max over moves a of EXPECTIMINIMAX(RESULT(s, a))     if MAX is to move
  min over moves a of EXPECTIMINIMAX(RESULT(s, a))     if MIN is to move
  Σ over rolls r of P(r) · EXPECTIMINIMAX(RESULT(s, r))  at a chance node</div>
    <p>There are <b>21 distinct rolls</b>: the 6 doubles have probability 1/36, the 15 other rolls 2/36 (two orders). A <i>move</i> here is a complete turn (all dice), de-duplicated by resulting position. The depth limit counts decision plies: depth 1 = our move only (greedy), depth 2 = our move + every opponent roll and reply, depth 3 = + our next roll and reply.</p>
    <p>Complexity: O(b<sup>m</sup>·n<sup>m</sup>) with b legal turns per position (≈ 10–60 in Long Narde, hundreds for some doubles), n = 21 rolls and m decision plies. Depth 3 already means millions of positions in the worst case, which is why the depth limit and a good evaluation function matter.</p>`],
  ['prune', 'Pruning (corrected methodology)', `
    <div class="correction"><b>Correction to the research proposal.</b> The proposal describes classical alpha-beta and claims the best case O(b<sub>chance</sub><sup>d/2</sup>·b<sub>decision</sub><sup>d/2</sup>). That is not correct for expectiminimax: a chance node's value is a probability-weighted <i>average</i>, so one bad outcome does not bound it, and plain alpha-beta cannot cut at chance nodes. Chance nodes can only be pruned if the values are <b>bounded</b> (AIMA §5.5), and even then the √b best case of deterministic alpha-beta is not achievable because most of the 21 outcomes still have to be examined.</div>
    <p>We implement <b>Star1</b> (Ballard, 1983), the standard correct method:</p>
    <ul class="rules-list">
      <li><b>MAX/MIN nodes</b>: ordinary alpha-beta with a window (α, β), children ordered best-first by the static evaluation so cut-offs happen early.</li>
      <li><b>Chance nodes</b>: every value lies in [L, U] = [−1, +1] (the evaluation is a squashed win probability). After outcomes 1…i with probabilities p<sub>j</sub> and values v<sub>j</sub>, the node's value is known to lie in<div class="formula">[ Σ p_j v_j + P_rest · L ,  Σ p_j v_j + P_rest · U ]</div>If the upper bound ≤ α or the lower bound ≥ β the remaining rolls are pruned. Child i is searched with the window that would trigger such a cut:<div class="formula">α_i = (α − Σ_{j&lt;i} p_j v_j − P_{&gt;i} · U) / p_i
β_i = (β − Σ_{j&lt;i} p_j v_j − P_{&gt;i} · L) / p_i     (clipped to [L, U])</div></li>
      <li>Rolls are visited in decreasing probability order so the bounds tighten quickly.</li>
    </ul>
    <p><b>Guarantee:</b> the root value is identical to plain expectiminimax (the automated tests check this on many positions; the AI-vs-AI mode re-checks it on every position). Root moves that were cut off are shown as upper bounds “≤ v”: they were proven no better than the chosen move without computing their exact value.</p>
    <p><b>Pruning efficiency</b> = (nodes without pruning − nodes with pruning) / nodes without pruning × 100, measured on the same positions at the same depth. Depth 1 cannot prune (all children are leaves that must be evaluated); savings grow with depth.</p>`],
  ['mcts', 'Monte Carlo Tree Search', `
    <p>MCTS (AIMA §5.4, Fig. 5.11) grows an asymmetric tree by repeating four phases:</p>
    <ol class="rules-list">
      <li><b>Selection</b> — from the root, pick children by UCB1:<div class="formula">UCB1(n) = U(n)/N(n) + C · sqrt( ln N(parent) / N(n) )      (C = √2 by default)</div>The first term exploits moves that won often, the second explores rarely tried ones. Opponent nodes use 1 − U/N.</li>
      <li><b>Expansion</b> — add one new child (an untried move, or a newly sampled roll).</li>
      <li><b>Simulation</b> — play random legal moves to the end of the game (or for a fixed number of turns, then score with the evaluation function — AIMA's “early playout termination”).</li>
      <li><b>Back-propagation</b> — add the result (1 = win, 0 = loss for the AI) to every node on the path.</li>
    </ol>
    <p><b>Dice:</b> after every move the tree has a chance node; during selection the roll is <i>sampled</i> with its true probability, so visit counts follow the dice distribution. The move finally played is the one with the <b>most simulations</b> (the robust child). Its win rate is an estimate with standard error ≈ √(p(1−p)/N).</p>
    <p><b>Trade-offs:</b> MCTS needs no depth limit and no evaluation function, and it handles huge branching factors; but random playouts are a noisy, weak model of real play, so many simulations are needed and results vary with the seed.</p>`],
  ['eval', 'Evaluation function', `
    <p>Because expectiminimax averages values, AIMA requires the evaluation to be a <b>positive linear transformation of the probability of winning</b>, not just order-preserving. We compute a linear score and squash it with tanh, so EVAL ≈ 2·P(win) − 1 ∈ (−1, 1) and terminal positions are exactly ±1 (which also provides the bounds Star1 needs).</p>
    <table class="data"><thead><tr><th>Feature</th><th>Meaning</th><th>Weight</th></tr></thead><tbody>
      <tr><td>Race</td><td>(opponent pips − own pips ± 4 tempo) / (0.08·total pips + 8): a lead matters more as the game gets shorter</td><td>1.0</td></tr>
      <tr><td>Borne off</td><td>own − opponent checkers borne off</td><td>0.08</td></tr>
      <tr><td>Home</td><td>own − opponent checkers in the home quadrant</td><td>0.02</td></tr>
      <tr><td>Head</td><td>opponent − own checkers still on the head (only one may leave per turn)</td><td>0.035</td></tr>
      <tr><td>Blocks</td><td>Σ length² of runs of ≥ 2 consecutive own points standing in front of opponent checkers, minus the same for the opponent</td><td>0.045</td></tr>
      <tr><td>Spread</td><td>distinct points occupied outside home (flexibility)</td><td>0.015</td></tr>
    </tbody></table>
    <p class="small muted">Positional terms (head, blocks, spread) are switched off once contact is over and the game is a pure race.</p>`],
  ['metrics', 'Metrics & fair comparison', `
    <ul class="rules-list">
      <li><b>Win rate</b> (AI vs AI): wins / games with a 95% Wilson confidence interval. Games come in pairs with the same dice sequence and swapped colours, so neither agent gets the first move or the better dice more often.</li>
      <li><b>Speed (ms)</b>: wall-clock time from receiving the board and roll to returning a move. Searches of the same kind never run concurrently.</li>
      <li><b>Work</b>: hardware-independent — search nodes (MAX + MIN + chance + leaf) for expectiminimax, simulations for MCTS. Each is reported in its own unit.</li>
      <li><b>Pruning efficiency</b>: on identical positions and the same depth limit, with a check that both variants return the same value.</li>
      <li><b>Decision loss</b> (benchmark): how much worse the chosen move is than the best move according to an exact plain expectiminimax reference search.</li>
      <li><b>Shared test instances</b>: a seeded suite of opening, middlegame and endgame positions (default 12 each = 36) created by self-play, each with a fixed roll.</li>
    </ul>
    <p class="small muted">Every number in this application comes from an actual run of the algorithms in your browser session; nothing is precomputed or simulated.</p>`],
  ['corrections', 'Corrections to the proposal', `
    <div class="correction"><b>Alpha-beta at chance nodes.</b> Corrected to Star1 with bounded evaluation (see “Pruning”). The claimed O(b<sup>d/2</sup>) best case does not apply to chance nodes.</div>
    <div class="correction"><b>“Long Nardi (Backgammon)”.</b> Long Narde is a relative of backgammon but a different game: no hitting, a single checker blocks a point, both sides move in the same direction from diagonally opposite heads, with the head and six-block rules.</div>
    <div class="correction"><b>21 dice outcomes are not equally likely.</b> Doubles have probability 1/36, other rolls 2/36; expectiminimax weights them accordingly.</div>
    <div class="correction"><b>Three algorithms are compared, not two.</b> Plain expectiminimax, expectiminimax with pruning (same decisions, less work) and MCTS can all be chosen as opponents, compared side by side and played against each other.</div>
    <div class="correction"><b>“Number of situations”</b> for MCTS work means the number of <i>simulations</i> (playouts).</div>`],
];

export function renderLearn(container) {
  const nav = document.createElement('nav');
  const art = document.createElement('article');
  for (const [id, title, html] of SECTIONS) {
    const a = document.createElement('a');
    a.href = '#learn-' + id;
    a.textContent = title;
    a.addEventListener('click', e => { e.preventDefault(); document.getElementById('learn-' + id).scrollIntoView({ behavior: 'smooth' }); });
    nav.append(a);
    const card = document.createElement('div');
    card.className = 'card';
    card.id = 'learn-' + id;
    card.innerHTML = `<h2>${title}</h2>${html}`;
    art.append(card);
  }
  container.replaceChildren(nav, art);
}
