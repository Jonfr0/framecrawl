<h1 align="center">
  <a href="https://framecrawl.com">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="assets/banner-light.svg">
      <img alt="Framecrawl — Video & Audio Transcription API and MCP Server built for the AI era" src="assets/banner-light.svg" width="760">
    </picture>
  </a>
</h1>

<p align="center">
  <strong>Video transcription API and MCP server for AI agents.</strong><br>
  YouTube, TikTok, Instagram, webpages, HLS/DASH streams and podcasts → timestamped Markdown and JSON.
</p>

<p align="center">
  <a href="https://github.com/Jonfr0/framecrawl/actions/workflows/ci.yml"><img src="https://github.com/Jonfr0/framecrawl/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/Jonfr0/framecrawl/stargazers"><img src="https://img.shields.io/github/stars/Jonfr0/framecrawl?style=flat&color=111111" alt="GitHub stars"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111111" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-111111?logo=python&logoColor=white" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/MCP-ready-111111" alt="MCP ready">
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#mcp-setup">MCP</a> ·
  <a href="#api-reference">API</a> ·
  <a href="#configuration">Config</a> ·
  <a href="https://framecrawl.com">Cloud</a>
</p>

Framecrawl turns public video links and webpages into LLM-ready Markdown and JSON. It replaces the usual mix of `yt-dlp`, `ffmpeg`, scrapers, and Whisper scripts with one REST API and one MCP server for AI agents.

## Features

- **MCP server for AI agents.** `discover_videos`, `transcribe_url` and `list_platforms` over Streamable HTTP. Works with Claude Code, Cursor, Windsurf and any MCP client.
- **Captions first.** Uses native subtitles when they exist, so most transcripts cost nothing and return in under a second.
- **Finds videos on any page.** `/v1/discover` pulls MP4, HLS, DASH, Vimeo, Wistia, Loom and Bunny players out of landing pages and funnels.
- **Your choice of speech-to-text.** Any OpenAI-compatible Whisper API, or fully offline with `faster-whisper`.
- **Cached.** Repeat URLs come back from SQLite in milliseconds.
- **Safe by default.** SSRF and DNS-rebinding guards, checked redirects, and capped uploads.

---

## Quickstart

### Option 1 — Docker Compose (recommended)

Includes Framecrawl + the YouTube PO-token sidecar (`bgutil-provider`):

```bash
git clone https://github.com/Jonfr0/framecrawl.git
cd framecrawl
cp .env.example .env
# Add OPENAI_API_KEY (or leave blank for native captions / local faster-whisper)
docker compose up -d
```

Test it:

```bash
curl -s http://localhost:8000/v1/transcribe \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}'
```

### Option 2 — Local Python

Requires Python 3.12+ and `ffmpeg` on `PATH`:

```bash
git clone https://github.com/Jonfr0/framecrawl.git
cd framecrawl
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn api.server:app --host 127.0.0.1 --port 8000
```

---

## MCP Setup

Framecrawl serves a Streamable HTTP MCP endpoint at `http://localhost:8000/mcp`. Drop this into **Claude Code**, **Cursor**, **Windsurf**, or any MCP-compatible AI agent:

```json
{
  "mcpServers": {
    "framecrawl": {
      "type": "http",
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_FRAMECRAWL_API_KEY"
      }
    }
  }
}
```

> Remove `headers` if `FRAMECRAWL_API_KEY` is left unset in `.env`.

### Available MCP Tools

| Tool | Description |
| :--- | :--- |
| `discover_videos` | Scan a public webpage URL and list embedded videos, HLS/DASH streams, and players. |
| `transcribe_url` | Transcribe a public video, webpage, stream, or podcast URL into timestamped Markdown or JSON. |
| `list_platforms` | List supported video and audio platforms. |

---

## API Reference

Interactive OpenAPI docs are available at `http://localhost:8000/docs` when running locally.

### `POST /v1/transcribe`

Transcribe a video, stream, or webpage URL.

```bash
curl -s http://localhost:8000/v1/transcribe \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://vimeo.com/76979871",
    "format": "markdown",
    "timestamps": true,
    "prefer_captions": true
  }'
```

### `POST /v1/discover`

Find playable video candidates on a webpage before transcribing.

```bash
curl -s http://localhost:8000/v1/discover \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com/webinar"}'
```

### `POST /v1/transcribe/file`

Upload a local audio or video file (streamed up to `FRAMECRAWL_MAX_UPLOAD_MB`, default 100 MB).

```bash
curl -s http://localhost:8000/v1/transcribe/file \
  -F "file=@recording.mp3" \
  -F "timestamps=true"
```

### `GET /health` · `GET /v1/platforms`

Health check and supported platform list.

---

## Supported Sources

- **Video platforms:** YouTube, Vimeo, Loom, Wistia, TikTok, Instagram, Facebook, X (Twitter), Twitch, Reddit, Dailymotion, Bilibili, Streamable, Rumble, Google Drive
- **Web & streams:** Embedded HTML5 `<video>`, HLS (`.m3u8`), DASH (`.mpd`), Bunny Stream, Cloudflare Stream, Vidalytics, Vturb, generic webpages (`/v1/discover`)
- **Audio & files:** Podcast RSS feeds, direct `.mp3`/`.mp4`/`.wav`/`.m4a` URLs, local file uploads

---

## Configuration

See [`.env.example`](.env.example) for all options:

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `FRAMECRAWL_API_KEY` | *(empty)* | Require `Authorization: Bearer <key>` on API and MCP routes. |
| `OPENAI_API_KEY` | *(empty)* | OpenAI-compatible Whisper API key (falls back to `faster-whisper` if installed). |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Custom Whisper-compatible endpoint. |
| `WHISPER_MODEL` | `whisper-1` | Model name (`whisper-1` for API, or `base`/`small`/`medium` for `faster-whisper`). |
| `FRAMECRAWL_PROXY_URLS` | *(empty)* | Comma-separated residential/ISP proxies rotated round-robin for `yt-dlp`. |
| `FRAMECRAWL_COOKIES_FILE` | *(empty)* | Path to Netscape-format `cookies.txt` for authenticated extraction. |
| `FRAMECRAWL_POT_SERVER_URL` | *(empty)* | YouTube PO-token sidecar URL (preconfigured in `docker-compose.yml`). |
| `FRAMECRAWL_MAX_UPLOAD_MB` | `100` | Maximum upload size for `/v1/transcribe/file`. |
| `FRAMECRAWL_CACHE_DB` | `framecrawl_cache.db` | SQLite cache file path. |

---

## Security

- **Public-network-only outbound requests:** `validate_public_url`, `SafeRedirectHandler`, and `public_network_only` block loopback, private, link-local, carrier-grade NAT (`100.64.0.0/10`), and cloud metadata IPs — including across redirects and DNS rebinding.
- **Bounded I/O:** Webpage discovery caps wire and decompressed HTML at 4 MiB; file uploads stream in 1 MiB chunks and abort immediately with `413` if `FRAMECRAWL_MAX_UPLOAD_MB` is exceeded.
- **Log redaction:** Signed query strings, credentials, and referrer paths are scrubbed before error messages are raised.
- **Disclosure:** Found a vulnerability? See [SECURITY.md](SECURITY.md).

---

Don't want to run proxies and GPUs yourself? [Framecrawl Cloud](https://framecrawl.com) is the hosted version.

---

## Star History

<a href="https://www.star-history.com/#Jonfr0/framecrawl&Date">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=Jonfr0/framecrawl&type=Date&theme=dark" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=Jonfr0/framecrawl&type=Date" />
   <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=Jonfr0/framecrawl&type=Date" />
 </picture>
</a>

---

## License

MIT — see [LICENSE](LICENSE).
