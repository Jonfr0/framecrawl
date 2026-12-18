# Contributing to Framecrawl

Thanks for wanting to improve Framecrawl!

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
