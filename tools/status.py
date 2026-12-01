#!/usr/bin/env python3
"""Collect what the collinslab home page shows and push it to D1 when it changes.

Four parts, all read locally on shaula, no Claude runs:
  sessions   background Claude sessions (~/.claude/jobs/*/state.json): "waiting" when blocked,
             "review" when finished within the last 7 days (the agent spoke last)
  machines   shaula disk and file usage (df), fir quota (diskusage_report) read only through
             an already-open ssh master connection; the last good fir reading is kept
  handoffs   ~/handoff/PROJECTS.md counts and the latest nightly snapshot's NUDGE lines
  artifacts  every claude.ai artifact link in ~/.claude/projects/*/*.jsonl, with its title
             from the publish result or the link text, cached per transcript by size and mtime

Writes the rows `status` and `artifacts` in the D1 table `kv` only when their content changes.
Usage: status.py [--dry-run] [--out FILE]
Standard library only.
"""
import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfd1 import d1, database_id, load_env  # noqa: E402

HOME = Path.home()
JOBS = HOME / '.claude' / 'jobs'
TRANSCRIPTS = HOME / '.claude' / 'projects'
REGISTRY = HOME / 'handoff' / 'PROJECTS.md'
SNAPLOG = HOME / 'handoff' / '_snapshot.log'
CACHE = HOME / '.cache' / 'collinslab'
UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
REVIEW_DAYS = 7
SECRET = re.compile(r'(cfat_|cfut_|ghp_|gho_|sk-[a-z0-9]|xox[bp]-|AKIA)[A-Za-z0-9_\-]{8,}|(?i:(password|token|secret)\s*[=:]\s*\S{6,})')
EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
ART_URL = re.compile(r'https://claude\.ai/(?:code/)?artifact/([A-Za-z0-9]{20,24}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})')
MD_LINK = re.compile(r'\[([^\]\n]{3,120})\]\((https://claude\.ai/(?:code/)?artifact/[^)\s]+)\)')


def iso(t):
    return t.strftime('%Y-%m-%dT%H:%M:%SZ') if t else None


def parse_time(s):
    try:
        return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00')).astimezone(UTC)
    except (TypeError, ValueError):
        return None


def clean(text, limit=160):
    text = EMAIL.sub('[email]', SECRET.sub('[redacted]', re.sub(r'\s+', ' ', str(text or '')))).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + '…'


def folder(cwd):
    """~/x/.claude/worktrees/y -> x ; ~/agentic_workspace/projects/z/... -> agentic_workspace/projects/z"""
    if not cwd:
        return 'other'
    p = str(cwd).split('/.claude/')[0]
    home = str(HOME)
    if p == home:
        return '~'
    if p.startswith(home + '/'):
        parts = p[len(home) + 1:].split('/')
        if parts[0] in ('projects', 'repos') and len(parts) > 1:
            return '/'.join(parts[:2])
        if parts[0] == 'agentic_workspace' and len(parts) > 2:
            return '/'.join(parts[:3])
        return parts[0]
    return p.rsplit('/', 1)[-1] or 'other'


# ---------- sessions ----------------------------------------------------------------

def sessions():
    waiting, review, working = [], [], 0
    for f in JOBS.glob('*/state.json'):
        try:
            s = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        state, tempo = s.get('state'), s.get('tempo')
        upd = parse_time(s.get('updatedAt'))
        out = s.get('output') or {}
        row = {'id': f.parent.name, 'name': clean(s.get('name') or f.parent.name, 90), 'folder': folder(s.get('cwd')),
               'at': iso(upd), 'line': clean(out.get('result') if isinstance(out, dict) else None)}
        if not row['line']:
            row['line'] = clean(s.get('detail'))
        if state == 'blocked' or tempo == 'blocked':
            waiting.append(row)
        elif state == 'done' and upd and NOW - upd < dt.timedelta(days=REVIEW_DAYS):
            review.append(row)
        elif state == 'working':
            working += 1
    key = lambda r: r['at'] or ''
    return {'waiting': sorted(waiting, key=key, reverse=True), 'review': sorted(review, key=key, reverse=True), 'working': working}


# ---------- machines ----------------------------------------------------------------

def df(path):
    st = os.statvfs(path)
    total, free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
    used = total - st.f_bfree * st.f_frsize
    files_total, files_free = st.f_files, st.f_ffree
    return {'used': used, 'total': used + free, 'pct': round(100 * used / (used + free)) if used + free else None,
            'files_used': files_total - files_free, 'files_total': files_total,
            'files_pct': round(100 * (files_total - files_free) / files_total) if files_total else None}


UNIT = {'B': 1, 'KiB': 2**10, 'MiB': 2**20, 'GiB': 2**30, 'TiB': 2**40, 'PiB': 2**50}


def to_bytes(s):
    m = re.match(r'([\d.]+)\s*([KMGTP]?i?B)', s.strip())
    return float(m.group(1)) * UNIT.get(m.group(2), 1) if m else None


def to_count(s):
    m = re.match(r'([\d.]+)\s*([KMG]?)', s.strip())
    return float(m.group(1)) * {'': 1, 'K': 1e3, 'M': 1e6, 'G': 1e9}[m.group(2)] if m else None


def fir():
    cache = CACHE / 'fir.json'
    last = None
    if cache.exists():
        try:
            last = json.loads(cache.read_text())
        except ValueError:
            last = None
    try:
        up = subprocess.run(['ssh', '-O', 'check', 'fir'], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        up = False
    if up:
        try:
            r = subprocess.run(['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', 'fir', 'diskusage_report'],
                               capture_output=True, text=True, timeout=60)
            spaces = []
            for line in r.stdout.splitlines():
                m = re.match(r'\s*(/\w+)\s*\(([^)]*)\)\s+(\S+\s*\S*)/\s*(\S+\s*\S*)\s+(\S+)/\s*(\S+)', line)
                if not m:
                    continue
                used, total = to_bytes(m.group(3)), to_bytes(m.group(4))
                fu, ft = to_count(m.group(5)), to_count(m.group(6))
                spaces.append({'name': m.group(1), 'used': used, 'total': total,
                               'pct': round(100 * used / total) if used is not None and total else None,
                               'files_used': fu, 'files_total': ft,
                               'files_pct': round(100 * fu / ft) if fu is not None and ft else None})
            if spaces:
                last = {'spaces': spaces, 'read_at': iso(NOW)}
                CACHE.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(last))
        except (OSError, subprocess.SubprocessError):
            pass
    return {'connected': up, **(last or {'spaces': [], 'read_at': None})}


# ---------- handoffs ----------------------------------------------------------------

def handoffs():
    rows = []
    if REGISTRY.exists():
        for line in REGISTRY.read_text().splitlines():
            c = [x.strip() for x in line.strip().strip('|').split('|')]
            if len(c) >= 8 and c[0] and c[0] not in ('Project', '---'):
                rows.append({'slug': c[0], 'kind': c[1], 'latest': c[4], 'status': c[6]})
    nudges, run_date = [], None
    if SNAPLOG.exists():
        lines = SNAPLOG.read_text(errors='replace').splitlines()
        dates = [l[:10] for l in lines if 'snapshot done' in l]
        run_date = dates[-1] if dates else None
        for l in lines:
            if run_date and l.startswith(run_date) and ' NUDGE ' in l:
                m = re.search(r'NUDGE (\S+): (\d+) session\(s\) active since the last handoff \(([^,]+), ([\d.]+) days ago\)', l)
                if m:
                    nudges.append({'slug': m.group(1), 'sessions': int(m.group(2)), 'since': m.group(3), 'days': float(m.group(4))})
    latest = max((r['latest'] for r in rows if r['latest'] not in ('', '-')), default=None)
    nudged = {n['slug'] for n in nudges}
    return {'projects': len(rows), 'branches_open': sum(1 for r in rows if r['kind'] == 'branch' and r['status'] == 'open'),
            'latest': latest, 'need': sorted(nudges, key=lambda n: -n['days']),
            'up_to_date': len([r for r in rows if r['slug'] not in nudged]), 'checked': run_date}


# ---------- artifacts ---------------------------------------------------------------

def _texts(entry):
    c = (entry.get('message') or {}).get('content')
    if isinstance(c, str):
        yield 'text', c
    elif isinstance(c, list):
        for b in c:
            if b.get('type') == 'tool_result':
                cc = b.get('content')
                if isinstance(cc, str):
                    yield 'result', cc
                elif isinstance(cc, list):
                    for x in cc:
                        if x.get('type') == 'text':
                            yield 'result', x.get('text', '')
            elif b.get('type') == 'text':
                yield 'text', b.get('text', '')


def context_title(before):
    """Words just before a bare link in Claude's reply: '... storyboard "X" is published at <link>' -> 'X' or the phrase."""
    line = before.rsplit('\n', 1)[-1]
    line = re.sub(r'[*_`>#]|\[|\]|\(|\)', ' ', line)
    q = re.findall(r'["“]([^"”]{4,90})["”]', line)
    if q:
        return q[-1].strip()
    line = re.sub(r'\b(is |are |was )?(now )?(published|live|up|here|available|posted)( privately| as a private artifact)?( at| on| here)?\s*[:\-–—]?\s*$', '', line.strip(), flags=re.I)
    line = re.sub(r'^(\d+\.|[-•]|result:|link:|url:)\s*', '', line.strip(), flags=re.I).strip(' :-–—,.')
    line = line[-90:].strip()
    weak = (len(line) < 12 or not line[:1].isupper() or '/' in line or len(line) == 90
            or re.search(r'\b(URL|same|updated|link|here)\b', line, re.I))
    return None if weak else line


def _scan(path):
    found = {}
    with open(path, errors='replace') as fh:
        for line in fh:
            if 'artifact/' not in line or 'claude.ai' not in line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            at, cwd = e.get('timestamp', ''), e.get('cwd')
            for kind, t in _texts(e):
                if kind == 'result':
                    for mo in re.finditer(r'\{[^{}]*"url"\s*:\s*"https://claude\.ai/[^"]*artifact/[^"]+"[^{}]*\}', t):
                        try:
                            o = json.loads(mo.group(0))
                        except ValueError:
                            continue
                        mu = ART_URL.search(o.get('url', ''))
                        if not mu:
                            continue
                        d = found.setdefault(mu.group(1), {'url': mu.group(0), 'first': at, 'cwd': cwd})
                        if o.get('title'):
                            d['title'] = o['title']
                            d['title_at'] = o.get('updated_at') or at
                        d['last'] = max(d.get('last', ''), o.get('updated_at') or at)
                for mo in MD_LINK.finditer(t):
                    mu = ART_URL.search(mo.group(2))
                    if mu:
                        d = found.setdefault(mu.group(1), {'url': mu.group(0), 'first': at, 'cwd': cwd})
                        d.setdefault('link_text', mo.group(1).strip(' *`'))
                for mo in ART_URL.finditer(t):
                    d = found.setdefault(mo.group(1), {'url': mo.group(0), 'first': at, 'cwd': cwd})
                    d['last'] = max(d.get('last', ''), at)
                    if kind == 'text' and e.get('type') == 'assistant' and not d.get('context'):
                        ctx = context_title(t[:mo.start()])
                        if ctx:
                            d['context'] = ctx
    return found


def artifacts():
    cache_f = CACHE / 'artifacts_scan.json'
    try:
        cache = json.loads(cache_f.read_text())
    except (OSError, ValueError):
        cache = {}
    merged, fresh = {}, {}
    for f in glob.glob(str(TRANSCRIPTS / '*' / '*.jsonl')):
        st = os.stat(f)
        key = f'{st.st_size}:{int(st.st_mtime)}'
        hit = cache.get(f)
        found = hit['found'] if hit and hit.get('key') == key else _scan(f)
        fresh[f] = {'key': key, 'found': found}
        for aid, d in found.items():
            m = merged.setdefault(aid, dict(d))
            m['first'] = min(filter(None, [m.get('first'), d.get('first')]), default='')
            m['last'] = max(filter(None, [m.get('last'), d.get('last')]), default='')
            if d.get('title') and d.get('title_at', '') >= m.get('title_at', ''):
                m['title'], m['title_at'] = d['title'], d.get('title_at', '')
            if d.get('link_text') and not m.get('link_text'):
                m['link_text'] = d['link_text']
            if d.get('context') and not m.get('context'):
                m['context'] = d['context']
            if not m.get('cwd') and d.get('cwd'):
                m['cwd'] = d['cwd']
    CACHE.mkdir(parents=True, exist_ok=True)
    cache_f.write_text(json.dumps(fresh))
    out = []
    for aid, m in merged.items():
        title = m.get('title') or m.get('link_text') or m.get('context')
        out.append({'id': aid, 'url': m['url'].replace('/code/artifact/', '/artifact/') if len(aid) != 36 else m['url'],
                    'title': clean(title, 120) if title else None, 'folder': folder(m.get('cwd')),
                    'first': (m.get('first') or '')[:19], 'last': (m.get('last') or m.get('first') or '')[:19]})
    out.sort(key=lambda a: a['last'], reverse=True)
    return out


# ---------- push --------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--out')
    a = ap.parse_args()
    shaula = df(str(HOME))
    status = {'sessions': sessions(), 'machines': {'shaula': shaula, 'fir': fir()}, 'handoffs': handoffs(), 'generated': iso(NOW)}
    arts = {'artifacts': artifacts(), 'generated': iso(NOW)}
    if a.out:
        Path(a.out).write_text(json.dumps({'status': status, 'artifacts': arts}, indent=1))
    if a.dry_run:
        s = status['sessions']
        print(f"waiting {len(s['waiting'])}, review {len(s['review'])}, working {s['working']}; "
              f"fir connected={status['machines']['fir']['connected']}; handoffs {status['handoffs']['projects']} "
              f"({len(status['handoffs']['need'])} need one); artifacts {len(arts['artifacts'])}")
        return
    hashes_f = CACHE / 'status_hashes.json'
    try:
        hashes = json.loads(hashes_f.read_text())
    except (OSError, ValueError):
        hashes = {}
    env, db = load_env(HOME / '.config' / 'cloudflare.env'), database_id()
    pushed = []
    for key, value in (('status', status), ('artifacts', arts)):
        body = {k: v for k, v in value.items() if k != 'generated'}
        if key == 'status':  # byte counts and the fir read time move every run: compare percentages only
            m = value['machines']
            body = {'sessions': value['sessions'], 'handoffs': value['handoffs'],
                    'shaula': [m['shaula']['pct'], m['shaula']['files_pct']],
                    'fir': [m['fir']['connected']] + [[x['name'], x['pct'], x['files_pct']] for x in m['fir']['spaces']]}
        h = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
        if hashes.get(key) == h:
            continue
        d1(env, db, 'INSERT INTO kv (key, data, updated_at) VALUES (?, ?, ?) '
                    'ON CONFLICT(key) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at',
           [key, json.dumps(value), iso(NOW)])
        hashes[key] = h
        pushed.append(key)
    hashes_f.write_text(json.dumps(hashes))
    print(f"{iso(NOW)} status: pushed {', '.join(pushed) or 'nothing (unchanged)'}")


if __name__ == '__main__':
    main()
