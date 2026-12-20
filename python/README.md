# Framecrawl CLI

Get timestamped video transcripts as JSON with Python 3.10 or later. No runtime dependencies.

```sh
uvx framecrawl 'https://www.youtube.com/watch?v=jNQXAC9IVRw'
uvx framecrawl discover 'https://www.w3schools.com/html/html5_video.asp'
```

For a persistent installation, run `python -m pip install framecrawl`, then use `framecrawl` in place of `uvx framecrawl`.

Without a key, Framecrawl Cloud uses the free caption tier. Discovery is free. To transcribe a selected video from a page, pass the candidate URL and its referring page.

```sh
framecrawl 'VIDEO_URL' --referer 'PAGE_URL' --markdown
```

If FRAMECRAWL_API_KEY is set, Cloud transcription requires a positive spending cap in US cents. The server enforces the cap. A new invocation starts a new job. Check existing jobs before retrying an interrupted request.

```sh
framecrawl 'VIDEO_URL' --max-cents 3
```

Use `--server http://127.0.0.1:8000` for a self-hosted server. Custom servers receive no Cloud credentials and determine their own billing. Only process authorized media.

[API keys](https://framecrawl.com/dashboard/#keys) · [Pricing](https://framecrawl.com/pricing/) · [Self-hosting](https://github.com/Jonfr0/framecrawl)
