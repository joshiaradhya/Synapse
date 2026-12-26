import test from 'node:test';
import assert from 'node:assert/strict';
import { isSafeResearchUrl } from '../src/lib/research-url.ts';
test('accepts HTTPS URL and empty optional URL', () => { assert.equal(isSafeResearchUrl('https://example.org/paper'), true); assert.equal(isSafeResearchUrl('  '), true); });
test('rejects unsafe and malformed URL values', () => { for (const v of ['javascript:alert(1)', 'data:text/html,hi', 'file:///tmp/x', 'http://example.org', 'https://', 'https://bad host', 'https://u:p@example.org']) assert.equal(isSafeResearchUrl(v), false, v); });
