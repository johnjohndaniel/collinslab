// Private JSON API. The middleware has already checked the session.
//   GET /api/status     sessions waiting on John or with results, machines, handoffs (tools/status.py)
//   GET /api/artifacts  every claude.ai artifact found in John's transcripts (tools/status.py)
// Brain feed routes live in functions/api/brain/.
const KEYS = new Set(['status', 'artifacts']);

export async function onRequestGet({ env, params }) {
  const path = [].concat(params.path || []);
  if (path.length !== 1 || !KEYS.has(path[0])) return Response.json({ error: 'not found' }, { status: 404 });
  const row = await env.DB.prepare('SELECT data, updated_at FROM kv WHERE key = ?').bind(path[0]).first();
  if (!row) return Response.json({ error: 'not collected yet' }, { status: 404 });
  return new Response(row.data, { headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'private, no-store', 'X-Updated-At': row.updated_at } });
}

export async function onRequest() {
  return Response.json({ error: 'not found' }, { status: 404 });
}
