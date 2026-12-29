import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { withNoStore } from '../src/lib/server/cache-headers.ts';

test('withNoStore sets Cache-Control: no-store for success and error responses', () => {
  for (const status of [200, 400, 401, 403, 422, 502]) {
    const response = new Response(JSON.stringify({ ok: status < 400 }), {
      status,
      headers: { 'Cache-Control': 'public, max-age=3600' },
    });
    const updated = withNoStore(response);
    assert.equal(updated, response);
    assert.equal(updated.headers.get('cache-control'), 'no-store');
  }
});

test('login, logout, session, and google auth BFF routes wrap every response return with withNoStore', () => {
  for (const routePath of [
    new URL('../src/app/api/auth/login/route.ts', import.meta.url),
    new URL('../src/app/api/auth/logout/route.ts', import.meta.url),
    new URL('../src/app/api/auth/session/route.ts', import.meta.url),
    new URL('../src/app/api/auth/google/start/route.ts', import.meta.url),
    new URL('../src/app/api/auth/google/callback/route.ts', import.meta.url),
  ]) {
    const source = readFileSync(routePath, 'utf8');
    assert.match(source, /import\s+\{\s*withNoStore\s*\}\s+from\s+"@\/lib\/server\/cache-headers"/);
    const returns = [...source.matchAll(/^\s*return\s+(.+);$/gm)].map((match) => match[1].trim());
    assert.ok(returns.length > 0, `expected return statements in ${routePath.pathname}`);
    for (const expr of returns) {
      assert.ok(
        expr.startsWith('withNoStore(') || expr === 'response' || expr === 'res' || expr.startsWith('failed('),
        `unexpected unwrapped return in ${routePath.pathname}: ${expr}`,
      );
    }
    if (returns.includes('response')) {
      assert.match(source, /const response = withNoStore\(/);
    }
    if (returns.includes('res')) {
      assert.match(source, /const res = withNoStore\(/);
    }
    if (returns.some((expr) => expr.startsWith('failed('))) {
      assert.match(source, /function failed\([\s\S]*?const response = withNoStore\(/);
    }
  }
});
