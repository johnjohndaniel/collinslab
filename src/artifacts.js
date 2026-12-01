// Artifacts directory: every claude.ai artifact found in John's transcripts, as folder › month › title.
// Data: /api/artifacts (tools/status.py). Links open claude.ai in a new tab.
import { el, ago, getJSON } from './common.js';

const tree = document.getElementById('tree');
const q = document.getElementById('q');
let items = [];
const opened = new Set();

const label = (f) => (f === '~' ? '~ (home)' : f === 'other' ? 'unknown folder' : f);
const month = (iso) => (iso ? iso.slice(0, 7) : 'undated');
const day = (iso) => (iso ? new Date(iso).toLocaleDateString([], { day: 'numeric', month: 'short' }) : '');
const g = (t) => el('span', { className: 'g', textContent: t, ariaHidden: 'true' });

function render() {
  const term = q.value.trim().toLowerCase();
  const hits = items.filter((a) => !term || (a.title || '').toLowerCase().includes(term) || a.folder.toLowerCase().includes(term));
  const folders = new Map();
  for (const a of hits) {
    if (!folders.has(a.folder)) folders.set(a.folder, []);
    folders.get(a.folder).push(a);
  }
  const order = [...folders.entries()].sort((x, y) => (y[1][0].last || '').localeCompare(x[1][0].last || ''));
  const out = [];
  order.forEach(([f, list], fi) => {
    const lastF = fi === order.length - 1;
    const det = el('details', { className: 'dir', open: !!term || opened.has(f) });
    det.addEventListener('toggle', () => { det.open ? opened.add(f) : opened.delete(f); });
    det.append(el('summary', {}, g(lastF ? '└─ ' : '├─ '), el('span', { className: 'dn', textContent: `${label(f)}/` }),
      el('span', { className: 'dim cnt', textContent: `${list.length} · latest ${day(list[0].last)}` })));
    const months = new Map();
    for (const a of list) { const m = month(a.last); if (!months.has(m)) months.set(m, []); months.get(m).push(a); }
    const ms = [...months.entries()];
    ms.forEach(([m, arr], mi) => {
      const lastM = mi === ms.length - 1;
      const pre = lastF ? '   ' : '│  ';
      det.append(el('div', { className: 'row' }, g(pre + (lastM ? '└─ ' : '├─ ')), el('div', { className: 'c dim', textContent: `${m}/` })));
      arr.forEach((a, ai) => {
        const pre2 = pre + (lastM ? '   ' : '│  ') + (ai === arr.length - 1 ? '└─ ' : '├─ ');
        det.append(el('div', { className: 'row' }, g(pre2), el('div', { className: 'c' },
          el('a', { href: a.url, target: '_blank', rel: 'noopener', textContent: a.title || `untitled · ${day(a.first || a.last)}` }),
          el('span', { className: 'dim', textContent: `  ${day(a.last)}` }))));
      });
    });
    out.push(det);
  });
  tree.replaceChildren(...(out.length ? out : [el('p', { className: 'dim', textContent: 'No artifacts match.' })]));
}

async function load() {
  const d = await getJSON('/api/artifacts');
  items = d.artifacts || [];
  document.getElementById('synced').textContent = `${items.length} artifacts · scanned ${ago(d.generated)}`;
  render();
}

q.addEventListener('input', render);
load().catch((e) => { tree.replaceChildren(el('p', { className: 'muted', textContent: `Could not load: ${e.message}` })); });
