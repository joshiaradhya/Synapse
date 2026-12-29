import test from 'node:test';
import assert from 'node:assert/strict';
import { googleOAuthConfig, signGoogleState, verifyGoogleState } from '../src/lib/server/google-oauth.ts';

const names = [
  'SYNAPSE_GOOGLE_CLIENT_ID',
  'SYNAPSE_GOOGLE_CLIENT_SECRET',
  'SYNAPSE_GOOGLE_REDIRECT_URI',
  'NODE_ENV',
];

function withEnv(values, callback) {
  const previous = Object.fromEntries(names.map((name) => [name, process.env[name]]));
  for (const name of names) delete process.env[name];
  Object.assign(process.env, values);
  try { callback(); }
  finally {
    for (const name of names) {
      if (previous[name] === undefined) delete process.env[name];
      else process.env[name] = previous[name];
    }
  }
}

test('Google OAuth config is unavailable until every server-only value is supplied', () => {
  withEnv({}, () => assert.equal(googleOAuthConfig(), null));
});

test('Google OAuth config accepts the exact local BFF callback URI', () => {
  withEnv({
    SYNAPSE_GOOGLE_CLIENT_ID: 'test-client-id',
    SYNAPSE_GOOGLE_CLIENT_SECRET: 'test-client-secret',
    SYNAPSE_GOOGLE_REDIRECT_URI: 'http://127.0.0.1:3000/api/auth/google/callback',
    NODE_ENV: 'development',
  }, () => assert.equal(googleOAuthConfig().redirectUri, 'http://127.0.0.1:3000/api/auth/google/callback'));
});

test('Google OAuth config rejects unsafe production or unrelated redirect URIs', () => {
  withEnv({
    SYNAPSE_GOOGLE_CLIENT_ID: 'test-client-id',
    SYNAPSE_GOOGLE_CLIENT_SECRET: 'test-client-secret',
    SYNAPSE_GOOGLE_REDIRECT_URI: 'http://synapse.example/api/auth/google/callback',
    NODE_ENV: 'production',
  }, () => assert.equal(googleOAuthConfig(), null));
  withEnv({
    SYNAPSE_GOOGLE_CLIENT_ID: 'test-client-id',
    SYNAPSE_GOOGLE_CLIENT_SECRET: 'test-client-secret',
    SYNAPSE_GOOGLE_REDIRECT_URI: 'https://synapse.example/other/callback',
    NODE_ENV: 'production',
  }, () => assert.equal(googleOAuthConfig(), null));
});

test('Google OAuth state cookie binds returned state, nonce, and PKCE verifier', () => {
  const state = 'state-value';
  const nonce = 'nonce-value';
  const verifier = 'pkce-verifier';
  const clientSecret = 'server-only-placeholder';
  const signedCookie = `${state}.${signGoogleState(state, nonce, verifier, clientSecret)}`;
  assert.equal(verifyGoogleState(state, signedCookie, nonce, verifier, clientSecret), true);
  assert.equal(verifyGoogleState('other-state', signedCookie, nonce, verifier, clientSecret), false);
  assert.equal(verifyGoogleState(state, signedCookie, 'other-nonce', verifier, clientSecret), false);
  assert.equal(verifyGoogleState(state, signedCookie, nonce, 'other-verifier', clientSecret), false);
});
