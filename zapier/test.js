const test = require('node:test');
const assert = require('node:assert');
const app = require('./index');

class ZError extends Error { constructor(message, type, status) { super(message); this.type = type; this.status = status; } }
const fakeZ = (responses) => {
  const calls = [];
  return {
    calls,
    errors: { Error: ZError, RefreshAuthError: class extends Error {} },
    generateCallbackUrl: () => 'https://hooks.zapier.com/callback/abc123',
    request: async (req) => { calls.push(req); return { data: responses.shift() }; },
  };
};
const transcribe = app.creates.transcribe.operation;

test('refuses to start without a positive whole-cent limit', async () => {
  for (const cap of [undefined, '', 0, -5, 1.5, 'abc']) {
    const z = fakeZ([]);
    await assert.rejects(transcribe.perform(z, { inputData: { url: 'https://example.com/a.mp3', spend_limit_cents: cap } }), /Spending Limit/);
    assert.equal(z.calls.length, 0);
  }
});

test('rejects non-public URLs before calling the API', async () => {
  const z = fakeZ([]);
  await assert.rejects(transcribe.perform(z, { inputData: { url: 'file:///etc/passwd', spend_limit_cents: 10 } }), /public HTTP/);
  assert.equal(z.calls.length, 0);
});

test('starts a capped job with a callback webhook and a stable idempotency key', async () => {
  const z = fakeZ([{ id: 'batch_abc', status: 'queued' }, { id: 'batch_abc', status: 'queued' }]);
  const bundle = { inputData: { url: 'https://example.com/a.mp3', spend_limit_cents: '25', referer: 'https://example.com/page' } };
  const out = await transcribe.perform(z, bundle);
  await transcribe.perform(z, bundle);
  assert.deepEqual(out, { job_id: 'batch_abc', status: 'queued' });
  const body = z.calls[0].body;
  assert.equal(body.spend_limit_cents, 25);
  assert.equal(body.webhook_url, 'https://hooks.zapier.com/callback/abc123');
  assert.ok(body.webhook_secret.length >= 16);
  assert.deepEqual(body.items, [{ url: 'https://example.com/a.mp3', referer: 'https://example.com/page' }]);
  assert.equal(body.idempotency_key, z.calls[1].body.idempotency_key);
});

test('resume returns the transcript for a completed job', async () => {
  const z = fakeZ([{ id: 'batch_abc', status: 'completed', spent_cents: 3, spend_limit_cents: 25,
    items: [{ url: 'https://example.com/a.mp3', status: 'completed', result: { title: 'Ep', markdown: '# Ep\n\n[00:00] Hi.', segments: [{ start: 0, text: 'Hi.' }] } }] }]);
  const out = await transcribe.performResume(z, { cleanedRequest: { job_id: 'batch_abc', status: 'completed' } });
  assert.equal(z.calls[0].url, 'https://api.framecrawl.com/v1/batch/jobs/batch_abc');
  assert.equal(out.markdown, '# Ep\n\n[00:00] Hi.');
  assert.equal(out.spent_cents, 3);
});

test('resume fails the step when the job did not complete', async () => {
  const z = fakeZ([{ id: 'batch_abc', status: 'failed', spent_cents: 0, items: [{ status: 'failed', error: 'No speech detected.' }] }]);
  await assert.rejects(transcribe.performResume(z, { cleanedRequest: { job_id: 'batch_abc' } }), /failed: No speech detected/);
});

test('resume ignores a callback without a valid job ID', async () => {
  const z = fakeZ([]);
  await assert.rejects(transcribe.performResume(z, { cleanedRequest: { job_id: '../keys' } }), /job ID/);
  assert.equal(z.calls.length, 0);
});

test('adds the API key only to Framecrawl requests', () => {
  const [add] = app.beforeRequest;
  const bundle = { authData: { api_key: 'fc_live_test' } };
  assert.equal(add({ url: 'https://api.framecrawl.com/v1/discover', headers: {} }, null, bundle).headers.Authorization, 'Bearer fc_live_test');
  assert.equal(add({ url: 'https://evil.example/x', headers: {} }, null, bundle).headers.Authorization, undefined);
});
