import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { parseJsonSafe } from '../src/lib/server/safe-upstream.ts';
import { isRevocationConfirmed } from '../src/lib/server/logout.ts';

test('BFF upstream parser preserves safe structured cursor errors', async () => {
  const parsed = await parseJsonSafe(new Response(JSON.stringify({
    error_category: 'invalid_request',
    detail: 'The execution request is invalid.',
  }), { status: 422 }));
  assert.deepEqual(parsed, {
    error_category: 'invalid_request',
    detail: 'The execution request is invalid.',
  });
});

test('BFF upstream parser does not expose malformed HTML or upstream internals', async () => {
  const parsed = await parseJsonSafe(new Response('<html>private proxy failure /srv/backend</html>', { status: 502 }));
  assert.deepEqual(parsed, { detail: 'Backend request failed' });
  assert.equal(JSON.stringify(parsed).includes('/srv/backend'), false);
});

test('logout reports confirmed only for persisted revocation or an already rejected token', () => {
  assert.equal(isRevocationConfirmed(200, { authenticated: false, revocation_confirmed: true }), true);
  assert.equal(isRevocationConfirmed(200, { authenticated: false, revocation_confirmed: false }), false);
  assert.equal(isRevocationConfirmed(200, { authenticated: false }), false);
  assert.equal(isRevocationConfirmed(401, null), true);
  assert.equal(isRevocationConfirmed(502, { revocation_confirmed: true }), false);
});

test('proxyAuthenticatedRequest returns a null-body response for 204/205/304 upstream statuses', () => {
  const source = readFileSync(new URL('../src/lib/server/backend.ts', import.meta.url), 'utf8');
  assert.match(source, /upstream\.status === 204 \|\| upstream\.status === 205 \|\| upstream\.status === 304/);
  assert.match(source, /new NextResponse\(null, \{ status: upstream\.status \}\)/);
});
