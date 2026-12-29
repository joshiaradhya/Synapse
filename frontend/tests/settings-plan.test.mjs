import test from 'node:test';
import assert from 'node:assert/strict';
import { describeAiPlan } from '../src/features/settings/plan-summary.ts';

test('describeAiPlan formats active Personal plan cleanly', () => {
  assert.deepEqual(
    describeAiPlan({ plan: 'personal', subscription_status: 'active', subscription_expires_at: null }),
    { planLabel: 'Personal (free)', expiryLabel: null, statusLabel: 'Active' },
  );
});

test('describeAiPlan formats active Student plan with end date', () => {
  const expiresAt = '2027-06-15T00:00:00+00:00';
  const result = describeAiPlan({ plan: 'student', subscription_status: 'active', subscription_expires_at: expiresAt });
  assert.equal(result.planLabel, 'Student');
  assert.equal(result.expiryLabel, `ends ${new Date(expiresAt).toLocaleDateString()}`);
  assert.equal(result.statusLabel, 'Active Student access');
});

test('describeAiPlan keeps Personal fallback clear when prior Student access expired', () => {
  const expiresAt = '2026-01-10T00:00:00+00:00';
  const result = describeAiPlan({ plan: 'personal', subscription_status: 'expired', subscription_expires_at: expiresAt });
  assert.equal(result.planLabel, 'Personal (free)');
  assert.equal(result.expiryLabel, null);
  assert.equal(
    result.statusLabel,
    `Personal active (prior Student access expired on ${new Date(expiresAt).toLocaleDateString()})`,
  );
});

test('describeAiPlan keeps Personal fallback clear when prior Student access was revoked', () => {
  const result = describeAiPlan({ plan: 'personal', subscription_status: 'revoked', subscription_expires_at: '2027-06-15T00:00:00+00:00' });
  assert.equal(result.planLabel, 'Personal (free)');
  assert.equal(result.expiryLabel, null);
  assert.equal(result.statusLabel, 'Personal active (prior Student access revoked)');
});
