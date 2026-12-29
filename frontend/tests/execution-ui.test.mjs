import test from 'node:test';
import assert from 'node:assert/strict';
import {
  EXECUTION_STATUSES,
  EXECUTION_STATUS_PRESENTATION,
  acquireActionLock,
  buildExecutionHistoryQuery,
  canCancelExecution,
  canPollExecution,
  createExecutionPollGate,
  canRetryExecution,
  createExecutionIdempotencyKey,
  formatExecutionDate,
  formatExecutionDuration,
  finishIdempotencyIntent,
  idempotencyKeyForIntent,
  isDefinitiveHttpFailure,
  isIdempotentReplayStatus,
  isExecutionAttempts,
  isExecutionDetail,
  isExecutionHistory,
  popPreviousCursor,
  pushNextCursor,
  releaseActionLock,
  restartExecutionHistory,
  scheduleExecutionPoll,
  shouldRefreshExecutionAfterAction,
  shouldResumeExecutionPolling,
} from '../src/features/automations/execution-ui.ts';

test('history query serializes repeated statuses and UTC half-open date bounds', () => {
  const query = buildExecutionHistoryQuery({
    automationId: 17,
    statuses: ['queued', 'failed'],
    fromDate: '2026-07-01',
    throughDate: '2026-07-03',
    cursor: 'opaque-cursor',
    limit: 25,
  });
  const params = new URLSearchParams(query);
  assert.equal(params.get('automation_id'), '17');
  assert.deepEqual(params.getAll('status'), ['queued', 'failed']);
  assert.equal(params.get('created_from'), '2026-07-01T00:00:00.000Z');
  assert.equal(params.get('created_before'), '2026-07-04T00:00:00.000Z');
  assert.equal(params.get('cursor'), 'opaque-cursor');
  assert.equal(params.get('limit'), '25');
});

test('cursor stack supports first, next, previous and reset behavior', () => {
  let stack = [null];
  assert.equal(stack.at(-1), null);
  stack = pushNextCursor(stack, 'page-two');
  assert.equal(stack.at(-1), 'page-two');
  stack = pushNextCursor(stack, 'page-three');
  assert.equal(stack.at(-1), 'page-three');
  stack = popPreviousCursor(stack);
  assert.equal(stack.at(-1), 'page-two');
  stack = popPreviousCursor(stack);
  assert.deepEqual(stack, [null]);
  assert.deepEqual(pushNextCursor([null], null), [null]);
});

test('all execution statuses have explicit text and cancellation/retry eligibility', () => {
  assert.deepEqual([...EXECUTION_STATUSES], ['queued', 'running', 'retrying', 'succeeded', 'failed', 'cancelled']);
  for (const status of EXECUTION_STATUSES) {
    assert.ok(EXECUTION_STATUS_PRESENTATION[status].label.length > 0);
  }
  assert.equal(canCancelExecution('queued'), true);
  assert.equal(canCancelExecution('retrying'), true);
  assert.equal(canCancelExecution('running'), false);
  assert.equal(canCancelExecution('succeeded'), false);
  assert.equal(canCancelExecution('failed'), false);
  assert.equal(canCancelExecution('cancelled'), false);
  const failed = { status: 'failed', retry_execution_id: null };
  assert.equal(canRetryExecution(failed), true);
  assert.equal(canRetryExecution({ ...failed, retry_execution_id: '42' }), false);
  assert.equal(canRetryExecution({ ...failed, status: 'running' }), false);
});

test('execution polling is eligible only while visible and nonterminal', () => {
  for (const status of ['queued', 'running', 'retrying']) {
    assert.equal(canPollExecution(status, 'visible'), true);
    assert.equal(canPollExecution(status, 'hidden'), false);
  }
  for (const status of ['succeeded', 'failed', 'cancelled']) {
    assert.equal(canPollExecution(status, 'visible'), false);
  }
  assert.equal(canPollExecution(undefined, 'visible'), false);
});

test('hidden tabs schedule no poll and visibility restoration resumes active execution polling', () => {
  const scheduled = [];
  const schedule = (callback, delay) => {
    const handle = { callback, delay };
    scheduled.push(handle);
    return handle;
  };
  let polls = 0;
  assert.equal(scheduleExecutionPoll(schedule, () => { polls += 1; }, 'running', 'hidden', 5000), null);
  assert.equal(scheduled.length, 0);
  assert.equal(shouldResumeExecutionPolling('running', 'hidden'), false);
  assert.equal(shouldResumeExecutionPolling('running', 'visible'), true);
  const handle = scheduleExecutionPoll(schedule, () => { polls += 1; }, 'running', 'visible', 5000);
  assert.equal(handle.delay, 5000);
  handle.callback();
  assert.equal(polls, 1);
});

test('poll gate rejects hidden and overlapping requests and releases after completion', () => {
  const gate = createExecutionPollGate();
  assert.equal(gate.begin('hidden'), false);
  assert.equal(gate.begin('visible'), true);
  assert.equal(gate.inFlight, true);
  assert.equal(gate.begin('visible'), false);
  gate.finish();
  assert.equal(gate.begin('visible'), true);
  gate.finish();
});

test('invalid cursor recovery restarts newest page while retaining applied filters', () => {
  const filters = {
    automationId: 17,
    statuses: ['failed'],
    fromDate: '2026-06-01',
    throughDate: '2026-06-30',
  };
  const restarted = restartExecutionHistory(filters);
  assert.equal(restarted.filters, filters);
  assert.deepEqual(restarted.cursorStack, [null]);
});

test('execution conflicts request authoritative detail and attempt refresh', () => {
  assert.equal(shouldRefreshExecutionAfterAction(409), true);
  assert.equal(shouldRefreshExecutionAfterAction(404), true);
  assert.equal(shouldRefreshExecutionAfterAction(503), false);
});

test('timestamps and duration safely handle nullable and malformed values', () => {
  assert.equal(formatExecutionDate(null), 'Not recorded');
  assert.equal(formatExecutionDate('bad date'), 'Date unavailable');
  assert.equal(formatExecutionDuration(null, null), null);
  assert.equal(formatExecutionDuration('2026-07-01T00:00:00Z', '2026-07-01T00:00:01.250Z'), '1.3 sec');
  assert.equal(formatExecutionDuration('2026-07-01T00:00:02Z', '2026-07-01T00:00:01Z'), null);
});

test('API response validators reject malformed history, detail and attempts', () => {
  assert.equal(isExecutionHistory({ items: [], next_cursor: null }), true);
  assert.equal(isExecutionHistory({ items: {}, next_cursor: null }), false);
  assert.equal(isExecutionDetail({ execution_id: '1' }), false);
  assert.equal(isExecutionAttempts([]), true);
  assert.equal(isExecutionAttempts([{ attempt_id: '1' }]), false);
});

test('history/detail validators accept the implemented response shape and reject unsafe shapes', () => {
  const listItem = {
    execution_id: '9001', automation_id: 17, status: 'failed', trigger_type: 'manual',
    definition_version: 3, run_sequence: 8, triggered_at: '2026-07-01T00:00:00Z',
    created_at: '2026-07-01T00:00:00Z', started_at: null, finished_at: null,
    attempt_count: 1, max_attempts: 3, retry_of_execution_id: null,
    error_category: 'execution_failed', error_summary: 'The action failed.',
  };
  assert.equal(isExecutionHistory({ items: [listItem], next_cursor: 'signed' }), true);
  const detail = {
    ...listItem, available_at: '2026-07-01T00:00:00Z', automation_name_snapshot: null,
    action_snapshot: { action_type: 'record_activity' }, result_summary: null, retry_execution_id: null,
  };
  assert.equal(isExecutionDetail(detail), true);
  assert.equal(isExecutionDetail({ ...detail, action_snapshot: { leaked: { raw: true } } }), false);
  assert.equal(isExecutionAttempts([{ attempt_id: '1', attempt_number: 1, status: 'failed',
    started_at: '2026-07-01T00:00:00Z', finished_at: null, error_category: null,
    error_summary: null, result_summary: null }]), true);
});

test('new deliberate idempotency intents receive distinct UUIDs', () => {
  const firstIntent = createExecutionIdempotencyKey();
  const secondIntent = createExecutionIdempotencyKey();
  assert.match(firstIntent, /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i);
  assert.notEqual(firstIntent, secondIntent);
});

test('idempotency keys are retained for ambiguous failures and cleared only for completed/definitive requests', () => {
  const keys = new Map();
  const firstRequest = idempotencyKeyForIntent(keys, 'automation:17');
  assert.equal(idempotencyKeyForIntent(keys, 'automation:17'), firstRequest);
  // A transport failure has no HTTP status, so the same intent remains replayable.
  assert.equal(isDefinitiveHttpFailure(new TypeError('network unavailable')), false);
  assert.equal(idempotencyKeyForIntent(keys, 'automation:17'), firstRequest);
  assert.equal(isDefinitiveHttpFailure({ status: 503 }), true);
  finishIdempotencyIntent(keys, 'automation:17');
  const nextDeliberateRequest = idempotencyKeyForIntent(keys, 'automation:17');
  assert.notEqual(nextDeliberateRequest, firstRequest);
  finishIdempotencyIntent(keys, 'automation:17');
});

test('ambiguous idempotency intent survives page-local state loss through session storage', () => {
  const originalWindow = globalThis.window;
  const values = new Map();
  globalThis.window = { sessionStorage: {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
    removeItem: (key) => values.delete(key),
  } };
  try {
    const firstView = new Map();
    const key = idempotencyKeyForIntent(firstView, 'run', 'synapse:m2f:run:test');
    const reloadedView = new Map();
    assert.equal(idempotencyKeyForIntent(reloadedView, 'run', 'synapse:m2f:run:test'), key);
    finishIdempotencyIntent(reloadedView, 'run', 'synapse:m2f:run:test');
    assert.equal(values.has('synapse:m2f:run:test'), false);
  } finally {
    if (originalWindow === undefined) delete globalThis.window;
    else globalThis.window = originalWindow;
  }
});

test('duplicate action lock admits one request and releases in finally', () => {
  const lock = { current: false };
  assert.equal(acquireActionLock(lock), true);
  assert.equal(acquireActionLock(lock), false);
  releaseActionLock(lock);
  assert.equal(acquireActionLock(lock), true);
  releaseActionLock(lock);
});

test('202 is a new acceptance and 200 is an idempotent replay', () => {
  assert.equal(isIdempotentReplayStatus(202), false);
  assert.equal(isIdempotentReplayStatus(200), true);
});
