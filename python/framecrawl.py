"""Framecrawl CLI. JSON on stdout and diagnostics on stderr."""
import argparse
import json
import os
import sys
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

CLOUD = "https://api.framecrawl.com"
VERSION = "0.1.0"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # Never forward credentials or replay a paid request.


def call(base, path, body=None, key=None):
    headers = {"User-Agent": f"framecrawl-python/{VERSION}", "Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    data = None if body is None else json.dumps(body).encode()
    with build_opener(NoRedirect).open(Request(base + path, data, headers), timeout=600) as response:
        return json.load(response)


def capped(item, key, cap):
    job = call(CLOUD, "/v1/batch/jobs", {
        "items": [item], "timestamps": True, "prefer_captions": True,
        "spend_limit_cents": cap, "idempotency_key": "cli-" + str(uuid.uuid4()),
    }, key)
    job_id = quote(str(job["id"]), safe="")
    deadline = time.monotonic() + 1800
    delay = 1
    while time.monotonic() < deadline:
        status = call(CLOUD, "/v1/batch/jobs/" + job_id, key=key)
        if status["status"] in ("running", "queued"):
            time.sleep(delay)
            delay = min(delay * 1.5, 10)
            continue
        entry = (status.get("items") or [{}])[0]
        if entry.get("status") != "completed" or not entry.get("result"):
            raise RuntimeError(f"Job {job_id} did not complete. Check the job before retrying.")
        result = entry["result"]
        result.setdefault("cost_cents", entry.get("billed_cents", status.get("spent_cents")))
        return result
    raise RuntimeError(f"Job {job_id} is still running. Check its status before retrying.")


def valid_url(url):
    parsed = urlsplit(url)
    return parsed.scheme in ("http", "https") and parsed.hostname and parsed.username is None


def main(argv=None):
    p = argparse.ArgumentParser(description="Transcribe a video or discover embedded videos.")
    p.add_argument("target", metavar="URL|discover")
    p.add_argument("page", nargs="?")
    p.add_argument("--version", "-v", action="version", version=VERSION)
    p.add_argument("--server", default=os.environ.get("FRAMECRAWL_SERVER") or CLOUD)
    p.add_argument("--referer")
    p.add_argument("--markdown", action="store_true")
    p.add_argument("--max-cents", type=int, help="Positive spending cap required for Cloud API keys")
    a = p.parse_args(argv)
    discover = a.target == "discover"
    url = a.page if discover else a.target
    base = a.server.rstrip("/")
    key = os.environ.get("FRAMECRAWL_API_KEY", "").strip() if base == CLOUD else ""
    try:
        if bool(a.page) != discover or not url or not valid_url(url) or not valid_url(base):
            p.error("Expected a video URL or discover PAGE_URL.")
        if a.referer and not valid_url(a.referer):
            p.error("Invalid referring page.")
        if discover:
            print(json.dumps(call(base, "/v1/discover", {"url": url}), indent=2, ensure_ascii=False))
            return 0
        item = {"url": url}
        if a.referer:
            item["referer"] = a.referer
        if key:
            if not a.max_cents or a.max_cents < 1:
                p.error("Set --max-cents to a positive integer. Nothing was sent.")
            result = capped(item, key, a.max_cents)
        else:
            if a.max_cents is not None:
                p.error("--max-cents requires Framecrawl Cloud and FRAMECRAWL_API_KEY.")
            result = call(base, "/v1/transcribe", dict(item, format="json", timestamps=True, prefer_captions=True))
        if a.markdown:
            print(result["markdown"].rstrip())
        else:
            data = {k: result.get(k) for k in ("url", "title", "platform", "source", "cached", "duration_seconds")}
            data["cost_cents"] = result.get("cost_cents", 0 if base == CLOUD and not key else None)
            data["segments"] = [{"start": s["start"], "text": s["text"]} for s in result["segments"]]
            print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    except HTTPError as exc:
        print(f"HTTP {exc.code}. Check the URL, account limits and authorization.", file=sys.stderr)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
    except (OSError, URLError, ValueError, KeyError, TypeError, AttributeError):
        print("Request failed or invalid response. Check existing jobs before retrying.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
