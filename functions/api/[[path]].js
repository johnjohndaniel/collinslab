// Private JSON API catch-all. The middleware has already checked the session.
// Brain feed routes live in functions/api/brain/. Status and artifacts are added with the landing page.
export async function onRequest() {
  return Response.json({ error: 'not found' }, { status: 404 });
}
