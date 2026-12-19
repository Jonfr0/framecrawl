# Get timestamped quotes from one video with Framecrawl Cloud

For local deployments see [self-hosted MCP](mcp.md) and [REST](api.md). The hosted service uses a separate account and wallet. A local key belongs only on your own server.

## Connect a remote MCP client

Choose Streamable HTTP and enter https://framecrawl.com/mcp/ including the last slash. Create a key at https://framecrawl.com/dashboard/#keys and use the client's secret store to set the Authorization header to Bearer, a space, then the key. Keep it out of chat. If the client cannot set a private header, use REST.

Call list_platforms to check connectivity and get_balance to verify authentication. A successful tool list alone proves no account access. Check both JSON-RPC errors and result.isError before reading result.content[0].text. For JSON output parse that text as JSON.

## Choose a clip before spending

1. For a public page, call discover_videos with its url. Scans are free. Inspect status and videos. An empty result means no video was found. A blocked or timed-out scan is inconclusive. Ask for the direct clip link. With partial results, explain what may be missing.
2. Show candidate titles and providers. The same player can expose multiple formats. Ask the user to select one. Avoid sharing signed media URLs.
3. Check https://framecrawl.com/pricing/ and confirm the cost is acceptable. A preference for captions allows paid speech fallback. A strict budget requires a separate spending control.
4. Call transcribe_url once with the selected url, its referer, its id as candidate_id, the original page_url, format "json", timestamps true, prefer_captions true and a unique idempotency_key. Reuse that key only for an identical retry. On 409, rediscover and confirm the replacement before creating a new request.
5. For a direct YouTube video skip discovery. Example tool arguments for a user-approved link follow.

```json
{"url":"https://www.youtube.com/watch?v=jNQXAC9IVRw","format":"json","timestamps":true,"prefer_captions":true}
```

## REST alternative for one approved URL

Set FRAMECRAWL_API_KEY privately and VIDEO_URL to a public video you have permission to process. This can spend wallet credit. Run with Node.js 22+.

```js
const {FRAMECRAWL_API_KEY, VIDEO_URL} = process.env
if (!FRAMECRAWL_API_KEY || !VIDEO_URL) throw Error("Set credentials and a video URL first")
const r = await fetch("https://api.framecrawl.com/v1/transcribe", {
  method: "POST",
  headers: {"Content-Type": "application/json", Authorization: "Bearer " + FRAMECRAWL_API_KEY},
  body: JSON.stringify({url: VIDEO_URL, format: "json", timestamps: true, prefer_captions: true})
})
if (!r.ok) throw Error("Framecrawl HTTP " + r.status)
const {source, cached, cost_cents, segments} = await r.json()
console.log({source, cached, cost_cents})
for (const {start, text} of segments) console.log(start, text)
```

For 401 check the private header. For 402 check credit and spending limits. For 429 wait before retrying. Empty segments provide no quotes. Use the start time in seconds and exact text of each chosen segment. Keep any interpretation separate. Framecrawl returns the transcript. The assistant selects and explains quotes.
