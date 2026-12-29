import test from 'node:test';
import assert from 'node:assert/strict';
import { isAutomationEnqueuePath, isAutomationRetryPath, safeExecutionResponseHeaders, validateIdempotencyKey } from '../src/lib/server/automation-idempotency.ts';

test('only durable automation POST route is recognized for idempotency forwarding', () => {
  assert.equal(isAutomationEnqueuePath('POST', ['automations', '42', 'executions']), true);
  assert.equal(isAutomationEnqueuePath('GET', ['automations', '42', 'executions']), false);
  assert.equal(isAutomationEnqueuePath('POST', ['automations', '42', 'run']), false);
  assert.equal(isAutomationEnqueuePath('POST', ['automations', 'x', 'executions']), false);
});

test('only exact durable retry POST routes are recognized for idempotency forwarding', () => {
  assert.equal(isAutomationRetryPath('POST', ['automations', '42', 'executions', '9001', 'retry']), true);
  assert.equal(isAutomationRetryPath('GET', ['automations', '42', 'executions', '9001', 'retry']), false);
  assert.equal(isAutomationRetryPath('POST', ['automations', 'x', 'executions', '9001', 'retry']), false);
  assert.equal(isAutomationRetryPath('POST', ['automations', '42', 'executions', '9001', 'cancel']), false);
});

test('validates UUID idempotency keys and canonicalizes case', () => {
  const key = '9173dce5-4a7d-43f4-a5e9-bc836fc0a643';
  assert.equal(validateIdempotencyKey(key.toUpperCase()), key);
  assert.equal(validateIdempotencyKey('not-a-uuid'), null);
  assert.equal(validateIdempotencyKey(null), null);
});

test('only forwards safe execution response metadata', () => {
  assert.deepEqual(safeExecutionResponseHeaders('/automations/42/executions/9001', 'true'), {
    Location: '/automations/42/executions/9001',
    'Idempotency-Replayed': 'true',
  });
  assert.deepEqual(safeExecutionResponseHeaders('https://evil.invalid/', 'false'), {});
});
