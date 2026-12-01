// Private home: a directory-style listing of what needs John today.
// Data: /api/status and /api/artifacts (tools/status.py, every 15 min), /api/brain/meta (brain feed).
import { el, ago, getJSON } from './common.js';

const tree = document.getElementById('tree');
const toast = document.getElementById('toast');
const SHOW = 6;  // rows shown before "+ N more"
const open = new Set();

const say = (t) => { toast.textContent = t; toast.classList.add('on'); clearTimeout(say.t); say.t = setTimeout(() => toast.classList.remove('on'), 1600); };
const glyph = (last) => el('span', { className: 'g', textContent: last ? '└─' : '├─', ariaHidden: 'true' });
const row = (last, ...kids) => el('div', { className: 'row' }, glyph(last), el('div', { className: 'c' }, ...kids));
const sec = (text, n, cls = '') => el('div', { className: `sec ${cls}` }, text, n != null ? el('span', { className: 'n', textContent: ` · ${n}` }) : null);

function size(b) {
  if (b == null) return '?';
  const u = ['B', 'KB', 'MB', 'GB', 'TB', 'PB']; let i = 0;
  while (b >= 1000 && i < u.length - 1) { b /= 1000; i++; }
  return `${b >= 100 || i === 0 ? Math.round(b) : b.toFixed(b >= 10 ? 0 : 1)} ${u[i]}`;
}
function count(n) {
  if (n == null) return '?';
  if (n >= 1e6) return `${+(n / 1e6).toFixed(1)}M`;
  if (n >= 1e3) return `${Math.round(n / 1e3)}K`;
  return String(Math.round(n));
}
const pct = (p) => el('span', { className: `pct ${p >= 95 ? 'crit' : p >= 85 ? 'hi' : ''}`, textContent: p == null ? '?%' : `${p}%` });

function sessionRow(s, last, need) {
  const name = el('button', { className: 'name', type: 'button', textContent: s.name, title: 'Copy the session name' });
  name.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(s.name); say(`copied: ${s.name}`); } catch { say(s.name); }
  });
  const r = row(last, name, el('span', { className: 'id', textContent: `  ${s.id}` }),
    s.folder && s.folder !== '~' ? el('span', { className: 'dim', textContent: `  ${s.folder}` }) : null,
    el('span', { className: 'dim', textContent: `  ${ago(s.at)}` }),
    s.line ? el('span', { className: 'line2', textContent: s.line }) : null);
  if (need) r.classList.add('need');
  return r;
}

function list(key, items, make) {
  const all = open.has(key) || items.length <= SHOW + 1;
  const shown = all ? items : items.slice(0, SHOW);
  const out = shown.map((x, i) => make(x, all && i === shown.length - 1));
  if (!all) {
    const more = el('button', { className: 'more', type: 'button', textContent: `+ ${items.length - SHOW} more` });
    more.addEventListener('click', () => { open.add(key); render(); });
    out.push(row(true, more));
  }
  return out;
}

function machineRows(m) {
  const sh = m.shaula || {};
  const fir = m.fir || {};
  const shaula = row(false, el('span', { className: 'k', textContent: 'shaula' }),
    `disk ${size(sh.used)} / ${size(sh.total)} `, pct(sh.pct), ` · files ${count(sh.files_used)} / ${count(sh.files_total)} `, pct(sh.files_pct));
  const spaces = (fir.spaces || []).flatMap((x, i) => [i ? ' │ ' : '', `${x.name.replace('/', '')} ${size(x.used)} / ${size(x.total)} `, pct(x.pct),
    ` · files ${count(x.files_used)} / ${count(x.files_total)} `, pct(x.files_pct)]);
  const state = fir.connected ? el('span', { className: 'good', textContent: 'connected' })
    : el('span', { className: 'hi', textContent: `not connected${fir.read_at ? ` · last read ${ago(fir.read_at)}` : ''}` });
  const firRow = row(true, el('span', { className: 'k', textContent: 'fir' }), state,
    spaces.length ? el('span', { className: `line2 ${fir.connected ? '' : 'dim'}` }, ...spaces) : null);
  return [shaula, firRow];
}

function handoffRows(h) {
  const need = h.need || [];
  const out = [row(false, `${h.projects} projects · ${h.branches_open} open branches · latest ${h.latest ? h.latest.slice(0, 10) : '?'}`),
    row(need.length === 0, el('span', { className: need.length ? 'hi' : 'good', textContent: need.length ? `${h.up_to_date} up to date · ${need.length} need a handoff` : `all ${h.projects} up to date` }),
      el('span', { className: 'dim', textContent: h.checked ? `  checked ${h.checked}` : '' }))];
  if (need.length) {
    out.push(...list('handoffs', need, (n, last) => row(last, el('span', { textContent: n.slug }),
      el('span', { className: 'dim', textContent: `  ${n.sessions} session${n.sessions === 1 ? '' : 's'} since ${n.since.slice(0, 10)} · ${Math.round(n.days)} d` }))));
  }
  return out;
}

let data = { status: null, artifacts: null, brain: null };

function render() {
  const s = data.status;
  if (!s) return;
  const ses = s.sessions || {};
  const waiting = ses.waiting || [], review = ses.review || [];
  const arts = data.artifacts?.artifacts?.length;
  const brain = data.brain?.overall;
  document.getElementById('synced').textContent =
    `${new Date().toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' })} · synced ${ago(s.generated)}${ses.working ? ` · ${ses.working} working` : ''}`;
  tree.replaceChildren(
    row(false, el('a', { href: 'https://write.collinslab.dev', textContent: 'write.collinslab', rel: 'noopener' }), el('span', { className: 'dim', textContent: ' ↗' })),
    row(false, el('a', { href: '/artifacts/', textContent: 'artifacts/' }), el('span', { className: 'dim', textContent: arts != null ? `  ${arts}` : '' })),
    row(true, el('a', { href: '/brain/', textContent: 'brain/' }),
      brain ? el('span', { className: brain === 'green' ? 'good' : brain === 'amber' ? 'hi' : 'crit', textContent: `  ${brain === 'green' ? 'healthy' : brain === 'amber' ? 'warning' : 'failing'}` }) : null),

    sec('waiting on you', waiting.length, waiting.length ? 'need' : ''),
    ...(waiting.length ? list('waiting', waiting, (x, last) => sessionRow(x, last, true)) : [row(true, el('span', { className: 'dim', textContent: 'nothing waiting' }))]),

    sec('results to review', review.length),
    ...(review.length ? list('review', review, (x, last) => sessionRow(x, last, false)) : [row(true, el('span', { className: 'dim', textContent: 'nothing new this week' }))]),

    sec('machines'),
    ...machineRows(s.machines || {}),

    sec('handoffs'),
    ...handoffRows(s.handoffs || {}),
  );
}

async function load() {
  const [status, artifacts, brain] = await Promise.all([
    getJSON('/api/status'),
    getJSON('/api/artifacts').catch(() => null),
    getJSON('/api/brain/meta').catch(() => null),
  ]);
  data = { status, artifacts, brain };
  render();
}

load().catch((e) => { tree.replaceChildren(el('p', { className: 'muted', textContent: `Could not load: ${e.message}` })); });
setInterval(() => load().catch(() => {}), 120_000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) load().catch(() => {}); });
