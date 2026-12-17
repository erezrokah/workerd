import { createHmac, createHash, timingSafeEqual } from 'node:crypto';
import { Buffer } from 'node:buffer';

const JWT_SECRET = 'loadtest-jwt-secret';
const WEBHOOK_SECRET = 'loadtest-webhook-secret';

function verifyJwt(request) {
  const auth = request.headers.get('authorization') ?? '';
  const token = auth.startsWith('Bearer ') ? auth.slice(7) : '';
  const [h, p, s] = token.split('.');
  if (!s) return null;
  const expected = createHmac('sha256', JWT_SECRET).update(`${h}.${p}`).digest('base64url');
  const a = Buffer.from(s), b = Buffer.from(expected);
  if (a.length !== b.length || !timingSafeEqual(a, b)) return null;
  const claims = JSON.parse(Buffer.from(p, 'base64url').toString('utf8'));
  if (claims.exp && claims.exp < Date.now() / 1000) return null;
  return claims;
}

const json = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });

export default {
  async fetch(request) {
    const { pathname } = new URL(request.url);

    if (pathname === '/item' && request.method === 'GET') {
      const user = verifyJwt(request);
      if (!user) return json({ error: 'unauthorized' }, 401);
      return json({ id: 42, owner: user.sub, name: 'Example item', tags: ['a', 'b', 'c'], updated: '2026-12-01T00:00:00Z' });
    }

    if (pathname === '/webhook' && request.method === 'POST') {
      const raw = await request.text();
      const sig = request.headers.get('x-hub-signature-256') ?? '';
      const expected = 'sha256=' + createHmac('sha256', WEBHOOK_SECRET).update(raw).digest('hex');
      const a = Buffer.from(sig), b = Buffer.from(expected);
      if (a.length !== b.length || !timingSafeEqual(a, b)) return json({ error: 'bad signature' }, 401);
      const event = JSON.parse(raw);
      return json({ ok: true, action: event.action, commits: event.commits.length });
    }

    if (pathname === '/upload' && request.method === 'POST') {
      const user = verifyJwt(request);
      if (!user) return json({ error: 'unauthorized' }, 401);
      const form = await request.formData();
      const file = form.get('file');
      const bytes = Buffer.from(await file.arrayBuffer());
      const digest = createHash('sha256').update(bytes).digest('hex');
      return json({ key: `${user.sub}/${digest}`, name: file.name, size: bytes.length, title: form.get('title') });
    }


    if (pathname === '/parse-only' && request.method === 'POST') {
      const form = await request.formData();
      let size = 0, files = 0;
      for (const [, value] of form) if (typeof value !== 'string') { size += value.size; files++; }
      return json({ files, size, fields: [...form.keys()].length });
    }

    if (pathname === '/body-only' && request.method === 'POST') {
      const body = await request.arrayBuffer();
      return json({ size: body.byteLength });
    }

    return json({ error: 'not found' }, 404);
  },
};
