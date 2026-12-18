# Self-host Framecrawl

## Docker Compose

Run the [quickstart](../README.md#quickstart) with a recent Docker Compose v2 or later. Compose publishes port 8000 on **127.0.0.1** and keeps the SQLite cache in the `framecrawl_data` volume. It also starts a YouTube token provider sidecar. Platform access can still vary.

After editing `.env`, run `docker compose up --build --wait` again. Check `docker compose ps` and `curl -fsS http://127.0.0.1:8000/health`. Run `docker compose down` to stop the services while keeping cached data.

## Local Python

Install Python 3.12+ and FFmpeg, then run these commands in a POSIX shell from the repository root. Copy the example only on first setup.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
cp .env.example .env
uvicorn api.server:app --env-file .env --host 127.0.0.1 --port 8000
```

In another terminal, run the sample upload from the [quickstart](../README.md#quickstart). Keep the server running while using the API or MCP.

## Speech recognition

**Captions only.** Leave `OPENAI_API_KEY` unset. The URL endpoint asks yt-dlp for English subtitles, including automatic captions. WebVTT uploads are parsed locally. If there are no usable captions, speech recognition needs one of the following backends.

**Hosted Whisper API.** Set `OPENAI_API_KEY` in `.env` and restart the server. The default model is `whisper-1`. For a compatible provider, set `OPENAI_BASE_URL` to its API root and `WHISPER_MODEL` to a supported model. Framecrawl posts media to `/audio/transcriptions` and requests `verbose_json`. Provider pricing and file limits apply.

**Local faster-whisper.** Use the Python setup, stop the server and run `python3 -m pip install faster-whisper` inside the virtual environment. Leave `OPENAI_API_KEY` unset, including in the shell. Restart the server. The first transcription downloads the model unless it is already available. The default model is `base`. The bundled Docker image does not include faster-whisper.

## Configuration

Start with [the environment template](../.env.example). Keep private settings out of Git.

| Variable | Default | Meaning |
| --- | --- | --- |
| `FRAMECRAWL_API_KEY` | Unset | Require a bearer token for API and MCP POST requests |
| `FRAMECRAWL_MAX_UPLOAD_MB` | `100` | Media upload cap in MiB. WebVTT has a separate ceiling of 2 MiB. |
| `FRAMECRAWL_CACHE_DB` | `framecrawl_cache.db` | SQLite file. Compose uses `/data/framecrawl_cache.db`. |
| `FRAMECRAWL_CORS_ORIGINS` | Local port 3000 | Comma-separated browser origins |
| `OPENAI_API_KEY` | Unset | Enable remote speech recognition |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Remote API root |
| `WHISPER_MODEL` | Backend-dependent | Remote model name or local model size |
| `WHISPER_DEVICE` | `auto` | Local inference device |

## Deployment and privacy

- Keep the default loopback binding for local use. For remote clients, require authentication, restrict network access and put the service behind HTTPS. Apply request size and rate limits at the reverse proxy.
- Protect the SQLite file and backups. They contain submitted URLs, titles and transcript text. The cache has no automatic expiration.
- File uploads use temporary storage and skip SQLite. Remote speech recognition sends the file or extracted audio to your configured provider. URL processing contacts external sites even if speech recognition runs locally.
- Treat fetched text as untrusted content. Only process recordings you are allowed to use.

[Security policy](../SECURITY.md) · [API troubleshooting](api.md#troubleshooting)
