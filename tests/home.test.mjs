// node --test tests/ — the home page split at "/" and the status/artifacts API behind the gate.
// Uses a throwaway session secret and a made-up allowed address, never the real ones.
import test from 'node:test';
import assert from 'node:assert/strict';
import { onRequest as gate } from '../functions/_middleware.js';
import { onRequestGet as root } from '../functions/index.js';
import { onRequestGet as api } from '../functions/api/[[path]].js';
import { createSessionCookie } from '../functions/_lib/session.js';

const rows = { status: { data: JSON.stringify({ sessions: { waiting: [{ name: 'x' }] } }), updated_at: '2026-12-01T00:00:00Z' } };
const env = {
  SESSION_SECRET: 'test-secret-'.padEnd(48, 'x'), ALLOWED_EMAIL: 'tester@example.invalid',
  ASSETS: { fetch: async (u) => new Response(`asset:${new URL(u.url || u).pathname}`, { headers: { 'Cache-Control': 'public, max-age=0' } }) },
  DB: { prepare: () => ({ bind: (k) => ({ first: async () => rows[k] || null }) }) },
};
const cookie = (await createSessionCookie(env, 'tester@example.invalid')).split(';')[0];

async function hit(path, headers = {}) {
  const url = new URL(path, 'https://collinslab.dev');
  const request = new Request(url, { headers });
  const parts = url.pathname.split('/').filter(Boolean);
  const next = () => (url.pathname === '/' ? root({ request, env }) : api({ request, env, params: { path: parts.slice(1) } }));
  return gate({ request, env, data: {}, params: {}, next });
}

test('signed out: / is the public teaser', async () => {
  const r = await hit('/');
  assert.equal(r.status, 200);
  assert.equal(await r.text(), 'asset:/');
});

test('signed in: / serves the private home and is never cached', async () => {
  const r = await hit('/', { Cookie: cookie });
  assert.equal(await r.text(), 'asset:/home/');
  assert.equal(r.headers.get('Cache-Control'), 'private, no-store');
});

test('signed out: /home/, /artifacts/ and the status API are refused', async () => {
  assert.equal((await hit('/api/status')).status, 401);
  assert.equal((await hit('/api/artifacts')).status, 401);
  assert.equal((await hit('/home/')).status, 302);
  assert.equal((await hit('/artifacts/')).status, 302);
});

test('signed in: status is served from kv, unknown keys and uncollected rows are 404', async () => {
  const r = await hit('/api/status', { Cookie: cookie });
  assert.equal(r.status, 200);
  assert.equal((await r.json()).sessions.waiting[0].name, 'x');
  assert.equal((await hit('/api/artifacts', { Cookie: cookie })).status, 404);
  assert.equal((await hit('/api/board', { Cookie: cookie })).status, 404);
});
