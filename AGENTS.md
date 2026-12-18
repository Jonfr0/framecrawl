# AGENTS.md

Guidance for AI coding agents working in this repository.

## Overview

Framecrawl is a FastAPI + Streamable HTTP MCP server (`api/server.py`) that discovers videos on public webpages (`api/website_discovery.py`), extracts captions or audio via `yt-dlp` (`api/transcriber.py`), caches results in SQLite (`api/cache.py`), and enforces SSRF/DNS-rebinding protections (`api/platforms.py`).

## Commands

- Run tests: `python3 -m unittest discover -s api -p "test_*.py" -v`
- Run dev server after copying .env.example to .env: `uvicorn api.server:app --env-file .env --host 127.0.0.1 --port 8000`
- Syntax check: `python3 -m compileall -q api`

## Invariants

- Every user-supplied URL (including `referer` and redirect hops) must pass `validate_public_url` / `SafeRedirectHandler` / `public_network_only`.
- Never log raw URLs with query strings or credentials; use `redact_url_for_log` and `redact_error_message`.
- File uploads must stream with an enforced byte cap before writing/processing.
