import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolveAuthField } from '../src/features/auth/form-values.ts';

test('resolveAuthField prefers controlled React state when populated', () => {
  assert.equal(resolveAuthField('typed@example.com', 'autofill@example.com'), 'typed@example.com');
});

test('resolveAuthField falls back to FormData when Safari autofill bypassed onChange', () => {
  assert.equal(resolveAuthField('', 'safari@example.com'), 'safari@example.com');
  assert.equal(resolveAuthField('', null), '');
});

test('ThemeToggle applies local theme before patchSettings and ignores signed-out 401', () => {
  const source = readFileSync(new URL('../src/components/ui/theme-toggle.tsx', import.meta.url), 'utf8');
  const toggleIndex = source.indexOf('toggleTheme();');
  const patchIndex = source.indexOf('await patchSettings({ appearance: next });');
  assert.ok(toggleIndex > 0, 'expected toggleTheme() call');
  assert.ok(patchIndex > toggleIndex, 'toggleTheme() must run before awaiting patchSettings');
  assert.match(source, /err\.status === 401/);
});

test('ThemeProvider and layout sync document colorScheme and guard matchMedia', () => {
  const provider = readFileSync(new URL('../src/components/ui/theme-provider.tsx', import.meta.url), 'utf8');
  const layout = readFileSync(new URL('../src/app/layout.tsx', import.meta.url), 'utf8');
  assert.match(provider, /root\.style\.colorScheme = theme/);
  assert.match(provider, /media\.addListener/);
  assert.match(layout, /style\.colorScheme = isLight \? 'light' : 'dark'/);
});
