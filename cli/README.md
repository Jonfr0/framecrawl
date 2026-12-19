# framecrawl

Timestamped video transcripts as JSON, from one command. Works with YouTube links, podcasts, direct media files and videos embedded on web pages.

```bash
npx framecrawl https://www.youtube.com/watch?v=jNQXAC9IVRw
```

```json
{
  "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
  "title": "Me at the zoo",
  "platform": "youtube",
  "source": "native-captions",
  "cached": true,
  "duration_seconds": 19,
  "cost_cents": 0,
  "segments": [
    { "start": 1.2, "text": "All right, so here we are, in front of the elephants" }
  ]
}
```

Requires Node.js 18.17 or later. No dependencies.

## It never spends without a cap

- **No API key:** free tier. Captions only, 5 transcripts a day, never charged.
- **With `FRAMECRAWL_API_KEY`:** you must pass `--max-cents`. Framecrawl Cloud enforces the cap on the server, so a run can't cost more than the cap. Without `--max-cents` the CLI exits before sending anything.

```bash
export FRAMECRAWL_API_KEY=fc_live_...   # https://framecrawl.com/dashboard/#keys
npx framecrawl https://example.com/podcast.mp3 --max-cents 25
```

Every result includes `cached` and `cost_cents`. See [pricing](https://framecrawl.com/pricing/).

## Find videos on a page first

Discovery is free and needs no key.

```bash
npx framecrawl discover https://example.com/webinar
```

Pick a candidate, then pass its `url` and `referer`:

```bash
npx framecrawl "<candidate url>" --referer "<candidate referer>" --max-cents 25
```

## Options

| Option | Purpose |
| --- | --- |
| `--max-cents <n>` | Spending cap in US cents. Required with an API key. |
| `--markdown` | Print Markdown instead of JSON. |
| `--referer <url>` | Page the video is embedded on, from `discover`. |
| `--server <url>` | Use a [self-hosted Framecrawl server](https://github.com/Jonfr0/framecrawl) instead of Cloud. Also `FRAMECRAWL_SERVER`. |

Exit code 0 on success, 1 on errors, 2 when the spending cap is missing or invalid.

## For AI agents

Use it from any agent that can run shell commands. For tools inside an MCP client, connect to `https://framecrawl.com/mcp/` instead. See the [Cloud guide](https://github.com/Jonfr0/framecrawl/blob/main/docs/cloud.md).

Only process media you have permission to use.

MIT License
