import { s } from './util.js';

const W = 1000, H = 620;
const LEFT = 30, BAR_L = 450, BAR_R = 490, PW = 70;
const TOP = 30, BOTTOM = 590, TRI_H = 235;
const R = 29;
const TRAY_X = 922, TRAY_W = 62;

export function pointGeom(abs) {
  const top = abs <= 11;
  const col = top ? 11 - abs : abs - 12;
  const x0 = col < 6 ? LEFT + col * PW : BAR_R + (col - 6) * PW;
  return { top, col, x0, cx: x0 + PW / 2 };
}

function checkerPos(abs, index, count) {
  const g = pointGeom(abs);
  const spacing = count > 5 ? 44 : 50;
  const off = R + 2 + Math.min(index, 4) * spacing;
  return { x: g.cx, y: g.top ? TOP + off : BOTTOM - off };
}

function trayRect(player) {

  return player === 0 ? { x: TRAY_X, y: 330, w: TRAY_W, h: 260 } : { x: TRAY_X, y: 30, w: TRAY_W, h: 260 };
}

let boardCounter = 0;

export class BoardView {
  constructor(container, { interactive = false, onPoint = null, onTray = null } = {}) {
    this.container = container;

    this.uid = `b${++boardCounter}`;
    this.interactive = interactive;
    this.onPoint = onPoint;
    this.onTray = onTray;
    this.selected = null;
  }

  render(opts) {
    const { board, off, legalSteps = [], arrows = [], toMove = 0 } = opts;
    this.opts = opts;
    const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'Long Narde board' });
    const defs = s('defs', {},
      s('linearGradient', { id: `${this.uid}gw`, x1: 0, y1: 0, x2: 1, y2: 1 },
        s('stop', { offset: '0%', 'stop-color': '#ffffff' }), s('stop', { offset: '100%', 'stop-color': '#ddd6c8' })),
      s('linearGradient', { id: `${this.uid}gb`, x1: 0, y1: 0, x2: 1, y2: 1 },
        s('stop', { offset: '0%', 'stop-color': '#55555c' }), s('stop', { offset: '100%', 'stop-color': '#151518' })),
      ...['#2e7d4f', '#2f5d8a', '#7a5aa6', '#b4423a', '#b7791f'].map(c =>
        s('marker', { id: `${this.uid}arrow${c.slice(1)}`, viewBox: '0 0 10 10', refX: 8, refY: 5, markerWidth: 5, markerHeight: 5, orient: 'auto-start-reverse' },
          s('path', { d: 'M0,0 L10,5 L0,10 z', fill: c }))));
    svg.append(defs);

    svg.append(s('rect', { x: 0, y: 0, width: W, height: H, rx: 18, fill: '#6b4226' }));
    svg.append(s('rect', { x: LEFT - 8, y: TOP - 8, width: BAR_L - LEFT + 16, height: BOTTOM - TOP + 16, rx: 6, fill: '#f3e3c3' }));
    svg.append(s('rect', { x: BAR_R - 8, y: TOP - 8, width: BAR_L - LEFT + 16, height: BOTTOM - TOP + 16, rx: 6, fill: '#f3e3c3' }));
    svg.append(s('rect', { x: BAR_L + 4, y: TOP - 8, width: BAR_R - BAR_L - 8, height: BOTTOM - TOP + 16, rx: 4, fill: '#5a361f' }));

    const srcSet = new Set(legalSteps.map(st => st.src));
    const dstSet = new Set();
    const trayDst = legalSteps.some(st => st.src === this.selected && st.dst === null);
    for (const st of legalSteps) if (st.src === this.selected && st.dst !== null) dstSet.add(st.dst);

    svg.append(s('text', { x: (LEFT + BAR_L) / 2, y: 306, 'text-anchor': 'middle', 'font-size': 13, fill: '#8a6a45', 'font-weight': 600 }, '▲ Black home (7–12)'));
    svg.append(s('text', { x: (BAR_R + BAR_R + 6 * PW) / 2, y: 324, 'text-anchor': 'middle', 'font-size': 13, fill: '#8a6a45', 'font-weight': 600 }, '▼ White home (19–24)'));
    svg.append(s('text', { x: (BAR_R + BAR_R + 6 * PW) / 2, y: 306, 'text-anchor': 'middle', 'font-size': 11.5, fill: '#a58a69' }, 'White head = point 1 (top right) · moves ◀ on top'));
    svg.append(s('text', { x: (LEFT + BAR_L) / 2, y: 324, 'text-anchor': 'middle', 'font-size': 11.5, fill: '#a58a69' }, 'Black head = point 13 (bottom left) · moves ▶ on bottom'));

    for (let abs = 0; abs < 24; abs++) {
      const g = pointGeom(abs);
      const tipY = g.top ? TOP + TRI_H : BOTTOM - TRI_H;
      const baseY = g.top ? TOP : BOTTOM;
      const fill = (g.col % 2 === 0) ? '#8c5a35' : '#d9b98a';
      const tri = `M${g.x0 + 2},${baseY} L${g.x0 + PW - 2},${baseY} L${g.cx},${tipY} Z`;
      const group = s('g', { class: 'pt-hit' });
      group.append(s('path', { d: tri, fill, opacity: 0.95 }));
      if (this.interactive && srcSet.has(abs) && this.selected === null) {
        group.append(s('path', { d: tri, fill: '#f5c542', opacity: 0.35, class: 'glow' }));
        group.setAttribute('class', 'pt-src');
      }
      if (this.selected === abs) {
        group.append(s('path', { d: tri, fill: 'none', stroke: '#f5c542', 'stroke-width': 4 }));
      }
      if (dstSet.has(abs)) {
        group.append(s('path', { d: tri, fill: '#2e7d4f', opacity: 0.45, class: 'glow' }));
        group.setAttribute('class', 'pt-dst');
      }

      group.append(s('text', {
        x: g.cx, y: g.top ? 20 : 609, 'text-anchor': 'middle', 'font-size': 12,
        fill: abs === 0 || abs === 12 ? '#ffd88a' : '#e8d3b3', 'font-weight': abs === 0 || abs === 12 ? 700 : 500,
      }, String(abs + 1)));

      const hit = s('rect', { x: g.x0, y: g.top ? TOP : 310, width: PW, height: 280, fill: 'transparent' });
      group.append(hit);
      if (this.interactive) group.addEventListener('click', () => this.onPoint && this.onPoint(abs));
      svg.append(group);
    }

    for (let abs = 0; abs < 24; abs++) {
      const v = board[abs];
      if (!v) continue;
      const n = Math.abs(v);
      const white = v > 0;
      const shown = Math.min(n, 5);
      for (let i = 0; i < shown; i++) {
        const p = checkerPos(abs, i, n);
        const c = s('g', { 'pointer-events': 'none' });
        c.append(s('circle', { cx: p.x, cy: p.y + 2, r: R, fill: 'rgba(0,0,0,.25)' }));
        c.append(s('circle', { cx: p.x, cy: p.y, r: R, fill: white ? `url(#${this.uid}gw)` : `url(#${this.uid}gb)`, stroke: white ? '#8a8173' : '#000', 'stroke-width': 1.5 }));
        c.append(s('circle', { cx: p.x, cy: p.y, r: R - 8, fill: 'none', stroke: white ? '#cfc6b6' : '#3b3b42', 'stroke-width': 1.5 }));
        if (i === shown - 1 && n > 5) {
          c.append(s('text', { x: p.x, y: p.y + 6, 'text-anchor': 'middle', 'font-size': 18, 'font-weight': 700, fill: white ? '#1f2430' : '#fff' }, String(n)));
        }
        svg.append(c);
      }
    }

    for (const player of [0, 1]) {
      const t = trayRect(player);
      const g = s('g', { class: trayDst && player === toMove ? 'pt-dst' : '' });
      g.append(s('rect', { x: t.x, y: t.y, width: t.w, height: t.h, rx: 6, fill: '#4e2f1a', stroke: '#8a5a35' }));
      const count = off[player];
      for (let i = 0; i < count; i++) {
        const y = player === 0 ? t.y + t.h - 8 - (i + 1) * 15 : t.y + 8 + i * 15;
        g.append(s('rect', { x: t.x + 8, y, width: t.w - 16, height: 12, rx: 3, fill: player === 0 ? '#f4efe4' : '#26262a', stroke: player === 0 ? '#8a8173' : '#000' }));
      }
      g.append(s('text', { x: t.x + t.w / 2, y: player === 0 ? t.y + 18 : t.y + t.h - 8, 'text-anchor': 'middle', 'font-size': 11, fill: '#e8d3b3' },
        `${player === 0 ? 'White' : 'Black'} off: ${count}`));
      if (trayDst && player === toMove) {
        g.append(s('rect', { x: t.x, y: t.y, width: t.w, height: t.h, rx: 6, fill: '#2e7d4f', opacity: 0.45, class: 'glow' }));
      }
      if (this.interactive) g.addEventListener('click', () => this.onTray && this.onTray(player));
      svg.append(g);
    }

    for (const a of arrows) this._arrows(svg, a.steps, a.color || '#2e7d4f', a.player ?? toMove, a.dashed);

    this.container.replaceChildren(svg);
  }

  _arrows(svg, steps, color, player, dashed) {
    for (const st of steps) {
      const a = pointGeom(st.src);
      const y1 = a.top ? TOP + 40 : BOTTOM - 40;
      let x2, y2;
      if (st.dst === null) {
        const t = trayRect(player);
        x2 = t.x + t.w / 2; y2 = t.y + t.h / 2;
      } else {
        const b = pointGeom(st.dst);
        x2 = b.cx; y2 = b.top ? TOP + 40 : BOTTOM - 40;
      }
      const x1 = a.cx;
      const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
      const bend = (a.top && (st.dst === null || pointGeom(st.dst).top)) ? 70 : (!a.top && st.dst !== null && !pointGeom(st.dst).top ? -70 : 0);
      const cx = mx, cy = my + bend;
      svg.append(s('path', {
        d: `M${x1},${y1} Q${cx},${cy} ${x2},${y2}`, fill: 'none', stroke: color, 'stroke-width': 5,
        'stroke-linecap': 'round', opacity: 0.85, 'marker-end': `url(#${this.uid}arrow${color.slice(1)})`,
        'stroke-dasharray': dashed ? '10 8' : null, 'pointer-events': 'none',
      }));
    }
  }
}

export function diceSvg(value, used = false) {
  const pipsAt = {
    1: [[2, 2]], 2: [[1, 1], [3, 3]], 3: [[1, 1], [2, 2], [3, 3]],
    4: [[1, 1], [3, 1], [1, 3], [3, 3]], 5: [[1, 1], [3, 1], [2, 2], [1, 3], [3, 3]],
    6: [[1, 1], [3, 1], [1, 2], [3, 2], [1, 3], [3, 3]],
  };
  const svg = s('svg', { viewBox: '0 0 48 48', class: 'die' + (used ? ' used' : '') });
  svg.append(s('rect', { x: 2, y: 2, width: 44, height: 44, rx: 9 }));
  for (const [cx, cy] of pipsAt[value]) svg.append(s('circle', { cx: cx * 12, cy: cy * 12, r: 4.4 }));
  return svg;
}
