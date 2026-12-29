import test from 'node:test';
import assert from 'node:assert/strict';
import { readBoundedTextBody } from '../src/lib/server/request-body.ts';

test('bounded BFF body reader accepts a body within its byte limit', async () => {
  const result = await readBoundedTextBody(new Request('http://local', {
    method: 'POST', body: JSON.stringify({ title: 'small' }),
  }), 100);
  assert.deepEqual(result, { ok: true, text: '{"title":"small"}' });
});

test('bounded BFF body reader rejects streamed content over limit', async () => {
  const body = new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode('1234'));
      controller.enqueue(new TextEncoder().encode('5678'));
      controller.close();
    },
  });
  const result = await readBoundedTextBody(new Request('http://local', { method: 'POST', body, duplex: 'half' }), 5);
  assert.deepEqual(result, { ok: false, reason: 'too_large' });
});

test('bounded BFF body reader rejects invalid UTF-8', async () => {
  const result = await readBoundedTextBody(new Request('http://local', {
    method: 'POST', body: new Uint8Array([0xff]),
  }), 10);
  assert.deepEqual(result, { ok: false, reason: 'invalid_utf8' });
});
