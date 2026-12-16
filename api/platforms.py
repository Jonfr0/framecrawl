from __future__ import annotations

import ipaddress
import re
import socket
import threading
import urllib.error
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse, urlunparse


@dataclass(frozen=True)
class PlatformSpec:
    slug: str
    name: str
    category: str  # "social" | "streaming" | "vsl" | "media"
    credit_multiplier: int  # 1 = direct/RSS, 3 = social/streaming URL
    supports_captions: bool


PLATFORMS: dict[str, PlatformSpec] = {
    "youtube": PlatformSpec("youtube", "YouTube", "social", 3, True),
    "tiktok": PlatformSpec("tiktok", "TikTok", "social", 3, True),
    "instagram": PlatformSpec("instagram", "Instagram", "social", 3, False),
    "linkedin": PlatformSpec("linkedin", "LinkedIn", "social", 3, False),
    "x": PlatformSpec("x", "X (Twitter)", "social", 3, False),
    "meta-ads": PlatformSpec("meta-ads", "Meta Ads Library", "social", 3, False),
    "facebook": PlatformSpec("facebook", "Facebook", "social", 3, False),
    "reddit": PlatformSpec("reddit", "Reddit", "social", 3, False),
    "twitch": PlatformSpec("twitch", "Twitch", "streaming", 3, False),
    "kick": PlatformSpec("kick", "Kick", "streaming", 3, False),
    "vimeo": PlatformSpec("vimeo", "Vimeo", "vsl", 3, True),
    "wistia": PlatformSpec("wistia", "Wistia", "vsl", 3, True),
    "vidyard": PlatformSpec("vidyard", "Vidyard", "vsl", 3, True),
    "website": PlatformSpec("website", "Website Video", "vsl", 3, True),
    "loom": PlatformSpec("loom", "Loom", "media", 3, True),
    "podcasts": PlatformSpec("podcasts", "Podcasts", "media", 1, False),
    "upload": PlatformSpec("upload", "File Upload", "media", 1, False),
}

DOMAIN_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(^|\.)(youtube\.com|youtu\.be)$", re.I), "youtube"),
    (re.compile(r"(^|\.)tiktok\.com$", re.I), "tiktok"),
    (re.compile(r"(^|\.)instagram\.com$", re.I), "instagram"),
    (re.compile(r"(^|\.)linkedin\.com$", re.I), "linkedin"),
    (re.compile(r"(^|\.)(x\.com|twitter\.com)$", re.I), "x"),
    (re.compile(r"(^|\.)(facebook\.com|fb\.watch)$", re.I), "facebook"),
    (re.compile(r"(^|\.)(reddit\.com|v\.redd\.it)$", re.I), "reddit"),
    (re.compile(r"(^|\.)(twitch\.tv|clips\.twitch\.tv)$", re.I), "twitch"),
    (re.compile(r"(^|\.)kick\.com$", re.I), "kick"),
    (re.compile(r"(^|\.)(vimeo\.com|player\.vimeo\.com)$", re.I), "vimeo"),
    (re.compile(r"(^|\.)(wistia\.com|wistia\.net|wi\.st)$", re.I), "wistia"),
    (re.compile(r"(^|\.)vidyard\.com$", re.I), "vidyard"),
    (re.compile(r"(^|\.)loom\.com$", re.I), "loom"),
]

DIRECT_AUDIO_EXTS = (".mp3", ".m4a", ".wav", ".ogg", ".flac", ".aac", ".opus")
DIRECT_VIDEO_EXTS = (".mp4", ".webm", ".mov", ".m4v")
STREAM_MANIFEST_EXTS = (".m3u8", ".mpd")


_DISALLOWED_HOST_SUFFIXES = (".local", ".localhost", ".internal", ".arpa")
_DISALLOWED_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "metadata.google.internal"}
_URL_IN_TEXT_RE = re.compile(r"(https?://)([^\s\"'<>]+)", re.I)


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    # is_global also excludes carrier-grade NAT (100.64.0.0/10), which is_private misses.
    return not ip.is_global or ip.is_multicast or ip.is_reserved


# URL validation resolves DNS once and the HTTP client resolves it again, so a hostile
# DNS server can answer "public" then "private" (DNS rebinding). Checking at resolution
# time inside this context closes that gap for urllib and yt-dlp's Python networking.
_resolver_guard = threading.local()
_real_getaddrinfo = socket.getaddrinfo


def _guarded_getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
    infos = _real_getaddrinfo(host, *args, **kwargs)
    allowed = getattr(_resolver_guard, "allowed_hosts", None)
    if allowed is None:
        return infos
    name = (host.decode() if isinstance(host, bytes) else str(host or "")).lower()
    if name in allowed:
        return infos
    for info in infos:
        if _is_blocked_ip(ipaddress.ip_address(str(info[4][0]).split("%", 1)[0])):
            raise OSError("Blocked connection to a private network address.")
    return infos


socket.getaddrinfo = _guarded_getaddrinfo


@contextmanager
def public_network_only(*trusted_urls: str | None):
    """Refuse private addresses on this thread, except for operator-configured hosts (proxies, PO-token server)."""
    previous = getattr(_resolver_guard, "allowed_hosts", None)
    _resolver_guard.allowed_hosts = {
        (urlparse(u if "://" in u else f"http://{u}").hostname or "").lower() for u in trusted_urls if u
    }
    try:
        yield
    finally:
        _resolver_guard.allowed_hosts = previous


def redact_url_for_log(url: str | None) -> str:
    """Strip credentials, signed query parameters, and fragments from a URL before logging."""
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return "[invalid-url]"
    if not parsed.scheme or not parsed.hostname:
        return "[redacted-url]"
    host = parsed.hostname
    if parsed.port:
        host = f"{host}:{parsed.port}"
    path = parsed.path or "/"
    query = "[redacted]" if parsed.query else ""
    return urlunparse((parsed.scheme, host, path, "", query, ""))


def redact_referer_for_log(referer: str | None) -> str:
    """Keep only scheme and host for referrers so private paths and tokens never hit logs."""
    if not referer:
        return ""
    try:
        parsed = urlparse(referer.strip())
    except Exception:
        return "[redacted-referer]"
    if not parsed.scheme or not parsed.hostname:
        return "[redacted-referer]"
    host = parsed.hostname
    if parsed.port:
        host = f"{host}:{parsed.port}"
    return f"{parsed.scheme}://{host}"


def redact_error_message(message: str) -> str:
    """Scrub signed query strings and embedded credentials from URLs inside error strings."""
    if not message:
        return ""

    def _replace(match: re.Match[str]) -> str:
        return redact_url_for_log(match.group(0))

    return _URL_IN_TEXT_RE.sub(_replace, str(message))


def validate_public_url(url: str) -> str:
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http:// and https:// URLs are supported.")
    if not parsed.hostname:
        raise ValueError("URL must include a valid hostname.")
    if parsed.username or parsed.password:
        raise ValueError("URLs with embedded credentials are not allowed.")

    host = parsed.hostname.lower().rstrip(".")
    if not host or host in _DISALLOWED_HOSTS or any(host.endswith(suffix) for suffix in _DISALLOWED_HOST_SUFFIXES):
        raise ValueError("Private or local network URLs are not allowed.")

    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None

    if ip is not None:
        if _is_blocked_ip(ip):
            raise ValueError("Private IP addresses are not allowed.")
    else:
        resolved_ips: list[str] = []
        try:
            resolved_ips.append(socket.gethostbyname(host))
        except socket.gaierror:
            pass
        try:
            for info in socket.getaddrinfo(host, None):
                addr = info[4][0]
                if addr and addr not in resolved_ips:
                    resolved_ips.append(addr)
        except socket.gaierror:
            pass

        for addr in resolved_ips:
            try:
                resolved_ip = ipaddress.ip_address(addr)
            except ValueError:
                continue
            if _is_blocked_ip(resolved_ip):
                raise ValueError("Hostname resolves to a private network address.")

    if (host == "facebook.com" or host.endswith(".facebook.com")) and parsed.path.rstrip("/").lower() == "/ads/library":
        ids = parse_qs(parsed.query, keep_blank_values=True).get("id", [])
        if len(ids) != 1 or not re.fullmatch(r"[0-9]+", ids[0]):
            raise ValueError("Copy a single video ad link from Meta Ad Library with ?id=, or upload the video.")
        return f"https://www.facebook.com/ads/library/?id={ids[0]}"

    return cleaned


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Validate every HTTP redirect target as a public URL before following it."""

    def __init__(self, max_redirects: int = 5) -> None:
        super().__init__()
        self.max_redirects = max(0, max_redirects)
        self._redirect_count = 0

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        self._redirect_count += 1
        if self._redirect_count > self.max_redirects:
            raise ValueError(f"Too many redirects (limit {self.max_redirects}).")

        resolved = urljoin(req.full_url, newurl)
        validated = validate_public_url(resolved)
        next_req = super().redirect_request(req, fp, code, msg, headers, validated)
        if next_req is None:
            return None

        # Strip sensitive headers when redirecting across origins
        old_origin = (urlparse(req.full_url).scheme, urlparse(req.full_url).netloc.lower())
        new_origin = (urlparse(validated).scheme, urlparse(validated).netloc.lower())
        if old_origin != new_origin:
            for header_name in ("Authorization", "Cookie", "Proxy-Authorization"):
                next_req.remove_header(header_name)
        return next_req


def safe_urlopen(
    req: urllib.request.Request | str,
    *,
    timeout: float = 15.0,
    max_redirects: int = 5,
):
    """Open a public HTTP/HTTPS URL, validating both the initial URL and every redirect hop."""
    if isinstance(req, str):
        clean_url = validate_public_url(req)
        request_obj = urllib.request.Request(clean_url)
    else:
        validate_public_url(req.full_url)
        request_obj = req

    opener = urllib.request.build_opener(SafeRedirectHandler(max_redirects=max_redirects))
    with public_network_only(*urllib.request.getproxies().values()):
        return opener.open(request_obj, timeout=timeout)


def detect_platform(url: str) -> PlatformSpec:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path.lower()

    for pattern, slug in DOMAIN_PATTERNS:
        if pattern.search(host):
            if slug == "facebook" and path.rstrip("/") == "/ads/library" and host != "fb.watch":
                return PLATFORMS["meta-ads"]
            return PLATFORMS[slug]

    if path.endswith(STREAM_MANIFEST_EXTS) or path.endswith(DIRECT_VIDEO_EXTS):
        return PLATFORMS["website"]

    if path.endswith(DIRECT_AUDIO_EXTS) or "rss" in path or "feed" in path or "podcast" in host:
        return PLATFORMS["podcasts"]

    return PLATFORMS["website"]
