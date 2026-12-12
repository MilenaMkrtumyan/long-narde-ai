import { h, s } from './util.js';

export function barChart({ categories, series, title, yLabel = '', format = v => v.toFixed(0), log = false, height = 260 }) {
  const W = 560, H = height, ml = 64, mr = 12, mt = 16, mb = 46;
  const vals = series.flatMap(sr => sr.values).filter(v => v !== null && v !== undefined && isFinite(v));
  let maxV = Math.max(...vals, 0);
  let minV = log ? Math.max(Math.min(...vals.filter(v => v > 0)), 1e-3) : 0;
  if (!isFinite(maxV) || maxV <= 0) maxV = 1;
  if (log) { minV = Math.pow(10, Math.floor(Math.log10(minV))); maxV = Math.pow(10, Math.ceil(Math.log10(maxV))); }
  const y = v => {
    if (log) {
      const lv = Math.log10(Math.max(v, minV));
      return mt + (H - mt - mb) * (1 - (lv - Math.log10(minV)) / (Math.log10(maxV) - Math.log10(minV) || 1));
    }
    return mt + (H - mt - mb) * (1 - v / maxV);
  };
  const svg = s('svg', { viewBox: `0 0 ${W} ${H}` });

  const ticks = [];
  if (log) for (let e = Math.log10(minV); e <= Math.log10(maxV) + 1e-9; e++) ticks.push(Math.pow(10, e));
  else for (let i = 0; i <= 4; i++) ticks.push(maxV * i / 4);
  for (const t of ticks) {
    svg.append(s('line', { x1: ml, x2: W - mr, y1: y(t), y2: y(t), stroke: '#ece6da' }));
    svg.append(s('text', { x: ml - 6, y: y(t) + 4, 'text-anchor': 'end', 'font-size': 10.5, fill: '#6b7280' }, format(t)));
  }
  svg.append(s('text', { x: 12, y: mt + (H - mt - mb) / 2, transform: `rotate(-90 12 ${mt + (H - mt - mb) / 2})`, 'text-anchor': 'middle', 'font-size': 11, fill: '#6b7280' }, yLabel + (log ? ' (log scale)' : '')));
  const groupW = (W - ml - mr) / categories.length;
  const barW = Math.min(36, (groupW - 14) / series.length);
  categories.forEach((cat, ci) => {
    const gx = ml + ci * groupW + (groupW - barW * series.length) / 2;
    series.forEach((sr, si) => {
      const v = sr.values[ci];
      if (v === null || v === undefined || !isFinite(v)) return;
      const x = gx + si * barW;
      const top = y(v);
      const base = log ? y(minV) : y(0);
      const rect = s('rect', { x: x + 1, y: Math.min(top, base), width: barW - 2, height: Math.max(1, Math.abs(base - top)), fill: sr.color, rx: 2 });
      rect.append(s('title', {}, `${sr.name} · ${cat}: ${format(v)}`));
      svg.append(rect);
      if (series.length * categories.length <= 12) {
        svg.append(s('text', { x: x + barW / 2, y: top - 4, 'text-anchor': 'middle', 'font-size': 9.5, fill: '#374151' }, format(v)));
      }
    });
    svg.append(s('text', { x: ml + ci * groupW + groupW / 2, y: H - mb + 16, 'text-anchor': 'middle', 'font-size': 11.5, fill: '#374151' }, cat));
  });
  svg.append(s('line', { x1: ml, x2: W - mr, y1: log ? y(minV) : y(0), y2: log ? y(minV) : y(0), stroke: '#9ca3af' }));
  const legend = h('div', { class: 'legend' }, series.map(sr => h('span', { style: { '--c': sr.color } }, sr.name)));
  return h('div', { class: 'chart' }, title ? h('div', { class: 'chart-title' }, title) : null, svg, legend);
}

export function winRateChart(agents, colors) {
  const W = 560, rowH = 46, H = 30 + rowH * agents.length;
  const ml = 210, mr = 20;
  const x = v => ml + (W - ml - mr) * v;
  const svg = s('svg', { viewBox: `0 0 ${W} ${H}` });
  for (let t = 0; t <= 1.0001; t += 0.25) {
    svg.append(s('line', { x1: x(t), x2: x(t), y1: 10, y2: H - 18, stroke: t === 0.5 ? '#c9c1b2' : '#ece6da', 'stroke-dasharray': t === 0.5 ? '4 3' : null }));
    svg.append(s('text', { x: x(t), y: H - 4, 'text-anchor': 'middle', 'font-size': 10.5, fill: '#6b7280' }, `${t * 100}%`));
  }
  agents.forEach((a, i) => {
    const yy = 18 + i * rowH;
    svg.append(s('text', { x: ml - 8, y: yy + 16, 'text-anchor': 'end', 'font-size': 12, fill: '#1f2430' }, a.name.length > 32 ? a.name.slice(0, 31) + '…' : a.name));
    svg.append(s('rect', { x: ml, y: yy + 4, width: Math.max(1, x(a.win_rate) - ml), height: 18, fill: colors[i], rx: 3 }));
    const [lo, hi] = a.win_rate_ci95;
    if (lo !== null) {
      svg.append(s('line', { x1: x(lo), x2: x(hi), y1: yy + 13, y2: yy + 13, stroke: '#1f2430', 'stroke-width': 1.5 }));
      svg.append(s('line', { x1: x(lo), x2: x(lo), y1: yy + 7, y2: yy + 19, stroke: '#1f2430', 'stroke-width': 1.5 }));
      svg.append(s('line', { x1: x(hi), x2: x(hi), y1: yy + 7, y2: yy + 19, stroke: '#1f2430', 'stroke-width': 1.5 }));
    }
    svg.append(s('text', { x: x(a.win_rate) + 6, y: yy + 36, 'font-size': 11, fill: '#374151' },
      `${(a.win_rate * 100).toFixed(1)}% (${a.wins} wins) · 95% CI ${(lo * 100).toFixed(0)}–${(hi * 100).toFixed(0)}%`));
  });
  return h('div', { class: 'chart' }, svg);
}
