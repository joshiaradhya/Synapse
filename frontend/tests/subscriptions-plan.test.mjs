import test from 'node:test';
import assert from 'node:assert/strict';
import { getPlanDisplayMeta } from '../src/features/subscriptions/plan-display.ts';

const personalItem = { plan: 'personal', billing_model: 'free', verification_required: false };
const studentItem = { plan: 'student', billing_model: 'paid_beta_unavailable', verification_required: false };

test('Personal account highlights Personal as current and Student as unavailable in beta', () => {
  const usage = { plan: 'personal', subscription_status: 'active' };
  const personal = getPlanDisplayMeta(personalItem, usage);
  const student = getPlanDisplayMeta(studentItem, usage);
  assert.equal(personal.isCurrent, true);
  assert.equal(personal.badgeLabel, 'Current plan');
  assert.equal(personal.priceLabel, 'Free');
  assert.equal(student.isCurrent, false);
  assert.equal(student.badgeLabel, 'Unavailable in beta');
  assert.equal(student.priceLabel, 'Low-cost paid (pricing TBD)');
  assert.match(student.availabilityNote, /without student verification/i);
  assert.match(student.availabilityNote, /unavailable during beta/i);
});

test('Active Student account highlights Student as current and Personal as fallback', () => {
  const usage = { plan: 'student', subscription_status: 'active' };
  const personal = getPlanDisplayMeta(personalItem, usage);
  const student = getPlanDisplayMeta(studentItem, usage);
  assert.equal(personal.isCurrent, false);
  assert.equal(personal.badgeLabel, 'Fallback plan');
  assert.equal(student.isCurrent, true);
  assert.equal(student.badgeLabel, 'Current plan');
});

test('Revoked and expired Student fallbacks show Personal as current', () => {
  for (const status of ['revoked', 'expired']) {
    const usage = { plan: 'personal', subscription_status: status };
    assert.equal(getPlanDisplayMeta(personalItem, usage).isCurrent, true);
    assert.equal(getPlanDisplayMeta(personalItem, usage).badgeLabel, 'Current plan');
    assert.equal(getPlanDisplayMeta(studentItem, usage).isCurrent, false);
    assert.equal(getPlanDisplayMeta(studentItem, usage).badgeLabel, 'Unavailable in beta');
  }
});
