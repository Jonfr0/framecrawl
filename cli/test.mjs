import { test } from "node:test";
import assert from "node:assert/strict";
import { main } from "./cli.mjs";

const CLOUD = "https://api.framecrawl.com";
const RESULT = { url: "https://v.example/1", title: "T", platform: "youtube", source: "native-captions", cached: true, cost_cents: 0,
  segments: [{ start: 0, text: "hi" }], markdown: "# T\n\nhi" };

function mock(routes) {
  const calls = [];
  globalThis.fetch = async (url, init = {}) => {
    const path = url.replace(CLOUD, "").replace("http://local:8000", "");
    calls.push({ path, method: init.method || "GET", headers: init.headers || {}, body: init.body && JSON.parse(init.body) });
    const [status, body] = routes(path, calls.at(-1));
    return new Response(JSON.stringify(body), { status });
  };
  return calls;
}

function sink() { const s = { data: "", write(x) { s.data += x; } }; return s; }

test("key without --max-cents sends nothing", async () => {
  const calls = mock(() => [500, {}]);
  await assert.rejects(main(["https://v.example/1"], { FRAMECRAWL_API_KEY: "k" }, sink()), /spending cap/);
  assert.equal(calls.length, 0);
});

test("rejects zero or fractional caps", async () => {
  const calls = mock(() => [500, {}]);
  for (const c of ["0", "1.5", "abc"]) {
    await assert.rejects(main(["https://v.example/1", "--max-cents", c], { FRAMECRAWL_API_KEY: "k" }, sink()), /whole number/);
  }
  assert.equal(calls.length, 0);
});

test("no key uses anonymous free tier without auth header", async () => {
  const calls = mock(() => [200, RESULT]);
  const out = sink();
  await main(["https://v.example/1", "--max-cents", "50"], {}, out);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].path, "/v1/transcribe");
  assert.equal(calls[0].headers.Authorization, undefined);
  const json = JSON.parse(out.data);
  assert.equal(json.cost_cents, 0);
  assert.deepEqual(json.segments, [{ start: 0, text: "hi" }]);
  assert.equal(json.markdown, undefined);
});

test("key path uses a server-enforced batch cap and reports cost", async () => {
  let polls = 0;
  const calls = mock((path) => {
    if (path === "/v1/batch/jobs") return [202, { id: "job1", status: "queued" }];
    polls++;
    return [200, polls < 2 ? { status: "running" } : { status: "completed", spent_cents: 1,
      items: [{ status: "completed", billed_cents: 1, result: { ...RESULT, cost_cents: 1 } }] }];
  });
  const out = sink();
  await main(["https://v.example/1", "--max-cents", "25"], { FRAMECRAWL_API_KEY: "k" }, out);
  assert.equal(calls[0].body.spend_limit_cents, 25);
  assert.equal(calls[0].body.prefer_captions, true);
  assert.match(calls[0].body.idempotency_key, /^cli-/);
  assert.equal(calls[0].headers.Authorization, "Bearer k");
  assert.equal(JSON.parse(out.data).cost_cents, 1);
});

test("cap exceeded surfaces the server error", async () => {
  mock((path) => path === "/v1/batch/jobs" ? [202, { id: "j" }] : [200, { status: "failed", spent_cents: 0,
    items: [{ status: "failed", error: "Job spend limit would be exceeded." }] }]);
  await assert.rejects(main(["https://v.example/1", "--max-cents", "1"], { FRAMECRAWL_API_KEY: "k" }, sink()), /spend limit would be exceeded/);
});

test("self-hosted server goes direct and keeps the local key", async () => {
  const calls = mock(() => [200, RESULT]);
  await main(["https://v.example/1", "--server", "http://local:8000/"], { FRAMECRAWL_API_KEY: "local" }, sink());
  assert.equal(calls[0].path, "/v1/transcribe");
  assert.equal(calls[0].headers.Authorization, "Bearer local");
});

test("discover never sends the key", async () => {
  const calls = mock(() => [200, { count: 0, videos: [] }]);
  await main(["discover", "https://example.com"], { FRAMECRAWL_API_KEY: "k" }, sink());
  assert.equal(calls[0].headers.Authorization, undefined);
});

test("HTTP errors include a hint", async () => {
  mock(() => [429, { detail: "limit" }]);
  await assert.rejects(main(["https://v.example/1"], {}, sink()), /HTTP 429: limit\nRate limited/);
});
