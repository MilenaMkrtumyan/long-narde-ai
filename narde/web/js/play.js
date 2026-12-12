import { h, $, api, waitJob, toast, fmt, ProgressBar, agentForm, specLabel } from './util.js';
import { BoardView, diceSvg } from './board.js';
import { analysisPanel } from './analysis.js';

const NAMES = ['White', 'Black'];

export const RULES_HTML = `
<p class="small muted">Long Narde (long nardy) — the classical Eastern variant. Short rules for following the game:</p>
<ul class="rules-list">
  <li><span class="rule-tag">Setup</span>Each side has 15 checkers, all starting on its <b>head</b>: White on point 1 (top right), Black on point 13 (bottom left, diagonally opposite).</li>
  <li><span class="rule-tag">Direction</span>Both sides move <b>anticlockwise</b>. White: along the top from 1 to 12, then along the bottom from 13 to 24. Black: along the bottom 13→24, then along the top 1→12.</li>
  <li><span class="rule-tag">Blocking</span>There is <b>no hitting</b>. A point holding even <b>one</b> opposing checker is closed to you.</li>
  <li><span class="rule-tag">Dice</span>Each number is a separate move (one checker may play both if the intermediate point is open). <b>Doubles are played four times.</b></li>
  <li><span class="rule-tag">Head rule</span>Only <b>one checker may leave the head per turn</b>. Exception: on a player's <b>first turn</b>, a roll of <b>6-6, 4-4 or 3-3</b> lets two checkers leave (one checker alone could not play the roll because the opponent's head blocks it).</li>
  <li><span class="rule-tag">6-block</span>You may not build <b>six consecutive points</b> unless at least one opposing checker is already <b>past</b> (in front of) that block. Checked after every single checker move.</li>
  <li><span class="rule-tag">Must play</span>Play both dice (all four for doubles) whenever possible. If only one die can be played, you must play the <b>larger</b> one if you can. If nothing is playable, the turn passes.</li>
  <li><span class="rule-tag">Bearing off</span>Allowed once all 15 checkers are in the home (White 19–24, Black 7–12). A die bears off from the matching point; a higher die bears off from the rearmost occupied home point.</li>
  <li><span class="rule-tag">Winning</span>First to bear off all 15 wins: <b>oyn</b> = 1 point; <b>mars</b> = 2 points if the loser has not borne off any checker.</li>
</ul>
<p class="small muted">How to play: press <b>Roll dice</b>, click a highlighted point (yellow) to pick a checker, then a green point (or the green tray to bear off). Every die you can legally play must be played; then press <b>Confirm move</b>.</p>`;

export class PlayView {
  constructor() {
    this.game = null;
    this.autoplay = true;
    this.lastArrows = null;
    this.preview = null;
    this.jobId = null;
    this.running = false;
    this.board = new BoardView($('#play-board'), {
      interactive: true,
      onPoint: abs => this.clickPoint(abs),
      onTray: player => this.clickTray(player),
    });
    this.progress = new ProgressBar($('#play-progress'));
    $('#play-rules').innerHTML = RULES_HTML;
    $('#btn-roll').addEventListener('click', () => this.roll());
    $('#btn-ai').addEventListener('click', () => this.aiMove());
    $('#btn-undo').addEventListener('click', () => this.post('undo'));
    $('#btn-reset').addEventListener('click', () => this.post('reset_turn'));
    $('#btn-confirm').addEventListener('click', () => this.confirm());
    $('#btn-hint').addEventListener('click', () => this.hint());
    $('#btn-new').addEventListener('click', () => this.openDialog());
    $('#btn-cancel-ai').addEventListener('click', () => this.jobId && api(`/api/job/${this.jobId}/cancel`, {}));
    this.setupDialog();
  }

  setupDialog() {
    const make = (container, def) => {
      let kind = def.kind;
      const form = agentForm(def.spec || { algorithm: 'expectiminimax_pruned', depth: 2 });
      const bHuman = h('button', { type: 'button' }, 'Human');
      const bAi = h('button', { type: 'button' }, 'AI');
      const seg = h('div', { class: 'seg' }, bHuman, bAi);
      const sync = () => {
        bHuman.classList.toggle('active', kind === 'human');
        bAi.classList.toggle('active', kind === 'ai');
        form.el.classList.toggle('hidden', kind !== 'ai');
      };
      bHuman.addEventListener('click', () => { kind = 'human'; sync(); });
      bAi.addEventListener('click', () => { kind = 'ai'; sync(); });
      container.replaceChildren(seg, form.el);
      sync();
      return () => (kind === 'human' ? { kind } : { kind, spec: form.get() });
    };
    this.getWhite = make($('#new-white'), { kind: 'human' });
    this.getBlack = make($('#new-black'), { kind: 'ai', spec: { algorithm: 'expectiminimax_pruned', depth: 2 } });
    $('#dlg-new').addEventListener('close', () => {
      if ($('#dlg-new').returnValue === 'ok') this.newGame();
    });
  }

  openDialog() { $('#dlg-new').showModal(); }

  async newGame() {
    const seedVal = $('#new-seed').value;
    this.autoplay = $('#new-autoplay').checked;
    this.lastArrows = null;
    this.preview = null;
    this.running = false;
    $('#play-analysis').replaceChildren(h('p', { class: 'muted' }, 'AI decisions will appear here.'));
    try {
      this.game = await api('/api/game/new', { white: this.getWhite(), black: this.getBlack(), seed: seedVal === '' ? null : +seedVal });
      this.board.selected = null;
      this.render();
      this.maybeAuto();
    } catch (e) { toast(e.message, true); }
  }

  async post(action, body = {}) {
    if (!this.game) return;
    try {
      this.game = await api(`/api/game/${this.game.id}/${action}`, body);
      this.board.selected = null;
      this.render();
    } catch (e) { toast(e.message, true); }
  }

  async roll() {
    await this.post('roll');
    if (this.game && this.game.current_kind === 'human' && this.game.legal_steps.length === 0) {
      toast('No legal move with this roll — press Confirm to pass the turn.');
    }
  }

  async confirm() {
    const steps = this.game?.steps_played || [];
    const player = this.game?.state.to_move;
    await this.post('confirm');
    this.lastArrows = { steps, player };
    this.render();
    this.maybeAuto();
  }

  clickPoint(abs) {
    const g = this.game;
    if (!g || g.current_kind !== 'human' || !g.dice) return;
    this.preview = null;
    const steps = g.legal_steps;
    if (this.board.selected !== null) {
      const st = steps.find(x => x.src === this.board.selected && x.dst === abs);
      if (st) { this.post('step', st); return; }
    }
    if (steps.some(x => x.src === abs)) this.board.selected = (this.board.selected === abs ? null : abs);
    else this.board.selected = null;
    this.render();
  }

  clickTray(player) {
    const g = this.game;
    if (!g || player !== g.state.to_move || this.board.selected === null) return;
    const st = g.legal_steps.find(x => x.src === this.board.selected && x.dst === null);
    if (st) this.post('step', st);
  }

  async aiMove() {
    const g = this.game;
    if (!g || g.terminal || g.current_kind !== 'ai' || this.running) return;
    this.running = true;
    this.render();
    try {
      if (!g.dice) {
        this.game = await api(`/api/game/${g.id}/roll`, {});
        this.render();
        await new Promise(r => setTimeout(r, 450));
      }
      const { job } = await api(`/api/game/${g.id}/ai`, {});
      this.jobId = job;
      const who = NAMES[this.game.state.to_move];
      this.progress.show(`${who} (${this.game.players[this.game.state.to_move].label}) is thinking…`);
      const res = await waitJob(job, j => this.progress.set(j.progress, `${who} is thinking… ${j.message || ''}`));
      this.progress.hide();
      this.lastArrows = { steps: res.move.steps, player: res.player };
      this.showAnalysis(res);
      this.game = await api(`/api/game/${g.id}`);
    } catch (e) {
      this.progress.hide();
      toast(e.message === 'cancelled' ? 'AI search cancelled' : e.message, e.message !== 'cancelled');
      this.autoplayPaused = true;
      this.game = await api(`/api/game/${g.id}`);
    } finally {
      this.running = false;
      this.jobId = null;
      this.render();
    }
    this.maybeAuto();
  }

  maybeAuto() {
    const g = this.game;
    if (!g || g.terminal || !this.autoplay || this.autoplayPaused) { this.autoplayPaused = false; return; }
    if (g.current_kind === 'ai' && !this.running) {
      const bothAi = g.players.every(p => p.kind === 'ai');
      setTimeout(() => this.aiMove(), bothAi ? 900 : 350);
    }
  }

  async hint() {
    const g = this.game;
    if (!g || g.terminal) return;
    if (!g.dice) { toast('Roll the dice first, then ask for a hint.'); return; }
    if (this.running) return;
    const opp = g.players.find(p => p.kind === 'ai');
    const spec = opp ? opp.spec : { algorithm: 'expectiminimax_pruned', depth: 2 };
    this.running = true;
    this.render();
    try {
      const { job } = await api('/api/analyze', { state: g.state, dice: g.dice, spec });
      this.jobId = job;
      this.progress.show('Analysing your position…');
      const res = await waitJob(job, j => this.progress.set(j.progress, `Analysing… ${j.message || ''}`));
      this.progress.hide();
      this.showAnalysis(res, `Hint for ${NAMES[res.player]} · ${res.name}${g.steps_played.length ? ' (for the whole turn, from its start)' : ''}`);
      this.preview = { board: res.position.board, off: res.position.off, steps: res.move.steps, label: res.move.label, player: res.player };
    } catch (e) {
      this.progress.hide();
      toast(e.message, true);
    } finally { this.running = false; this.jobId = null; this.render(); }
  }

  showAnalysis(res, title) {
    const panel = analysisPanel(res, {
      title,
      onPreview: (steps, label) => {
        this.preview = { board: res.position.board, off: res.position.off, steps, label, player: res.player };
        this.render();
      },
    });
    $('#play-analysis').replaceChildren(panel);
    document.querySelector('.subtab[data-sub="analysis"]').click();
  }

  render() {
    const g = this.game;
    const humanTurn = g && !g.terminal && g.current_kind === 'human';
    const rolled = g && !!g.dice;
    $('#btn-roll').disabled = !g || g.terminal || rolled || !humanTurn || this.running;
    $('#btn-ai').disabled = !g || g.terminal || g.current_kind !== 'ai' || this.running;
    $('#btn-undo').disabled = !humanTurn || !rolled || !g.steps_played.length;
    $('#btn-reset').disabled = !humanTurn || !rolled || !g.steps_played.length;
    $('#btn-confirm').disabled = !humanTurn || !g.can_confirm;
    $('#btn-hint').disabled = !humanTurn || !rolled || this.running;
    if (!g) {
      this.board.render({ board: new Array(24).fill(0).map((_, i) => i === 0 ? 15 : i === 12 ? -15 : 0), off: [0, 0] });
      return;
    }

    let arrows = [];
    let board = g.display_board, off = g.display_off;
    if (this.preview) {
      board = this.preview.board; off = this.preview.off;
      arrows = [{ steps: this.preview.steps, color: '#7a5aa6', player: this.preview.player, dashed: true }];
    } else if (this.lastArrows && !(humanTurn && g.steps_played.length)) {
      arrows = [{ steps: this.lastArrows.steps, color: '#2f5d8a', player: this.lastArrows.player }];
    }
    if (humanTurn && g.steps_played.length && !this.preview) arrows.push({ steps: g.steps_played, color: '#2e7d4f', player: g.state.to_move });
    this.board.render({
      board, off, toMove: g.state.to_move,
      legalSteps: humanTurn && !this.preview ? g.legal_steps : [], arrows,
    });

    $('#play-players').replaceChildren(...[0, 1].map(p => h('div', { class: 'player-pill' + (g.state.to_move === p && !g.terminal ? ' active' : '') },
      h('span', { class: `chip ${p ? 'black' : 'white'}` }), h('b', {}, NAMES[p]), g.players[p].label,
      h('span', { class: 'pip' }, `pips ${g.pips[p]} · off ${g.state.off[p]}`))));

    const diceEl = $('#play-dice');
    diceEl.replaceChildren();
    if (g.dice) {
      const all = g.dice[0] === g.dice[1] ? [g.dice[0], g.dice[0], g.dice[0], g.dice[0]] : [...g.dice];
      const remaining = [...g.remaining_dice];
      for (const d of all) {
        const i = remaining.indexOf(d);
        if (i >= 0) remaining.splice(i, 1);
        diceEl.append(diceSvg(d, i < 0));
      }
      diceEl.append(h('span', { class: 'dice-label' }, g.dice[0] === g.dice[1] ? 'Doubles — played four times' : ''));
    } else if (g.opening_roll && g.moves_played === 0 && !g.terminal) {

      const [w, b] = g.opening_roll;
      const ties = g.opening_ties.length ? ` (after ${g.opening_ties.length} tie${g.opening_ties.length > 1 ? 's' : ''}: ${g.opening_ties.map(t => t.join('-')).join(', ')})` : '';
      diceEl.append(h('span', { class: 'dice-label' }, 'Who starts? White'), diceSvg(w, w < b),
        h('span', { class: 'dice-label' }, 'Black'), diceSvg(b, b < w),
        h('span', { class: 'dice-label' }, `→ ${NAMES[w > b ? 0 : 1]} starts${ties}`));
    } else diceEl.append(h('span', { class: 'dice-label' }, g.terminal ? '' : 'Dice not rolled yet'));

    const st = $('#play-status');
    const who = NAMES[g.state.to_move];
    if (this.preview) {
      st.replaceChildren(h('span', {}, `Previewing ${this.preview.label} on the position the AI analysed. `),
        h('button', { class: 'btn tiny', onclick: () => { this.preview = null; this.render(); } }, 'Back to game'));
    } else if (g.terminal) {
      st.replaceChildren(h('span', {}, `🏁 ${NAMES[g.winner]} wins — ${g.win_points === 2 ? 'mars (2 points)' : 'oyn (1 point)'}.`), ' ',
        h('button', { class: 'btn tiny', onclick: () => this.openDialog() }, 'New game'));
    } else if (g.current_kind === 'ai') {
      st.textContent = this.running ? `${who} (AI) is thinking…` : `${who} (AI) to move — ${this.autoplay ? 'moving automatically' : 'press AI move'}.`;
    } else if (!g.dice) {
      st.replaceChildren(`${who} to move — roll the dice.`, g.first_turn ? h('span', { class: 'hint' }, ' (first turn: 6-6, 4-4 or 3-3 allow two checkers off the head)') : '');
    } else if (g.can_confirm) {
      st.replaceChildren(g.steps_played.length ? `${who}: turn complete — confirm or undo.` : `${who}: no legal move with this roll — confirm to pass.`);
    } else {
      st.replaceChildren(`${who}: play ${g.dice_to_use - g.steps_played.length} more die/dice.`,
        h('span', { class: 'hint' }, ` ${g.legal_turn_count} distinct legal turns with this roll.`));
    }

    const lm = $('#play-legal');
    lm.replaceChildren();
    if (humanTurn && g.dice && g.legal_steps.length && !this.preview) {
      lm.append(h('span', { class: 'muted' }, 'Legal next steps:'));
      for (const stp of g.legal_steps) {
        lm.append(h('span', { class: 'move-chip', title: `die ${stp.die}`, onclick: () => this.post('step', stp) },
          `${stp.src + 1}→${stp.dst === null ? 'off' : stp.dst + 1} (${stp.die})`));
      }
    }
    this.renderLog();
    this.renderPosition();
  }

  renderLog() {
    const g = this.game;
    const items = g.history.slice().reverse().map(e => {
      if (e.kind === 'info') return h('li', { class: 'info' }, e.text);
      return h('li', {},
        h('span', { class: 'num' }, `#${e.turn_number}`),
        h('span', {}, h('span', { class: `chip ${e.player ? 'black' : 'white'}` }), ' ',
          h('b', {}, e.dice ? `${e.dice[0]}-${e.dice[1]} ` : ''), h('span', { class: 'mono' }, e.move),
          h('div', { class: 'muted small' }, e.by)),
        h('span', { class: 'muted small' }, e.time_ms !== undefined ? `${fmt.ms(e.time_ms)} · ${fmt.int(e.work)} ${e.by.startsWith('MCTS') ? 'sims' : 'nodes'}` : ''));
    });
    $('#play-log').replaceChildren(h('ul', { class: 'log' }, items));
  }

  renderPosition() {
    const g = this.game;
    const f = g.features;
    const me = NAMES[g.state.to_move], op = NAMES[1 - g.state.to_move];
    const row = (k, a, b, note) => h('tr', {}, h('td', {}, k), h('td', { class: 'num' }, a), h('td', { class: 'num' }, b), h('td', { class: 'muted small' }, note));
    $('#play-position').replaceChildren(
      h('p', { class: 'small' }, `Evaluation-function features from the point of view of the side to move (${me}). The evaluation is a weighted sum of these features squashed into [−1, +1] ≈ 2·P(win) − 1.`),
      h('table', { class: 'data' },
        h('thead', {}, h('tr', {}, h('th', {}, 'Feature'), h('th', { class: 'num' }, me), h('th', { class: 'num' }, op), h('th', {}, 'Why it matters'))),
        h('tbody', {},
          row('Pip count', f.my_pips, f.opp_pips, 'pips left to travel; lower is better (the race)'),
          row('Borne off', f.my_off, f.opp_off, 'progress toward winning'),
          row('In home', f.my_home, f.opp_home, 'ready to bear off'),
          row('On head', f.my_head, f.opp_head, 'only one can leave per turn: a liability'),
          row('Block score', f.my_blocks, f.opp_blocks, 'Σ length² of runs of ≥2 points in front of enemy checkers'))),
      h('div', { class: 'stats-grid' },
        h('div', { class: 'stat' }, h('div', { class: 'k' }, `Static value for ${me}`), h('div', { class: 'v' }, fmt.val(f.value))),
        h('div', { class: 'stat' }, h('div', { class: 'k' }, '≈ win probability'), h('div', { class: 'v' }, fmt.pct(f.win_probability)))),
      h('p', { class: 'small muted' }, 'Players: ', specLabel(g.players[0].spec) || 'Human', ' (White) vs ', specLabel(g.players[1].spec) || 'Human', ' (Black).'));
  }
}
