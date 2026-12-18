"""Print Markdown from a local file or public URL using a running Framecrawl server."""
import argparse
import os
from pathlib import Path
import sys

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Local file path or public HTTP(S) URL")
    args = parser.parse_args()
    key = os.environ.get("FRAMECRAWL_API_KEY", "").strip()
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        with httpx.Client(base_url="http://127.0.0.1:8000", headers=headers, timeout=600, trust_env=False) as client:
            if args.source.startswith(("https://", "http://")):
                response = client.post("/v1/transcribe", json={"url": args.source})
            else:
                path = Path(args.source)
                with path.open("rb") as media:
                    response = client.post("/v1/transcribe/file", files={"file": (path.name, media)})
    except OSError:
        parser.error("Could not read the input file.")
    except httpx.RequestError:
        sys.exit("Could not reach Framecrawl. Check the server on port 8000.")
    if not response.is_success:
        sys.exit(f"Framecrawl returned HTTP {response.status_code}. See docs/api.md for troubleshooting.")
    print(response.json()["markdown"])


if __name__ == "__main__":
    main()
