from __future__ import annotations

import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
from typing import Any

import httpx

from .platforms import detect_platform, redact_error_message, validate_public_url

_proxy_lock = threading.Lock()
_proxy_cycle = None


def _next_proxy() -> str | None:
    global _proxy_cycle
    raw = os.getenv("FRAMECRAWL_PROXY_URLS", "").strip()
    if not raw:
        return None
    proxies = [p.strip() for p in raw.split(",") if p.strip()]
    if not proxies:
        return None
    with _proxy_lock:
        if _proxy_cycle is None:
            _proxy_cycle = itertools.cycle(proxies)
        return next(_proxy_cycle)


def format_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def render_markdown(title: str, segments: list[dict[str, Any]], timestamps: bool = True) -> str:
    lines = [f"# {title}", ""]
    for seg in segments:
        text = str(seg.get("text") or "").strip()
        if not text:
            continue
        if timestamps:
            lines.append(f"[{format_timestamp(float(seg.get('start') or 0))}] {text}")
        else:
            lines.append(text)
    return "\n".join(lines).strip()


def _parse_vtt_timestamp(ts: str) -> float:
    parts = ts.strip().replace(",", ".").split(":")
    if len(parts) == 3:
        return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return float(parts[0]) * 60 + float(parts[1])
    return 0.0


def parse_vtt(vtt_text: str) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    cue_re = re.compile(r"(\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})\s*-->\s*(\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})")
    blocks = re.split(r"\n\s*\n", vtt_text.replace("\r\n", "\n"))
    last_text = ""
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        match = None
        text_start = 0
        for i, line in enumerate(lines):
            m = cue_re.search(line)
            if m:
                match = m
                text_start = i + 1
                break
        if not match:
            continue
        raw_text = " ".join(lines[text_start:])
        clean = re.sub(r"<[^>]+>", "", raw_text)
        clean = re.sub(r"\s+", " ", clean).strip()
        if not clean or clean == last_text:
            continue
        last_text = clean
        segments.append({"start": round(_parse_vtt_timestamp(match.group(1)), 2), "text": clean})
    return segments


def _ytdlp_base_args(referer: str | None = None) -> list[str]:
    args = ["yt-dlp", "--no-playlist", "--no-warnings"]
    proxy = _next_proxy()
    if proxy:
        args += ["--proxy", proxy]
    cookies = os.getenv("FRAMECRAWL_COOKIES_FILE", "").strip()
    if cookies and Path(cookies).is_file():
        args += ["--cookies", cookies]
    if referer:
        args += ["--referer", validate_public_url(referer)]
    pot_url = os.getenv("FRAMECRAWL_POT_SERVER_URL", "").strip()
    if pot_url:
        args += ["--extractor-args", f"youtubepot-bgutilhttp:base_url={pot_url}"]
    return args


def transcribe_audio_file(audio_path: Path) -> tuple[list[dict[str, Any]], str]:
    """Transcribe local audio using OpenAI-compatible Whisper API or local faster-whisper."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if api_key:
        base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        model = os.getenv("WHISPER_MODEL", "whisper-1")
        with audio_path.open("rb") as f:
            resp = httpx.post(
                f"{base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                data={"model": model, "response_format": "verbose_json"},
                files={"file": (audio_path.name, f, "application/octet-stream")},
                timeout=300.0,
            )
        if resp.status_code >= 400:
            raise RuntimeError(f"Transcription API failed ({resp.status_code}): {resp.text[:240]}")
        payload = resp.json()
        raw_segs = payload.get("segments") or []
        if raw_segs:
            segs = [
                {"start": round(float(s.get("start") or 0), 2), "text": str(s.get("text") or "").strip()}
                for s in raw_segs
                if str(s.get("text") or "").strip()
            ]
        else:
            text = str(payload.get("text") or "").strip()
            segs = [{"start": 0.0, "text": text}] if text else []
        return segs, f"whisper-api:{model}"

    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "No transcription backend configured. Set OPENAI_API_KEY for Whisper API "
            "or install faster-whisper for local transcription."
        ) from exc

    model_size = os.getenv("WHISPER_MODEL", "base")
    device = os.getenv("WHISPER_DEVICE", "auto")
    model = WhisperModel(model_size, device=device)
    raw_segments, _ = model.transcribe(str(audio_path), vad_filter=True)
    segs = [
        {"start": round(float(seg.start), 2), "text": seg.text.strip()}
        for seg in raw_segments
        if seg.text.strip()
    ]
    return segs, f"faster-whisper:{model_size}"


def extract_and_transcribe_url(
    url: str,
    *,
    prefer_captions: bool = True,
    referer: str | None = None,
) -> dict[str, Any]:
    """Download captions or audio via yt-dlp and return normalized transcript data."""
    validate_public_url(url)
    platform = detect_platform(url).slug

    with tempfile.TemporaryDirectory(prefix="framecrawl_") as tmp:
        tmp_dir = Path(tmp)

        # 1. Probe metadata + try native captions first (fast, zero GPU/API cost)
        info_cmd = _ytdlp_base_args(referer) + ["--dump-single-json", "--skip-download"]
        if prefer_captions:
            # Metadata dumping implies simulation. Write VTTs without downloading video.
            info_cmd += [
                "--no-simulate",
                "--write-sub",
                "--write-auto-sub",
                "--sub-lang",
                "en.*,en",
                "--sub-format",
                "vtt",
                "-o",
                str(tmp_dir / "media.%(ext)s"),
            ]
        info_cmd += ["--", url]
        proc = subprocess.run(info_cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            raise RuntimeError(redact_error_message(proc.stderr or proc.stdout or "Failed to extract media."))

        try:
            info = json.loads(proc.stdout.strip().splitlines()[-1])
        except Exception:
            info = {}

        title = str(info.get("title") or "Untitled video").strip()
        duration_seconds = float(info["duration"]) if info.get("duration") is not None else None
        duration = format_timestamp(duration_seconds) if duration_seconds is not None else None

        if prefer_captions:
            vtt_files = sorted(tmp_dir.glob("*.vtt"))
            if vtt_files:
                segments = parse_vtt(vtt_files[0].read_text(encoding="utf-8", errors="replace"))
                if segments:
                    return {
                        "platform": platform,
                        "url": url,
                        "title": title,
                        "duration": duration,
                        "duration_seconds": duration_seconds,
                        "source": "native-captions",
                        "segments": segments,
                    }

        # 2. Download audio and run configured transcription backend
        out_template = str(tmp_dir / "audio.%(ext)s")
        dl_cmd = _ytdlp_base_args(referer) + [
            "-f",
            "bestaudio/best",
            "-x",
            "--audio-format",
            "mp3",
            "--audio-quality",
            "5",
            "-o",
            out_template,
            "--",
            url,
        ]
        dl_proc = subprocess.run(dl_cmd, capture_output=True, text=True, timeout=300)
        if dl_proc.returncode != 0:
            raise RuntimeError(redact_error_message(dl_proc.stderr or dl_proc.stdout or "Audio download failed."))

        audio_files = [p for p in tmp_dir.iterdir() if p.is_file() and p.name.startswith("audio.")]
        if not audio_files:
            raise RuntimeError("No audio file was produced by yt-dlp.")

        segments, source = transcribe_audio_file(audio_files[0])
        return {
            "platform": platform,
            "url": url,
            "title": title,
            "duration": duration,
            "duration_seconds": duration_seconds,
            "source": source,
            "segments": segments,
        }
