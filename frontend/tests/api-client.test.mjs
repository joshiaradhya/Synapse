import test from 'node:test';
import assert from 'node:assert/strict';
import { apiRequestWithMetadata, ApiClientError } from '../src/lib/api-client.ts';

test('API client forwards idempotency header and same-origin credentials while exposing safe response metadata', async () => {
  const originalFetch = globalThis.fetch;
  let captured;
  globalThis.fetch = async (_path, init) => {
    captured = init;
    return new Response(JSON.stringify({ execution_id: '9001', status: 'queued' }), {
      status: 202,
      headers: { 'Idempotency-Replayed': 'true', Location: '/automations/17/executions/9001' },
    });
  };
  try {
    const result = await apiRequestWithMetadata('/api/ext/automations/17/executions', {
      method: 'POST',
      headers: { 'Idempotency-Key': 'c530a2fa-3dfb-4f9e-8874-1240b1534b4f' },
    });
    assert.equal(captured.credentials, 'same-origin');
    assert.equal(new Headers(captured.headers).get('Idempotency-Key'), 'c530a2fa-3dfb-4f9e-8874-1240b1534b4f');
    assert.equal(result.status, 202);
    assert.equal(result.headers.get('location'), '/automations/17/executions/9001');
    assert.equal(result.data.execution_id, '9001');
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('API client preserves safe structured error status and detail', async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({
    error_category: 'worker_unavailable',
    detail: 'Durable automation execution is temporarily unavailable.',
  }), { status: 503 });
  try {
    await assert.rejects(
      apiRequestWithMetadata('/api/ext/automations/17/executions', { method: 'POST' }),
      (error) => error instanceof ApiClientError
        && error.status === 503
        && error.message === 'Durable automation execution is temporarily unavailable.',
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('API client exposes the deliberate automation-history deletion conflict', async () => {
  const originalFetch = globalThis.fetch;
  const detail = 'This automation has execution history and cannot be deleted. Disable it to prevent future runs.';
  globalThis.fetch = async () => new Response(JSON.stringify({ detail }), { status: 409 });
  try {
    await assert.rejects(
      apiRequestWithMetadata('/api/ext/automations/17', { method: 'DELETE' }),
      (error) => error instanceof ApiClientError && error.status === 409 && error.message === detail,
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('API client signals an invalid session after a protected request receives 401', async () => {
  const originalFetch = globalThis.fetch;
  const originalWindow = globalThis.window;
  const events = [];
  globalThis.window = { dispatchEvent: (event) => events.push(event.type) };
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: 'Authentication required' }), { status: 401 });
  try {
    await assert.rejects(apiRequestWithMetadata('/api/ext/notifications'));
    assert.deepEqual(events, ['synapse:session-invalid']);
  } finally {
    globalThis.fetch = originalFetch;
    if (originalWindow === undefined) delete globalThis.window;
    else globalThis.window = originalWindow;
  }
});
