<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <img alt="Framecrawl" src="assets/banner-light.svg" width="760">
  </picture>
</p>

<h1 align="center">Video transcription API and MCP server</h1>

<p align="center">
  Turn public video links, podcasts and files into timestamped Markdown and JSON for AI agents.
</p>

<p align="center">
  <a href="https://github.com/Jonfr0/framecrawl/actions/workflows/ci.yml"><img src="https://github.com/Jonfr0/framecrawl/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111111" alt="MIT license"></a>
  <a href="docs/self-hosting.md"><img src="https://img.shields.io/badge/Python-3.12%2B-3776AB" alt="Python 3.12+"></a>
  <a href="https://github.com/Jonfr0/framecrawl/stargazers"><img src="https://img.shields.io/github/stars/Jonfr0/framecrawl?color=111111" alt="GitHub stars"></a>
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#mcp-setup">MCP setup</a> ·
  <a href="docs/api.md">REST API</a> ·
  <a href="docs/self-hosting.md">Self-hosting</a> ·
  <a href="#use-framecrawl-cloud">Framecrawl Cloud</a>
</p>

**Framecrawl** is an open-source transcription server you can run with Docker. It finds videos on web pages, reads English captions and falls back to Whisper when configured. Each segment has a start time, so a search result can link to the moment someone said it.

## Quickstart

With Docker Compose, run a complete example using the [included captions](examples/Launch.vtt). No account, model or API key required.

```bash
git clone https://github.com/Jonfr0/framecrawl.git
cd framecrawl
cp .env.example .env
docker compose up --build --wait
curl -fsS http://127.0.0.1:8000/v1/transcribe/file -F 'file=@examples/Launch.vtt'
```

The JSON response includes a `markdown` field you can save as a document:

```text
# Launch

[00:00] We launched the search API on Friday.
[00:04] The first customer indexed 300 interviews.
[00:09] Now every search result links back to the exact moment.
```

For search or retrieval, use `segments`. Each entry preserves the start time in seconds, including fractions.

```json
{ "start": 4.5, "text": "The first customer indexed 300 interviews." }
```

Prefer Python? [Run locally with a virtual environment](docs/self-hosting.md#local-python).

## Get a YouTube transcript

```bash
curl -fsS http://127.0.0.1:8000/v1/transcribe \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://www.youtube.com/watch?v=jNQXAC9IVRw"}'
```

Public links depend on platform access and caption availability. For audio, video uploads or links without usable captions, [configure a Whisper API or local faster-whisper](docs/self-hosting.md#speech-recognition). Repeat URL requests use a local SQLite cache.

| Start with | REST endpoint | MCP tool |
| --- | --- | --- |
| A web page with embedded videos | `POST /v1/discover` | `discover_videos` |
| A video, podcast episode or stream URL | `POST /v1/transcribe` | `transcribe_url` |
| A recording or WebVTT file | `POST /v1/transcribe/file` | REST only |
| The list of recognized platforms | `GET /v1/platforms` | `list_platforms` |

[API examples and response fields](docs/api.md) · [Python client](examples/transcribe.py) · [Interactive local docs](http://127.0.0.1:8000/docs)

## Agent skill

Install the [Framecrawl skill](skills/framecrawl/SKILL.md) in your project with the [skills CLI](https://skills.sh/):

```bash
npx skills add Jonfr0/framecrawl --skill framecrawl
```

The skill guides your agent through video selection, transcription and timestamped citations. Connect it to [your own server](#mcp-setup) or [Framecrawl Cloud](#use-framecrawl-cloud).

## MCP setup

### Cursor, VS Code and Grok Bot

The [Agent Plugins package](plugin.json) at the root of this repository bundles the [Framecrawl skill](skills/framecrawl/SKILL.md) with a [hosted MCP connection](mcp.json). It sends tool requests to Framecrawl Cloud. For local processing, use the self-hosted configuration below instead.

- **Cursor** — Add the HTTP server in [Cursor MCP settings](https://docs.grok.com/build/agents-window/mcp) with the JSON below. The plugin also includes the skill for selecting clips and citing quotes.
- **VS Code** — In the Agent Customizations editor, install a plugin from the Git source `https://github.com/Jonfr0/framecrawl`. For MCP only, run **MCP: Add Server**, choose **HTTP** and enter `https://framecrawl.com/mcp/`. [VS Code setup](https://code.visualstudio.com/docs/agent-customization/mcp-servers)
- **Grok Bot** — Open **Connect apps → Add a custom connector**. Name it Framecrawl, choose **Remote HTTPS**, enter `https://framecrawl.com/mcp/` and select **Add plugin**. [Grok Bot setup](https://docs.grok.com/grok-bot/computer-and-apps)

Choose one setup per client to avoid duplicate tools. Test it with “Use Framecrawl to list supported platforms, then stop.” This does not start a transcription. Sign in through the client when prompted. Keep keys out of chat.

[![Jonfr0/framecrawl MCP server](https://glama.ai/mcp/servers/Jonfr0/framecrawl/badges/score.svg)](https://glama.ai/mcp/servers/Jonfr0/framecrawl)
[![MCP Badge](https://lobehub.com/badge/mcp/jonfr0-framecrawl)](https://lobehub.com/mcp/jonfr0-framecrawl)

### Framecrawl Cloud (Streamable HTTP)

Connect to **`https://framecrawl.com/mcp/`** or merge this configuration into your MCP client. You can list the tools without signing in.

```json
{
  "mcpServers": {
    "framecrawl": { "type": "http", "url": "https://framecrawl.com/mcp/" }
  }
}
```

For metered requests, sign in with OAuth when prompted or set `Authorization: Bearer <key>` in your client's private settings. [Create a Cloud API key](https://framecrawl.com/dashboard/#keys) and check [pricing](https://framecrawl.com/pricing/) before transcribing.

### Self-hosted (Streamable HTTP)

After the [local quickstart](#quickstart), use [examples/mcp.json](examples/mcp.json) to connect to **`http://127.0.0.1:8000/mcp`** from the same machine. Keep Cloud credentials out of your local configuration.

### MCP tools, prompts and resources

- **Tools** — `discover_videos` finds clips on a page, `transcribe_url` returns a transcript, and `list_platforms` lists supported sources. Cloud also offers `get_balance`.
- **Prompts** — choose `summarize_transcript` for timestamped claims, `create_chapters` for a chapter list, or `extract_quotes` for short excerpts with context.
- **Resource** — attach `framecrawl://platforms` to give your agent a list of supported platform names and identifiers.

Listing tools, loading prompts and reading the resource are free. Transcribing media on Cloud may use credits. For a self-hosted server, build from the current source to use prompts and resources.

Try this with a public lecture or interview:

> Find the videos on this page and let me choose one. Transcribe it, then give me three key claims with a timestamp and a short supporting quote for each.

[Agent setup, authentication and connection test](docs/mcp.md)

## n8n

Install [n8n-nodes-framecrawl](https://www.npmjs.com/package/n8n-nodes-framecrawl) in self-hosted n8n. Try the [sample workflow](n8n/examples/discover.json) to find embedded videos without an API key. [Node setup and billing](n8n/README.md) covers captions, spending limits and retrieving transcripts.

## Make

Import the [podcast transcript blueprint](examples/make/podcast-transcript.blueprint.json) to transcribe one public episode with a spending limit and download the Markdown when the job finishes. See [Make setup](examples/make/README.md).

## Zapier

The [Zapier integration](zapier/README.md) finds videos on a page for free and transcribes a media URL with a required spending limit, then waits for the transcript.

## Command line

Get a timestamped transcript as JSON with one command. Without a key it uses Framecrawl Cloud's free caption tier. With a key it requires a spending cap, which the server enforces.

```bash
npx framecrawl https://www.youtube.com/watch?v=jNQXAC9IVRw
npx framecrawl discover https://example.com/webinar
npx framecrawl --server http://127.0.0.1:8000 https://example.com/talk.mp4
```

Prefer Python? Run the [PyPI package](https://pypi.org/project/framecrawl/) with Python 3.10 or later.

```bash
uvx framecrawl discover https://www.w3schools.com/html/html5_video.asp
```

[Node.js CLI](cli/README.md) · [Python CLI and billing rules](python/README.md)

## Use Framecrawl Cloud

To use the hosted API without Docker, [create a key](https://framecrawl.com/dashboard/#keys) and set `FRAMECRAWL_API_KEY` in your shell. This request may use wallet credit.

```bash
curl -fsS https://api.framecrawl.com/v1/transcribe \
  -H "Authorization: Bearer $FRAMECRAWL_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://www.youtube.com/watch?v=jNQXAC9IVRw","format":"json","timestamps":true,"prefer_captions":true}'
```

Check `cached` for a cache hit and `cost_cents` for the charge on each request. For remote MCP, connect to `https://framecrawl.com/mcp/` with an `Authorization: Bearer <key>` header. Use Cloud keys only with Framecrawl Cloud and local keys only with your own server.

[Cloud guide: choose a clip before spending, retries and errors](docs/cloud.md) · [Pricing](https://framecrawl.com/pricing/)

## FAQ

**Can I run Framecrawl without OpenAI?** Yes. Caption extraction and WebVTT conversion need no model. For speech recognition on your own hardware, install faster-whisper.

**Which sites work?** Framecrawl recognizes YouTube, TikTok, Instagram, Vimeo, Loom and more. Discovery scans static HTML for embedded players, direct media, HLS and DASH. Some sites require JavaScript or restrict downloads. Use media you have permission to process.

**Where does my data go?** The self-hosted server caches URL transcripts in SQLite. File uploads use temporary storage. If you configure a remote speech provider, it receives the media for transcription. [Deployment and privacy](docs/self-hosting.md)

## Contribute

A useful first contribution is a small, synthetic HTML fixture for a player Framecrawl misses. [Run the tests and open a pull request](CONTRIBUTING.md) or [report a bug](https://github.com/Jonfr0/framecrawl/issues/new/choose). Report security issues [privately](SECURITY.md).

If Framecrawl helped you build something, **[star the repo](https://github.com/Jonfr0/framecrawl)** so you can find it again.

[MIT license](LICENSE) · [Hosted version](https://framecrawl.com/)
