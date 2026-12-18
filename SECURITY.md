# Security Policy

## Supported Versions

Only the latest commit on `main` is actively maintained with security fixes.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, email **support@framecrawl.com** with:
- A clear description of the issue and affected file/endpoint
- Steps to reproduce or a minimal proof of concept
- Any suggested fix if you have one

We aim to acknowledge reports within 48 hours and ship a fix as quickly as possible.

## Deployment Hardening

If you expose a self-hosted Framecrawl instance on the internet:
1. Always set `FRAMECRAWL_API_KEY` to a strong random token.
2. Put Framecrawl behind TLS (Caddy, Nginx, or Cloudflare) so Bearer tokens are never sent in plaintext.
3. Keep `FRAMECRAWL_CORS_ORIGINS` restricted to trusted origins.
