#!/usr/bin/env node
// Framecrawl CLI: timestamped transcripts as JSON. Never spends without an explicit cap.
import { parseArgs } from "node:util";
import { randomUUID } from "node:crypto";
import { readFileSync, realpathSync } from "node:fs";
import { pathToFileURL } from "node:url";

const VERSION = JSON.parse(readFileSync(new URL("./package.json", import.meta.url))).version;
const CLOUD = "https://api.framecrawl.com";

const HELP = `framecrawl ${VERSION} — timestamped video transcripts for agents and scripts

Usage
  npx framecrawl <video-url>              Transcribe one video, print JSON
  npx framecrawl discover <page-url>      List embedded videos on a page (free)

Options
  --max-cents <n>   Spending cap in US cents. Required with an API key.
  --markdown        Print Markdown instead of JSON
  --referer <url>   Page the video is embedded on, from discover
  --server <url>    Self-hosted Framecrawl server (default: Framecrawl Cloud)
  -h, --help        Show help
  -v, --version     Show version

Billing
  No FRAMECRAWL_API_KEY: free tier, captions only, 5 per day, never charged.
  With FRAMECRAWL_API_KEY: Framecrawl Cloud enforces --max-cents on the server.
  Without --max-cents the CLI stops before sending anything.

Examples
  npx framecrawl https://www.youtube.com/watch?v=jNQXAC9IVRw
  FRAMECRAWL_API_KEY=fc_live_... npx framecrawl https://vimeo.com/76979871 --max-cents 25
  npx framecrawl discover https://example.com/webinar

Docs: https://github.com/Jonfr0/framecrawl · Pricing: https://framecrawl.com/pricing/`;

class CliError extends Error {
  constructor(message, code = 1) { super(message); this.code = code; }
}

const hint = {
  400: "Use a public http(s) URL.",
  401: "Check FRAMECRAWL_API_KEY. Create a key at https://framecrawl.com/dashboard/#keys",
  402: "Raise --max-cents, top up your wallet or check your monthly limit.",
  409: "The video changed on the page. Run discover again.",
  429: "Rate limited. Wait and retry, or set FRAMECRAWL_API_KEY.",
};

async function call(base, path, { method = "GET", body, key } = {}) {
  const headers = { "User-Agent": `framecrawl-cli/${VERSION}` };
  if (body) headers["Content-Type"] = "application/json";
  if (key) headers.Authorization = `Bearer ${key}`;
  let res;
  try {
    res = await fetch(base + path, { method, headers, body: body && JSON.stringify(body), signal: AbortSignal.timeout(600_000) });
  } catch (err) {
    throw new CliError(`Could not reach ${base}: ${err.cause?.code || err.message}`);
  }
  const text = await res.text();
  let data;
  try { data = text ? JSON.parse(text) : {}; } catch { data = { detail: text.slice(0, 300) }; }
  if (!res.ok) {
    const detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail ?? data);
    throw new CliError(`HTTP ${res.status}: ${detail}${hint[res.status] ? `\n${hint[res.status]}` : ""}`);
  }
  return data;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function shape(r, fallbackCost = 0) {
  return {
    url: r.url ?? null,
    title: r.title ?? null,
    platform: r.platform ?? null,
    source: r.source ?? null,
    cached: Boolean(r.cached),
    duration_seconds: r.duration_seconds ?? null,
    cost_cents: r.cost_cents ?? fallbackCost,
    segments: (r.segments || []).map(({ start, text }) => ({ start, text })),
    markdown: r.markdown ?? "",
  };
}

async function transcribeCapped(base, key, item, maxCents) {
  const job = await call(base, "/v1/batch/jobs", {
    method: "POST",
    key,
    body: { items: [item], timestamps: true, prefer_captions: true, spend_limit_cents: maxCents, idempotency_key: `cli-${randomUUID()}` },
  });
  const deadline = Date.now() + 30 * 60_000;
  for (let wait = 1000; ; wait = Math.min(wait * 1.5, 10_000)) {
    const cur = await call(base, `/v1/batch/jobs/${job.id}`, { key });
    if (!["queued", "running"].includes(cur.status)) {
      const it = cur.items?.[0] || {};
      if (it.status !== "completed" || !it.result) {
        throw new CliError(`Transcription ${it.status || cur.status}: ${it.error || "no result"} (spent ${cur.spent_cents ?? 0}¢ of ${maxCents}¢)`);
      }
      return shape(it.result, it.billed_cents ?? cur.spent_cents ?? 0);
    }
    if (Date.now() > deadline) throw new CliError(`Still running after 30 minutes. Job id: ${job.id}`);
    await sleep(wait);
  }
}

export async function main(argv = process.argv.slice(2), env = process.env, out = process.stdout) {
  const { values: o, positionals } = parseArgs({
    args: argv,
    allowPositionals: true,
    options: {
      "max-cents": { type: "string" },
      markdown: { type: "boolean" },
      referer: { type: "string" },
      server: { type: "string" },
      help: { type: "boolean", short: "h" },
      version: { type: "boolean", short: "v" },
    },
  });
  if (o.version) return out.write(VERSION + "\n");
  if (o.help || positionals.length === 0) return out.write(HELP + "\n");

  const base = (o.server || env.FRAMECRAWL_SERVER || CLOUD).replace(/\/+$/, "");
  const cloud = base === CLOUD;
  const key = (env.FRAMECRAWL_API_KEY || "").trim();
  const [first, second] = positionals;

  if (first === "discover") {
    if (!second) throw new CliError("Usage: framecrawl discover <page-url>");
    const d = await call(base, "/v1/discover", { method: "POST", body: { url: second } });
    return out.write(JSON.stringify(d, null, 2) + "\n");
  }

  const url = first;
  if (!/^https?:\/\//i.test(url)) throw new CliError("Give a public http(s) video URL. See --help.");
  const item = { url, ...(o.referer && { referer: o.referer }) };
  let result;

  if (cloud && key) {
    if (o["max-cents"] === undefined) {
      throw new CliError(
        "With an API key, set a spending cap, e.g. --max-cents 25.\n" +
        "Captions usually cost 1¢. Speech recognition is billed per minute: https://framecrawl.com/pricing/\n" +
        "Nothing was sent.",
        2,
      );
    }
    const cap = Number(o["max-cents"]);
    if (!Number.isInteger(cap) || cap < 1) throw new CliError("--max-cents must be a whole number of at least 1.", 2);
    result = await transcribeCapped(base, key, item, cap);
  } else {
    if (cloud && o["max-cents"] !== undefined) process.stderr.write("No API key set: using the free tier, --max-cents ignored.\n");
    const r = await call(base, "/v1/transcribe", {
      method: "POST",
      key: cloud ? undefined : key || undefined,
      body: { ...item, format: "json", timestamps: true, prefer_captions: true },
    });
    result = shape(r, 0);
  }

  if (o.markdown) return out.write(result.markdown.trimEnd() + "\n");
  const { markdown, ...json } = result;
  out.write(JSON.stringify(json, null, 2) + "\n");
}

const isEntry = process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href;
if (isEntry) {
  main().catch((err) => {
    process.stderr.write(`framecrawl: ${err.message}\n`);
    process.exit(err.code || 1);
  });
}
