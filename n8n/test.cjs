const test = require('node:test');
const assert = require('node:assert/strict');
const { Framecrawl } = require('./dist/nodes/Framecrawl/Framecrawl.node');
const { FramecrawlApi } = require('./dist/credentials/FramecrawlApi.credentials');

const node = new Framecrawl();
const url = 'https://example.com/video';
const base = 'https://api.framecrawl.com/v1';
function run(params, keepGoing = false) {
  const calls = [];
  const ctx = {
    getInputData: () => params.map(() => ({ json: {} })),
    getNodeParameter: (key, i, fallback) => params[i][key] ?? fallback,
    getNode: () => ({ id: 'node-id', name: 'Framecrawl' }),
    getExecutionId: () => 'execution-id',
    evaluateExpression: () => 0,
    continueOnFail: () => keepGoing,
    helpers: {
      httpRequest: async req => { calls.push(req); return { count: 2 }; },
      httpRequestWithAuthentication: async (name, req) => {
        assert.equal(name, 'framecrawlApi');
        calls.push(req);
        return { id: 'batch_abc', status: 'queued' };
      },
    },
  };
  return { calls, result: node.execute.call(ctx) };
}
test('connection test uses a free ping', () => {
  const cred = new FramecrawlApi();
  assert.equal(cred.test.request.body.method, 'ping');
  assert.match(cred.authenticate.properties.headers.Authorization, /Bearer/);
});
test('discovery and free captions never send credentials', async () => {
  const { calls, result } = run([{ operation: 'discover', url }, { operation: 'captions', url }]);
  assert.deepEqual((await result)[0].map(x => x.pairedItem.item), [0, 1]);
  assert.deepEqual(calls.map(x => x.url), [base + '/discover', base + '/transcribe']);
  assert.ok(calls.every(x => x.headers === undefined));
  assert.equal(calls[1].body.prefer_captions, true);
});
test('refuse missing, zero, fractional and negative spending limits', async () => {
  for (const maxCents of [undefined, 0, 0.1, -1, '3']) {
    const { calls, result } = run([{ operation: 'start', url, maxCents }]);
    await assert.rejects(result, /positive whole number/);
    assert.equal(calls.length, 0);
  }
});
test('one capped job per item, stable on retries and distinct across items', async () => {
  const item = { operation: 'start', url, maxCents: 3, options: { referer: 'https://example.com' } };
  const { calls, result } = run([item, item]);
  await result;
  assert.equal(calls[0].body.spend_limit_cents, 3);
  assert.deepEqual(calls[0].body.items, [{ url, referer: item.options.referer }]);
  assert.notEqual(calls[0].body.idempotency_key, calls[1].body.idempotency_key);
  const retry = run([item]);
  await retry.result;
  assert.equal(calls[0].body.idempotency_key, retry.calls[0].body.idempotency_key);
});
test('job lookup validates the ID and honors continue on fail', async () => {
  const { calls, result } = run([{ operation: 'get', jobId: 'batch_../x' }, { operation: 'get', jobId: 'batch_123' }], true);
  const [results] = await result;
  assert.match(results[0].json.error, /job ID/);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].method, 'GET');
  assert.equal(calls[0].url, base + '/batch/jobs/batch_123');
});
