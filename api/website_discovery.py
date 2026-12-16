from __future__ import annotations

import hashlib
import html
import json
import logging
import re
import socket
import time
import urllib.error
import urllib.request
import zlib
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlparse

from .platforms import redact_error_message, safe_urlopen, validate_public_url

logger = logging.getLogger("framecrawl.discovery")

MAX_HTML_BYTES = 4 * 1024 * 1024  # 4 MiB cap on both wire and decompressed HTML
MAX_CANDIDATES = 25
MAX_REDIRECTS = 5
FETCH_TIMEOUT = 15.0
BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

ALLOWED_HTML_CONTENT_TYPES = (
    "text/html",
    "application/xhtml+xml",
    "text/plain",
    "application/xml",
    "text/xml",
)

_BLOCKED_HTTP_CODES = {401, 403, 429, 451}
_BOT_CHALLENGE_RE = re.compile(
    r"(cf-browser-verification|just a moment\.\.\.|attention required!\s*\|\s*cloudflare|"
    r"checking your browser before accessing|captcha-delivery|px-captcha|vercel security checkpoint|access denied)",
    re.I,
)
_JS_APP_SHELL_RE = re.compile(
    r"(<div[^>]+id=[\"'](?:root|app|__next|__nuxt)[\"'][^>]*>\s*</div>|"
    r"window\.__NEXT_DATA__|window\.__NUXT__|enable javascript|javascript is required|"
    r"<script[^>]+(?:bundle|chunk|app|main|player)[^>]*\.js)",
    re.I,
)


class DiscoveryError(RuntimeError):
    """Structured discovery failure mapped to distinct status values."""

    def __init__(self, status: str, reason: str, detail: str) -> None:
        self.status = status  # "blocked" | "timeout"
        self.reason = reason
        self.detail = redact_error_message(detail)
        super().__init__(self.detail)

DIRECT_VIDEO_EXTS = (".mp4", ".webm", ".mov", ".m4v")
DIRECT_AUDIO_EXTS = (".mp3", ".m4a", ".wav", ".ogg", ".flac", ".aac", ".opus")
STREAM_EXTS = (".m3u8", ".mpd")

SITE_PLATFORM_SIGNATURES: list[tuple[str, re.Pattern[str]]] = [
    ("ClickFunnels", re.compile(r"clickfunnels\.com|cf-video|cf-section|myclickfunnels\.com|funnel_page_id", re.I)),
    ("GoHighLevel", re.compile(r"leadconnectorhq\.com|msgsndr\.com|gohighlevel|hl-video|hl_page", re.I)),
    ("Kajabi", re.compile(r"kajabi-storefronts|kajabi\.com|kjb-settings", re.I)),
    ("Kartra", re.compile(r"kartra\.com|kartra_video", re.I)),
    ("Systeme.io", re.compile(r"systeme\.io|systemecdn\.com", re.I)),
    ("Funnelish", re.compile(r"funnelish\.com|fnlsh", re.I)),
    ("Webflow", re.compile(r"website-files\.com|w-embed|webflow\.com", re.I)),
    ("Shopify", re.compile(r"cdn\.shopify\.com|shopify\.shop", re.I)),
    ("WordPress", re.compile(r"wp-content/|wp-includes/|presto-player|elementor-widget-video", re.I)),
    ("Teachable", re.compile(r"teachable\.com|fedora\.teachablecdn\.com", re.I)),
    ("Thinkific", re.compile(r"thinkific\.com|thinkificcdn\.com", re.I)),
    ("Unbounce", re.compile(r"unbounce\.com|lp-pom-video", re.I)),
    ("Leadpages", re.compile(r"leadpages\.co|lh3\.googleusercontent\.com/leadpages", re.I)),
    ("Skool", re.compile(r"skool\.com", re.I)),
]


@dataclass
class DiscoveredVideo:
    id: str
    url: str
    title: str
    provider: str
    format: str  # "m3u8" | "mpd" | "mp4" | "webm" | "mov" | "audio" | "embed"
    downloadable: bool
    referer: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _short_id(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]


def _normalize_candidate_url(raw: str, base_url: str) -> str | None:
    cleaned = html.unescape(raw or "").strip().strip("'\"`")
    if not cleaned:
        return None
    # Unescape JSON forward slashes (https:\/\/...)
    cleaned = cleaned.replace("\\/", "/").replace("\\u0026", "&").replace("\\u002F", "/")
    if cleaned.startswith("//"):
        cleaned = "https:" + cleaned
    elif not cleaned.startswith(("http://", "https://")):
        if cleaned.startswith(("data:", "blob:", "javascript:", "mailto:", "#")):
            return None
        cleaned = urljoin(base_url, cleaned)
    try:
        parsed = urlparse(cleaned)
    except Exception:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    return cleaned


def _classify_video_url(url: str) -> tuple[str, str, bool] | None:
    """
    Classify a candidate URL into (provider, format, downloadable).
    Returns None if the URL is not a recognized video/stream/embed.
    """
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path.lower()
    full_lower = url.lower()

    if host == "static.hsappstatic.net" and path.endswith("/audio/notification.mp3"):
        return None
    if host == "fast.vidalytics.com" and path.endswith("/loader.min.js") and path.startswith("/embeds/"):
        return ("vidalytics", "embed", False)
    # Ignore obvious non-media assets
    if any(path.endswith(ext) for ext in (".js", ".css", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".woff", ".woff2", ".pdf")):
        return None

    # 1. HLS / DASH streams
    if path.endswith(".m3u8") or ".m3u8?" in full_lower:
        provider = "hls"
        if "b-cdn.net" in host or "mediadelivery.net" in host:
            provider = "bunny"
        elif "cloudflarestream.com" in host or "videodelivery.net" in host:
            provider = "cloudflare"
        elif "mux.com" in host:
            provider = "mux"
        elif "msgsndr.com" in host or "leadconnectorhq.com" in host or host == "content.apisystem.tech":
            provider = "gohighlevel"
        elif "clickfunnels.com" in host:
            provider = "clickfunnels"
        elif host.endswith(".vidalytics.com"):
            provider = "vidalytics"
        elif "converteai.net" in host or "vturb" in host:
            provider = "vturb"
        elif "pandavideo.com" in host:
            provider = "pandavideo"
        return (provider, "m3u8", False)

    if path.endswith(".mpd") or ".mpd?" in full_lower:
        return ("dash", "mpd", False)

    # 2. Direct video / audio files
    for ext in DIRECT_VIDEO_EXTS:
        if path.endswith(ext):
            provider = "mp4" if ext == ".mp4" else ext.lstrip(".")
            if "msgsndr" in full_lower or "leadconnectorhq.com" in host or host == "content.apisystem.tech" or host == "assets.cdn.filesafe.space":
                provider = "gohighlevel"
            elif "clickfunnels.com" in host or "/cf-videos/" in path:
                provider = "clickfunnels"
            elif "kajabi" in full_lower:
                provider = "kajabi"
            elif "b-cdn.net" in host:
                provider = "bunny"
            return (provider, ext.lstrip("."), True)

    for ext in DIRECT_AUDIO_EXTS:
        if path.endswith(ext):
            return ("audio", ext.lstrip("."), True)

    # 3. Known video hosts & embed players
    if host in ("vimeo.com", "player.vimeo.com") or host.endswith(".vimeo.com"):
        if re.search(r"/(?:video/)?\d{6,}", parsed.path):
            return ("vimeo", "embed", False)

    if "wistia.com" in host or "wistia.net" in host or host == "wi.st":
        if any(seg in path for seg in ("/embed/iframe/", "/embed/medias/", "/medias/")):
            return ("wistia", "embed", False)

    if "vidyard.com" in host:
        if host.startswith(("play.", "share.")) or "/watch/" in path:
            return ("vidyard", "embed", False)

    if "loom.com" in host and ("/embed/" in path or "/share/" in path):
        return ("loom", "embed", False)

    if host in ("youtube.com", "www.youtube.com", "youtube-nocookie.com", "www.youtube-nocookie.com", "youtu.be"):
        if "/embed/" in path or "/watch" in path or "/shorts/" in path or host == "youtu.be":
            return ("youtube", "embed", False)

    if host == "iframe.mediadelivery.net" and ("/embed/" in path or "/play/" in path):
        return ("bunny", "embed", False)

    if ("videodelivery.net" in host or "cloudflarestream.com" in host) and ("/iframe" in path or host.startswith("iframe.")):
        return ("cloudflare", "embed", False)

    if host == "player.mux.com" or host == "stream.mux.com":
        return ("mux", "embed", False)

    if "vidalytics.com" in host and ("/embeds/" in path or "/video/" in path):
        return ("vidalytics", "embed", False)

    if "converteai.net" in host and ("/players/" in path or "/player" in path):
        return ("vturb", "embed", False)

    if "pandavideo.com" in host and ("player" in host or "/embed" in path):
        return ("pandavideo", "embed", False)

    if "sproutvideo.com" in host and "/embed/" in path:
        return ("sproutvideo", "embed", False)

    if "spotlightr.com" in host and ("/watch/" in path or "/embed" in path):
        return ("spotlightr", "embed", False)

    if "gumlet.io" in host and "/embed/" in path:
        return ("gumlet", "embed", False)

    if ("clickfunnels.com" in host) and any(k in path for k in ("/video", "/videos/", "/media/")):
        return ("clickfunnels", "embed", False)

    if ("leadconnectorhq.com" in host or host == "content.apisystem.tech" or "msgsndr.com" in host) and any(k in path for k in ("/video", "/hls", "/media/")):
        return ("gohighlevel", "embed", False)

    return None


def _provider_label(provider: str) -> str:
    labels = {
        "hls": "HLS Stream (.m3u8)",
        "dash": "DASH Stream (.mpd)",
        "mp4": "Direct MP4 Video",
        "webm": "Direct WebM Video",
        "mov": "Direct MOV Video",
        "m4v": "Direct M4V Video",
        "audio": "Direct Audio",
        "vimeo": "Vimeo Embed",
        "wistia": "Wistia Video",
        "vidyard": "Vidyard Video",
        "loom": "Loom Video",
        "youtube": "YouTube Embed",
        "bunny": "Bunny Stream",
        "cloudflare": "Cloudflare Stream",
        "mux": "Mux Stream",
        "clickfunnels": "ClickFunnels Video",
        "gohighlevel": "GoHighLevel Video",
        "kajabi": "Kajabi Video",
        "vidalytics": "Vidalytics VSL",
        "vturb": "Vturb / ConverteAI VSL",
        "pandavideo": "PandaVideo",
        "sproutvideo": "SproutVideo",
        "spotlightr": "Spotlightr Video",
        "gumlet": "Gumlet Video",
    }
    return labels.get(provider, provider.title())


def detect_site_platform(html_text: str, page_url: str) -> str:
    combined = f"{page_url}\n{html_text[:200000]}"
    for name, pattern in SITE_PLATFORM_SIGNATURES:
        if pattern.search(combined):
            return name
    return "Website"


class _PageVideoParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_title = False
        self.title_parts: list[str] = []
        self.in_ld_json = False
        self.ld_json_chunks: list[str] = []
        self.current_ld_json: list[str] = []
        self.current_video_title: str | None = None
        # list of (raw_url, hint_title)
        self.candidates: list[tuple[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "").strip() for k, v in attrs}

        if t == "title":
            self.in_title = True
            return

        if t == "script":
            if attr_map.get("type", "").lower() == "application/ld+json":
                self.in_ld_json = True
                self.current_ld_json = []
            src = attr_map.get("src", "")
            if src:
                # Wistia script embed: fast.wistia.com/embed/medias/<id>.jsonp
                m = re.search(r"fast\.wistia\.(?:com|net)/embed/medias/([a-z0-9]+)", src, re.I)
                if m:
                    self.candidates.append((f"https://fast.wistia.net/embed/iframe/{m.group(1)}", None))
            return

        if t == "meta":
            prop = (attr_map.get("property") or attr_map.get("name") or "").lower()
            content = attr_map.get("content", "")
            if content and prop in ("og:video", "og:video:url", "og:video:secure_url", "twitter:player:stream", "twitter:player"):
                self.candidates.append((content, None))
            return

        hint_title = attr_map.get("title") or attr_map.get("aria-label") or attr_map.get("data-video-title") or None

        if t == "video":
            self.current_video_title = hint_title
            for key in ("src", "data-src", "data-video-url", "data-hls", "data-mp4", "data-url"):
                if attr_map.get(key):
                    self.candidates.append((attr_map[key], hint_title))
            return

        if t == "source":
            effective_title = hint_title or self.current_video_title
            for key in ("src", "data-src", "data-video-url", "data-hls", "data-mp4", "data-url"):
                if attr_map.get(key):
                    self.candidates.append((attr_map[key], effective_title))
            return

        if t == "iframe":
            for key in ("src", "data-src", "data-lazy-src", "data-embed-src"):
                if attr_map.get(key):
                    self.candidates.append((attr_map[key], hint_title))
            return

        # Div / custom elements used by Wistia, Vidyard, ClickFunnels, GoHighLevel, Vturb, etc.
        cls = attr_map.get("class", "")
        if "wistia_async_" in cls:
            m = re.search(r"wistia_async_([a-z0-9]+)", cls, re.I)
            if m:
                self.candidates.append((f"https://fast.wistia.net/embed/iframe/{m.group(1)}", hint_title))

        if attr_map.get("data-uuid") and ("vidyard" in cls.lower() or "vidyard" in attr_map.get("src", "").lower()):
            uuid = attr_map["data-uuid"]
            if re.fullmatch(r"[A-Za-z0-9_-]{8,}", uuid):
                self.candidates.append((f"https://play.vidyard.com/{uuid}", hint_title))

        for key in ("data-video-url", "data-video-src", "data-hls-url", "data-m3u8", "data-vimeo-url", "data-wistia-id"):
            val = attr_map.get(key)
            if not val:
                continue
            if key == "data-wistia-id" and re.fullmatch(r"[a-z0-9]{6,}", val, re.I):
                self.candidates.append((f"https://fast.wistia.net/embed/iframe/{val}", hint_title))
            else:
                self.candidates.append((val, hint_title))

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self.in_title = False
        elif t == "video":
            self.current_video_title = None
        elif t == "script" and self.in_ld_json:
            self.in_ld_json = False
            chunk = "".join(self.current_ld_json).strip()
            if chunk:
                self.ld_json_chunks.append(chunk)
            self.current_ld_json = []

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)
        if self.in_ld_json:
            self.current_ld_json.append(data)


def _extract_ld_json_videos(chunks: list[str]) -> list[tuple[str, str | None]]:
    found: list[tuple[str, str | None]] = []

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
            return
        if not isinstance(node, dict):
            return
        node_type = str(node.get("@type") or "").lower()
        if "videoobject" in node_type:
            name = str(node.get("name") or "").strip() or None
            for field in ("contentUrl", "embedUrl"):
                val = node.get(field)
                if isinstance(val, str) and val.strip():
                    found.append((val.strip(), name))
        for val in node.values():
            if isinstance(val, (dict, list)):
                walk(val)

    for raw in chunks:
        try:
            walk(json.loads(raw))
        except Exception:
            continue
    return found


_INLINE_URL_PATTERNS: list[re.Pattern[str]] = [
    # HLS / DASH manifests (including JSON-escaped slashes)
    re.compile(r"https?(?:://|:\\/\\/)[^\s\"'<>\\)]+\.(?:m3u8|mpd)(?:\?[^\s\"'<>\\)]*)?", re.I),
    # Direct MP4 / WebM / MOV files
    re.compile(r"https?(?:://|:\\/\\/)[^\s\"'<>\\)]+\.(?:mp4|webm|mov)(?:\?[^\s\"'<>\\)]*)?", re.I),
    # Known video player URLs embedded in JS/JSON configs (ClickFunnels, GoHighLevel, Bunny, Cloudflare, Vimeo, Wistia, Vidyard, Loom, Mux, Vidalytics, PandaVideo, SproutVideo)
    re.compile(
        r"https?(?:://|:\\/\\/)(?:"
        r"player\.vimeo\.com/video/\d+|"
        r"fast\.wistia\.(?:net|com)/embed/iframe/[a-z0-9]+|"
        r"(?:play|share)\.vidyard\.com/(?:watch/)?[a-z0-9_-]+|"
        r"(?:www\.)?loom\.com/(?:embed|share)/[a-z0-9]+|"
        r"iframe\.mediadelivery\.net/(?:embed|play)/[^\s\"'<>\\)]+|"
        r"iframe\.(?:videodelivery\.net|cloudflarestream\.com)/[^\s\"'<>\\)]+|"
        r"stream\.mux\.com/[a-z0-9_-]+\.m3u8|"
        r"fast\.vidalytics\.com/embeds/[^\s\"'<>\\)]+|"
        r"player-vz-[a-z0-9-]+\.tv\.pandavideo\.com\.br/[^\s\"'<>\\)]+|"
        r"videos\.sproutvideo\.com/embed/[^\s\"'<>\\)]+|"
        r"(?:www\.)?youtube(?:-nocookie)?\.com/embed/[a-z0-9_-]{11}"
        r")(?:\?[^\s\"'<>\\)]*)?",
        re.I,
    ),
]


def _extract_inline_regex_urls(html_text: str) -> list[tuple[str, str | None]]:
    results: list[tuple[str, str | None]] = []
    # Unescape \/ first on a bounded slice so regexes catch JSON-encoded URLs cleanly
    searchable = html_text[:1_500_000].replace("\\/", "/")
    for pattern in _INLINE_URL_PATTERNS:
        for match in pattern.finditer(searchable):
            url = match.group(0).rstrip(".,;)]}\"'")
            results.append((url, None))
    # Also catch Wistia async classes or hashed IDs in inline JS
    for m in re.finditer(r"wistia_async_([a-z0-9]{8,16})", searchable, re.I):
        results.append((f"https://fast.wistia.net/embed/iframe/{m.group(1)}", None))
    return results


def _read_bounded_bytes(resp: Any, max_bytes: int = MAX_HTML_BYTES) -> tuple[bytes, bool]:
    """Read at most max_bytes + 1 from resp so we know whether the response was truncated."""
    raw = resp.read(max_bytes + 1)
    if len(raw) > max_bytes:
        return raw[:max_bytes], True
    return raw, False


def _bounded_decompress(raw: bytes, encoding: str, max_bytes: int = MAX_HTML_BYTES) -> tuple[bytes, bool]:
    """Decompress gzip/deflate with a hard output byte cap to prevent decompression bombs."""
    enc = (encoding or "").lower()
    if "gzip" in enc:
        wbits = 16 + zlib.MAX_WBITS
    elif "deflate" in enc:
        wbits = zlib.MAX_WBITS
    else:
        return raw, False

    def _run(wb: int) -> tuple[bytes, bool]:
        decompressor = zlib.decompressobj(wb)
        out = decompressor.decompress(raw, max_bytes + 1)
        truncated = len(out) > max_bytes or bool(decompressor.unconsumed_tail)
        if not truncated:
            tail = decompressor.flush(max_bytes + 1 - len(out))
            out += tail
            if len(out) > max_bytes:
                truncated = True
        return out[:max_bytes], truncated

    try:
        return _run(wbits)
    except zlib.error:
        if "deflate" in enc:
            return _run(-zlib.MAX_WBITS)
        raise


def _check_html_content_type(content_type: str | None) -> None:
    if not content_type:
        return
    media_type = content_type.split(";", 1)[0].strip().lower()
    if not media_type:
        return
    if media_type in ALLOWED_HTML_CONTENT_TYPES or media_type.endswith("+xml"):
        return
    raise DiscoveryError(
        status="blocked",
        reason="unsupported_content_type",
        detail=f"Unsupported content type for webpage discovery: {media_type}",
    )


def _log_discovery_metric(
    *,
    page_url: str,
    site_platform: str,
    status: str,
    count: int,
    truncated: bool,
    elapsed_ms: int,
    status_reason: str | None = None,
) -> None:
    """Log discovery duration and count by source without recording raw URLs or tokens."""
    host = (urlparse(page_url).hostname or "").lower()
    host_hash = hashlib.sha256(host.encode("utf-8")).hexdigest()[:12] if host else "unknown"
    logger.info(
        json.dumps(
            {
                "event": "discover",
                "status": status,
                "status_reason": status_reason,
                "site_platform": site_platform,
                "count": count,
                "truncated": truncated,
                "elapsed_ms": elapsed_ms,
                "host_hash": host_hash,
            },
            sort_keys=True,
        )
    )


def fetch_page_html(url: str) -> tuple[str, str, bool]:
    """Fetch a public webpage safely and return (final_url, html_text, truncated)."""
    clean_url = validate_public_url(url)
    req = urllib.request.Request(
        clean_url,
        headers={
            "User-Agent": BROWSER_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate",
        },
    )
    try:
        with safe_urlopen(req, timeout=FETCH_TIMEOUT, max_redirects=MAX_REDIRECTS) as resp:
            final_url = validate_public_url(resp.geturl() or clean_url)
            _check_html_content_type(resp.headers.get("Content-Type"))
            raw, wire_truncated = _read_bounded_bytes(resp, MAX_HTML_BYTES)
            encoding = (resp.headers.get("Content-Encoding") or "").lower()
            decompressed, decomp_truncated = _bounded_decompress(raw, encoding, MAX_HTML_BYTES)
            charset = resp.headers.get_content_charset() or "utf-8"
            text = decompressed.decode(charset, errors="replace")
            return final_url, text, (wire_truncated or decomp_truncated)
    except (ValueError, DiscoveryError):
        raise
    except urllib.error.HTTPError as exc:
        if exc.code in _BLOCKED_HTTP_CODES:
            raise DiscoveryError(
                status="blocked",
                reason=f"http_{exc.code}_blocked",
                detail=f"Upstream server returned HTTP {exc.code}.",
            ) from exc
        if exc.code == 408 or exc.code == 504:
            raise DiscoveryError(
                status="timeout",
                reason=f"http_{exc.code}_timeout",
                detail=f"Upstream server timed out (HTTP {exc.code}).",
            ) from exc
        raise RuntimeError(redact_error_message(f"Upstream HTTP {exc.code} while fetching page.")) from exc
    except (TimeoutError, socket.timeout) as exc:
        raise DiscoveryError(
            status="timeout",
            reason="request_timed_out",
            detail=f"Webpage scan timed out after {int(FETCH_TIMEOUT)}s.",
        ) from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)) or "timed out" in str(exc.reason).lower():
            raise DiscoveryError(
                status="timeout",
                reason="request_timed_out",
                detail=f"Webpage scan timed out after {int(FETCH_TIMEOUT)}s.",
            ) from exc
        raise RuntimeError(redact_error_message(f"Could not fetch webpage: {exc.reason}")) from exc


# Stream segments, analytics assets and unrendered JS templates such as /embeds/acc/${key}/.
_NOT_A_CLIP_RE = re.compile(
    r"\.(?:ts|m4s)(?:[?#]|$)|//scripts\.clarity\.ms/|//cdn\.converteai\.net/\d+\.mp4|\$(?:\{|%7B)", re.I)
_VTURB_RENDITION_RE = re.compile(r"(//cdn\.converteai\.net/.+)/(?:original_\d+p|(?:video|audio)_\d+)\.m3u8", re.I)
_VIDALYTICS_EMBED_RE = re.compile(r"//(?:[\w-]+\.)?vidalytics\.com/embeds/([\w-]+)/([\w-]+)", re.I)
_VIDALYTICS_FILE_RE = re.compile(r"(https://[\w-]+\.vidalytics\.com(/video/([\w-]+)/.+?__FFMPEG))/([^?#]+)", re.I)
_LOOM_STREAM_RE = re.compile(r"//luna\.loom\.com/id/([0-9a-f]{32})/", re.I)
_GHL_MEDIA_RE = re.compile(
    r"//[^/]*(?:filesafe\.space|apisystem\.tech|msgsndr\.com|leadconnectorhq\.com)/.*?"
    r"/([0-9a-f]{24}|cts-[0-9a-f]+|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})[._]", re.I)
_GHL_TRANSCODE_RE = re.compile(r"(/transcoded_videos/[^/?]+?\.mp4)(?:\.urlset/[^/?]+)?$", re.I)


def _canonical_clip(url: str) -> tuple[str, str]:
    """Map a player's renditions and manifests to (best URL, one key per clip)."""
    url = url.split("#", 1)[0]
    if match := _LOOM_STREAM_RE.search(url):
        url = f"https://www.loom.com/embed/{match[1]}"
    elif match := _VIDALYTICS_EMBED_RE.search(url):
        return url, f"vidalytics-embed:{match[1]}/{match[2]}"
    elif match := _VIDALYTICS_FILE_RE.match(url):
        if match[4].endswith(".m3u8"):
            url = f"{match[1]}/stream.m3u8"
        return url, f"vidalytics-file:{match[3]}:{match[2]}"
    elif match := _GHL_MEDIA_RE.search(url):
        return _GHL_TRANSCODE_RE.sub(r"\1.urlset/master.m3u8", url), f"gohighlevel:{match[1].lower()}"
    return url, url


def _drop_player_duplicates(items: list[tuple[str, str, str | None]]) -> list[tuple[str, str, str | None]]:
    """Remove entries that only make sense when the master or embed of the same clip is missing."""
    urls = {url for url, _, _ in items}
    vturb_masters = {url.split("/main.m3u8", 1)[0].split(":", 1)[1] for url in urls
                     if "//cdn.converteai.net/" in url and "/main.m3u8" in url}
    has_mux_master = any(urlparse(url).hostname == "stream.mux.com" for url in urls)
    # A page that loaded a Vidalytics stream also contains its embed code, under an unrelated ID.
    embeds: dict[str, set[str]] = {}
    files: dict[str, set[str]] = {}
    for _, key, _ in items:
        kind, _, rest = key.partition(":")
        if kind == "vidalytics-embed":
            embeds.setdefault(rest.split("/", 1)[0], set()).add(key)
        elif kind == "vidalytics-file":
            files.setdefault(rest.split(":", 1)[0], set()).add(key)

    kept = []
    for item in items:
        url, key, _ = item
        kind, _, rest = key.partition(":")
        if (match := _VTURB_RENDITION_RE.search(url)) and match[1] in vturb_masters:
            continue
        if has_mux_master and re.match(r"https://manifest-[^/]+\.mux\.com/", url):
            continue
        if kind == "vidalytics-embed" and len(files.get(rest.split("/", 1)[0], ())) >= len(embeds[rest.split("/", 1)[0]]):
            continue
        if kind == "vidalytics-file" and len(embeds.get(rest.split(":", 1)[0], ())) > len(files[rest.split(":", 1)[0]]):
            continue
        kept.append(item)
    # Loader loops and background files often come first in the HTML. Put real players ahead of them.
    return sorted(kept, key=lambda item: (urlparse(item[0]).path.lower().endswith(DIRECT_VIDEO_EXTS)
                                          and item[1] == item[0] and not item[2]))


# Players that inject their video with JS. If the page mentions one but static HTML only yields
# other clips (decorative loops, testimonials), the main video is still hidden.
_HIDDEN_PLAYERS = (("vidalytics_embed_", "vidalytics.com"), ("voomly", "media.voomly.com"),
                   ("vturb-smartplayer", "converteai.net"), ("converteai.net", "converteai.net"))


def _hidden_player_hosts(html_text: str, videos: list[dict[str, Any]]) -> list[str]:
    low = html_text.lower()
    return [host for marker, host in _HIDDEN_PLAYERS if marker in low and not _from_host(videos, host)]


def _from_host(videos: list[dict[str, Any]], host: str) -> bool:
    return any((urlparse(v["url"]).hostname or "").endswith(host) for v in videos)


def discover_videos_from_html(
    page_url: str,
    html_text: str,
    *,
    truncated: bool = False,
) -> dict[str, Any]:
    """Parse HTML and return all discovered public embedded videos/streams with distinct status."""
    parser = _PageVideoParser()
    parser.feed(html_text)
    page_title = re.sub(r"\s+", " ", "".join(parser.title_parts)).strip() or urlparse(page_url).hostname or "Webpage"
    site_platform = detect_site_platform(html_text, page_url)

    raw_candidates: list[tuple[str, str | None]] = []
    raw_candidates.extend(_extract_ld_json_videos(parser.ld_json_chunks))
    raw_candidates.extend(parser.candidates)
    raw_candidates.extend(_extract_inline_regex_urls(html_text))

    seen: set[str] = set()
    videos: list[DiscoveredVideo] = []
    candidate_limit_hit = False

    prepared: list[tuple[str, str, str | None]] = []
    for raw_url, hint in raw_candidates:
        normalized = _normalize_candidate_url(raw_url, page_url)
        if normalized and not _NOT_A_CLIP_RE.search(normalized):
            prepared.append((*_canonical_clip(normalized), hint))
    prepared = _drop_player_duplicates(prepared)
    for normalized, dedup_key, hint_title in prepared:
        classification = _classify_video_url(normalized)
        if not classification:
            continue
        provider, fmt, downloadable = classification

        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        if len(videos) >= MAX_CANDIDATES:
            candidate_limit_hit = True
            break

        label = _provider_label(provider)
        title = (hint_title or "").strip()
        if not title:
            title = f"{page_title} · {label}" if len(videos) == 0 else f"{label} #{len(videos) + 1}"

        videos.append(
            DiscoveredVideo(
                id=_short_id(dedup_key),
                url=normalized,
                title=title,
                provider=provider,
                format=fmt,
                downloadable=downloadable,
                referer=page_url,
            )
        )

    is_truncated = bool(truncated or candidate_limit_hit)
    status_reason: str | None = None

    if len(videos) == 0:
        if _BOT_CHALLENGE_RE.search(html_text[:50_000]):
            status = "blocked"
            status_reason = "bot_challenge_detected"
        elif is_truncated:
            status = "partial"
            status_reason = "response_truncated_no_video"
        elif _JS_APP_SHELL_RE.search(html_text[:100_000]):
            status = "empty"
            status_reason = "js_only_or_no_static_video"
        else:
            status = "empty"
            status_reason = "no_video_found"
    elif is_truncated:
        status = "partial"
        status_reason = "candidate_limit_reached" if candidate_limit_hit else "response_truncated"
    else:
        status = "ok"

    return {
        "page_url": page_url,
        "page_title": page_title,
        "site_platform": site_platform,
        "count": len(videos),
        "videos": [v.to_dict() for v in videos],
        "status": status,
        "status_reason": status_reason,
        "truncated": is_truncated,
    }


def discover_page_videos(url: str) -> dict[str, Any]:
    """
    Discover public embedded videos, HLS (.m3u8) / DASH (.mpd) streams, and direct media
    from any public webpage URL (ClickFunnels, GoHighLevel, Kajabi, Webflow, WordPress, etc.).
    If the URL itself is already a direct stream or embed, returns it immediately.
    """
    started = time.perf_counter()
    clean_url = validate_public_url(url)

    # Fast path: the user pasted a direct .m3u8, .mpd, .mp4, or embed URL directly
    direct = _classify_video_url(clean_url)
    if direct:
        provider, fmt, downloadable = direct
        label = _provider_label(provider)
        video = DiscoveredVideo(
            id=_short_id(clean_url),
            url=clean_url,
            title=label,
            provider=provider,
            format=fmt,
            downloadable=downloadable,
            referer=None,
        )
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        result = {
            "page_url": clean_url,
            "page_title": label,
            "site_platform": label,
            "count": 1,
            "videos": [video.to_dict()],
            "status": "ok",
            "status_reason": None,
            "truncated": False,
            "elapsed_ms": elapsed_ms,
            "discovery_method": "static",
        }
        _log_discovery_metric(
            page_url=clean_url,
            site_platform=label,
            status="ok",
            count=1,
            truncated=False,
            elapsed_ms=elapsed_ms,
        )
        return result

    try:
        fetched = fetch_page_html(clean_url)
        if len(fetched) == 3:
            final_url, html_text, truncated = fetched
        else:
            final_url, html_text = fetched  # type: ignore[misc]
            truncated = False
    except DiscoveryError as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        host = urlparse(clean_url).hostname or "Webpage"
        result = {
            "page_url": clean_url,
            "page_title": host,
            "site_platform": "Website",
            "count": 0,
            "videos": [],
            "status": exc.status,
            "status_reason": exc.reason,
            "truncated": False,
            "elapsed_ms": elapsed_ms,
            "discovery_method": "static",
        }
        _log_discovery_metric(
            page_url=clean_url,
            site_platform="Website",
            status=exc.status,
            count=0,
            truncated=False,
            elapsed_ms=elapsed_ms,
            status_reason=exc.reason,
        )
        return result

    result = discover_videos_from_html(final_url, html_text, truncated=truncated)
    result["discovery_method"] = "static"
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    result["elapsed_ms"] = elapsed_ms

    _log_discovery_metric(
        page_url=final_url,
        site_platform=str(result["site_platform"]),
        status=str(result["status"]),
        count=int(result["count"]),
        truncated=bool(result["truncated"]),
        elapsed_ms=elapsed_ms,
        status_reason=result.get("status_reason"),
    )
    return result
