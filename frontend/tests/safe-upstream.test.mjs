import test from 'node:test';
import assert from 'node:assert/strict';
import { parseJsonSafe } from '../src/lib/server/safe-upstream.ts';
test('preserves successful JSON payloads', async () => { assert.deepEqual(await parseJsonSafe(new Response('{"ok":true}')), {ok:true}); });
test('normalizes malformed error bodies without leaking upstream text', async () => { const result = await parseJsonSafe(new Response('secret SQL and credentials', {status:500})); assert.deepEqual(result, {detail:'Backend request failed'}); });
test('normalizes malformed successful bodies and handles empty response', async () => { assert.deepEqual(await parseJsonSafe(new Response('not json')), {detail:'Backend returned an invalid response'}); assert.equal(await parseJsonSafe(new Response(null, {status:204})), null); });
