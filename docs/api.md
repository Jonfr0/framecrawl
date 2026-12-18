# Framecrawl REST API

The self-hosted server listens at `http://127.0.0.1:8000`. Open [Swagger UI](http://127.0.0.1:8000/docs) or [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) while it runs.

The examples use the default local configuration. If you set `FRAMECRAWL_API_KEY`, add `-H "Authorization: Bearer $FRAMECRAWL_API_KEY"` to each POST after exporting the variable in your shell.

## Discover embedded video

Send a public page to `POST /v1/discover`. Replace the example page with one you have permission to process.

```bash
curl -fsS http://127.0.0.1:8000/v1/discover \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://example.com/webinar"}'
```

Read `status`, `status_reason`, `count` and `videos`. Choose a candidate by `title`, `provider` or `format`. Each candidate has a `url` and may include a `referer`. Pass those fields to the transcription endpoint. A candidate is not a guarantee that a provider will serve the media.

Discovery reads static HTML and supports direct media links. It does not execute page JavaScript. When the list is empty, try the public video URL directly.

## Transcribe a URL

```bash
curl -fsS http://127.0.0.1:8000/v1/transcribe \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://vimeo.com/76979871","timestamps":true,"prefer_captions":true}'
```

| JSON field | Default | Purpose |
| --- | --- | --- |
| `url` | Required | A public HTTP or HTTPS URL, up to 2,048 characters |
| `referer` | None | Public source page supplied by discovery, if needed |
| `timestamps` | `true` | Include timestamps in Markdown. Segment offsets remain available either way. |
| `prefer_captions` | `true` | Look for English VTT tracks before running speech recognition. |
| `skip_cache` | `false` | Bypass the URL lookup and replace the stored result on success. |

The cache is keyed by URL. To regenerate an existing transcript from audio, set both `"skip_cache": true` and `"prefer_captions": false`. That may incur provider charges.

## Upload a recording or captions

```bash
curl -fsS http://127.0.0.1:8000/v1/transcribe/file \
  -F 'file=@examples/Launch.vtt' -F 'timestamps=false'
```

Upload a UTF-8 `.vtt` file with timed cues for local conversion. For an audio or video file, configure [speech recognition](self-hosting.md#speech-recognition) and use a format your provider accepts. The default media limit is 100 MiB. WebVTT is limited to 2 MiB or the configured upload limit, whichever is smaller.

## Read the response

Both transcription endpoints return a JSON object. Use `markdown` for a document and `segments` for search or citations. Each segment contains `start` in seconds and `text`. The response also includes `title`, `platform`, `source`, `cached` and `elapsed_ms`. URL results add `url`, `duration` and `duration_seconds` when known.

With the Python dependencies installed, save a transcript directly:

```bash
python3 examples/transcribe.py examples/Launch.vtt > launch.md
```

## Troubleshooting

| Symptom | Next step |
| --- | --- |
| Connection refused | Run `docker compose ps` and check `GET /health`. |
| 400 | Supply a public HTTP(S) address. Local and private addresses are rejected. |
| 401 | Check that the bearer token matches your server key. |
| 413 | Reduce the input size or review the upload limit. |
| 422 | Inspect the JSON `detail` field. Check the request, media availability, caption cues and speech backend. |

[Quickstart](../README.md#quickstart) · [Connect an agent](mcp.md) · [Deployment](self-hosting.md)
