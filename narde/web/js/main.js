import { $, $$ } from './util.js';
import { PlayView } from './play.js';
import { CompareView } from './compare.js';
import { ArenaView } from './arena.js';
import { BenchmarkView } from './benchmark.js';
import { renderLearn } from './learn.js';

const randomSeed = () => 1 + Math.floor(Math.random() * 99999);
for (const id of ['#cmp-seed', '#cmp-mseed', '#arena-seed']) $(id).value = randomSeed();

const play = new PlayView();
const compare = new CompareView();
new ArenaView();
new BenchmarkView();
renderLearn($('#learn-content'));

function showTab(name) {
  $$('.tab').forEach(t => t.classList.toggle('active', t.dataset.tab === name));
  $$('.tabpanel').forEach(p => p.classList.toggle('active', p.id === `tab-${name}`));
  if (name === 'compare') compare.init();
  if (name === 'play' && !play.game && !play.dialogShown) { play.dialogShown = true; play.openDialog(); }
  history.replaceState(null, '', `#${name}`);
}
$$('.tab').forEach(t => t.addEventListener('click', () => showTab(t.dataset.tab)));

$$('.subtabs').forEach(group => {
  group.querySelectorAll('.subtab').forEach(btn => btn.addEventListener('click', () => {
    group.querySelectorAll('.subtab').forEach(b => b.classList.toggle('active', b === btn));
    const panelRoot = group.parentElement;
    panelRoot.querySelectorAll('.subpanel').forEach(p => p.classList.toggle('active', p.dataset.sub === btn.dataset.sub));
  }));
});

const initial = location.hash.replace('#', '');
play.render();
showTab(['play', 'compare', 'arena', 'benchmark', 'learn'].includes(initial) ? initial : 'play');
