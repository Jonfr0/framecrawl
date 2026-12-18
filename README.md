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
  <strong>Open-source video &amp; audio transcription API and MCP server — built for the AI era and AI agents.</strong><br>
  Turn any YouTube, TikTok, Instagram, webpage, HLS/DASH stream, or podcast into timestamped Markdown and JSON.
</p>

<p align="center">
  <a href="https://github.com/Jonfr0/framecrawl/actions/workflows/ci.yml"><img src="https://github.com/Jonfr0/framecrawl/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/MCP-2025--03--26-111111" alt="MCP 2025-03-26">
  <img src="https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white" alt="Docker ready">
  <a href="https://www.star-history.com/#Jonfr0/framecrawl&Date"><img src="https://img.shields.io/badge/Star%20History-Jonfr0%2Fframecrawl-orange" alt="Star History"></a>
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> &middot;
  <a href="#mcp-setup">MCP for AI Agents</a> &middot;
  <a href="#architecture">Architecture</a> &middot;
  <a href="#api-reference">API Reference</a> &middot;
  <a href="#supported-sources">Supported Sources</a> &middot;
  <a href="#faq">FAQ</a> &middot;
  <a href="https://framecrawl.com">Framecrawl Cloud</a>
</p>

<p align="center">
  <img src="assets/demo.gif" alt="Framecrawl product demo: video to timestamped transcript for AI agents" width="760"><br>
  <sub><a href="assets/demo.mp4">Watch full MP4 demo</a></sub>
</p>

---

**Framecrawl** is an open-source video-to-text and audio transcription engine **built for the AI era and AI agents**. Instead of stitching together `yt-dlp`, `ffmpeg`, webpage scrapers, and Whisper scripts, Framecrawl gives AI assistants, RAG pipelines, and developers a single REST API and Streamable HTTP MCP server that turns any public video link or webpage into LLM-ready Markdown and JSON.

## Why Framecrawl?

- **Built for AI agents (`/mcp`):** Native Streamable HTTP MCP server (`2025-03-26`) exposing `discover_videos`, `transcribe_url`, and `list_platforms` for Claude Code, Cursor, Windsurf, Hermes Agent, and custom LLM workflows.
- **Caption-first extraction:** Checks for native subtitles before downloading audio — returning transcripts in under a second with zero GPU or Whisper API cost when captions exist.
- **Webpage video discovery (`/v1/discover`):** Scans landing pages, sales funnels, and docs (ClickFunnels, GoHighLevel, Kajabi, custom HTML5) to surface MP4, HLS (`.m3u8`), DASH (`.mpd`), Vimeo, Wistia, Loom, Bunny, and Vidalytics streams.
- **Flexible speech-to-text:** Bring any OpenAI-compatible Whisper API (`OPENAI_API_KEY` / `OPENAI_BASE_URL`) or run completely offline with `faster-whisper`.
- **SQLite transcript cache:** Repeated URLs return in milliseconds with `cached: true`.
- **SSRF & DNS-rebinding hardened:** Validates public URLs, re-checks every redirect hop (`SafeRedirectHandler`), guards `socket.getaddrinfo`, caps HTML decompression at 4 MiB, and streams uploads under configurable size limits.

---

## Product Overview

<p align="center">
  <img src="assets/hero.png" alt="Framecrawl interface: paste a video or webpage link to get a timestamped transcript" width="760">
</p>

<p align="center">
  <img src="assets/tools.png" alt="21+ supported video and audio platforms including YouTube, Instagram, TikTok, Vimeo, Loom, Wistia, and HLS streams" width="760">
</p>

<p align="center">
  <img src="assets/ai-agents.png" alt="Framecrawl API code examples in Node.js, Python, and cURL alongside 12 supported AI agents" width="760">
</p>

---

## Architecture

```mermaid
flowchart LR
    Client["AI Agent / MCP / REST Client"] --> Auth["Bearer Auth + SSRF Guard"]
    Auth --> Discover["/v1/discover<br/>HTML &amp; Embed Scanner"]
    Auth --> Transcribe["/v1/transcribe<br/>&amp; /v1/transcribe/file"]
    Transcribe --> Cache{"SQLite Cache"}
    Cache -- Hit --> Out["Timestamped Markdown / JSON"]
    Cache -- Miss --> Captions["Caption-First Probe (VTT)"]
    Captions -- Found --> Out
    Captions -- Missing --> YtDlp["yt-dlp + Proxy Pool + PO Token"]
    YtDlp --> STT["Whisper API or faster-whisper"]
    STT --> Out
```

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

## Self-Hosted vs. Framecrawl Cloud

| | Self-Hosted (MIT) | [Framecrawl Cloud](https://framecrawl.com) |
| :--- | :--- | :--- |
| **Setup** | Docker / Python | Instant API key &amp; hosted MCP |
| **Proxies &amp; bot bypass** | Bring your own (`FRAMECRAWL_PROXY_URLS`) | Managed residential proxies &amp; fallbacks |
| **GPU transcription** | Bring your own Whisper API or local CPU/GPU | Managed Parakeet / Whisper GPU fleet |
| **Batch jobs &amp; dashboard** | Single-request API + MCP | Durable Cloud Batch, web UI, usage logs |

---

## FAQ

### What is Framecrawl?
Framecrawl is an open-source video and audio transcription API and MCP server built for the AI era. It extracts native captions or runs Whisper transcription from YouTube, TikTok, Instagram, podcasts, HLS/DASH streams, and arbitrary webpages, returning timestamped Markdown or JSON.

### Why is Framecrawl built for AI agents?
AI agents need structured, token-efficient text — not raw video files. Framecrawl exposes a native Streamable HTTP MCP server (`/mcp`) with `discover_videos` and `transcribe_url`, returns clean timestamped Markdown ready for LLM context windows, and caches results in SQLite so repeated lookups are instant.

### How is Framecrawl different from running yt-dlp and Whisper manually?
Framecrawl combines webpage video discovery (`/v1/discover`), caption-first extraction, automatic `yt-dlp` fallback with proxy rotation and YouTube PO-token support, Whisper API / `faster-whisper` transcription, SQLite caching, and SSRF protection into one production-ready FastAPI service.

### Can I self-host Framecrawl for free?
Yes. Framecrawl is MIT-licensed and runs locally with `docker compose up -d` or `uvicorn api.server:app`.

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
