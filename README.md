<h1 align="center">
  <a href="https://framecrawl.com">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="assets/banner-light.svg">
      <img alt="Framecrawl" src="assets/banner-light.svg" width="760">
    </picture>
  </a>
</h1>

<p align="center">
  <strong>Open-source video &amp; audio transcription API and Streamable HTTP MCP server.</strong>
</p>

<p align="center">
  <a href="https://github.com/Jonfr0/framecrawl/actions/workflows/ci.yml"><img src="https://github.com/Jonfr0/framecrawl/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/MCP-2025--03--26-111111" alt="MCP 2025-03-26">
  <img src="https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white" alt="Docker ready">
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> &middot;
  <a href="#mcp-setup">MCP Setup</a> &middot;
  <a href="#api-reference">API Reference</a> &middot;
  <a href="#supported-sources">Supported Sources</a> &middot;
  <a href="#security">Security</a> &middot;
  <a href="https://framecrawl.com">Framecrawl Cloud</a>
</p>

---

Framecrawl turns any public video URL, webpage with embedded players, HLS/DASH stream, podcast, or uploaded media file into clean, timestamped Markdown or JSON transcripts — ready for RAG pipelines, coding agents, and MCP clients.

## Why Framecrawl?

- **Caption-first extraction:** Checks for native captions before downloading audio, cutting latency and transcription cost to zero when subtitles exist.
- **Webpage video discovery (`/v1/discover`):** Scans arbitrary landing pages and funnels (ClickFunnels, GoHighLevel, Kajabi, custom embeds) to list MP4, HLS (`.m3u8`), DASH (`.mpd`), Vimeo, Wistia, Loom, Bunny, and Vidalytics streams.
- **Native MCP server (`/mcp`):** Streamable HTTP (`2025-03-26`) exposing `discover_videos`, `transcribe_url`, and `list_platforms` for Claude Code, Cursor, Windsurf, and custom agents.
- **Flexible speech-to-text:** Bring any OpenAI-compatible Whisper API (`OPENAI_API_KEY` / `OPENAI_BASE_URL`) or run offline with `faster-whisper`.
- **SQLite transcript cache:** Repeated URLs return in milliseconds with `cached: true`.
- **SSRF & DNS-rebinding hardened:** Validates public URLs, re-checks every redirect hop (`SafeRedirectHandler`), guards `socket.getaddrinfo`, caps HTML decompression at 4 MiB, and streams uploads under configurable size limits.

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

Framecrawl serves a Streamable HTTP MCP endpoint at `http://localhost:8000/mcp`.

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

## License

MIT — see [LICENSE](LICENSE).
