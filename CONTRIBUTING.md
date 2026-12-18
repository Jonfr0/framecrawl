# Contributing to Framecrawl

Thanks for wanting to improve Framecrawl! Please follow the [community guidelines](CODE_OF_CONDUCT.md).

## Development Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Running Tests

```bash
python3 -m unittest discover -s api -p "test_*.py" -v
```

## Pull Request Guidelines

- Keep changes focused and small.
- Add or update unit tests in `api/test_*.py` for any new behavior or bug fix.
- Never include real API keys, tokens, cookies, or `.db` files in commits.
- Preserve SSRF and bounded-I/O protections (`validate_public_url`, `SafeRedirectHandler`, `public_network_only`) on any new outbound network path.

## A first contribution

Pick a small example from [the REST guide](docs/api.md). If a supported player is missed, make a minimal HTML snippet that reproduces the issue using example.com URLs. Test it with `discover_videos_from_html` in `api/website_discovery.py`. Keep tests independent of live services, accounts and paid transcription.

## Where to work

| Area | Start here |
| --- | --- |
| REST and MCP request handling | [api/server.py](api/server.py) |
| Page discovery | [api/website_discovery.py](api/website_discovery.py) |
| URL classification and validation | [api/platforms.py](api/platforms.py) |
| Captions, speech recognition and Markdown | [api/transcriber.py](api/transcriber.py) |
| SQLite storage | [api/cache.py](api/cache.py) |
| User-facing examples | [api/test_quickstart.py](api/test_quickstart.py) |

Run the quickstart before submitting setup changes. Describe what you tried and the result. For security reports use [private disclosure](SECURITY.md).
