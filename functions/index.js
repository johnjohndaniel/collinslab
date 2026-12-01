// "/" is public: signed-out visitors get the specimen teaser (index.html), John gets his private home.
import { readSession } from './_lib/session.js';

export async function onRequestGet({ request, env }) {
  const url = new URL(request.url);
  if (await readSession(request, env)) {
    const res = await env.ASSETS.fetch(new URL('/home/', url.origin));
    const out = new Response(res.body, res);
    out.headers.set('Cache-Control', 'private, no-store');
    return out;
  }
  return env.ASSETS.fetch(request);
}
