from __future__ import annotations

import hmac
import json
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Any, Literal

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .cache import TranscriptCache
from .mcp_catalog import catalog_response
from .platforms import PLATFORMS, validate_public_url
from .transcriber import extract_and_transcribe_url, parse_vtt, render_markdown, transcribe_audio_file
from . import website_discovery

MCP_PROTOCOL_VERSION = "2025-03-26"

app = FastAPI(
    title="Framecrawl",
    version="0.1.0",
    description="Open-source video & audio transcription API and Streamable HTTP MCP server.",
)

allowed_origins = [
    o.strip()
    for o in os.getenv("FRAMECRAWL_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

cache = TranscriptCache()


def _verify_auth(authorization: str | None) -> None:
    expected = os.getenv("FRAMECRAWL_API_KEY", "").strip()
    if not expected:
        return
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing Authorization: Bearer <key> header.")
    token = authorization.split(" ", 1)[1].strip()
    if not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Invalid API key.")


class DiscoverRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)


class TranscribeRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)
    format: Literal["markdown", "json"] = "markdown"
    timestamps: bool = True
    prefer_captions: bool = True
    referer: str | None = None
    skip_cache: bool = False


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": app.version,
        "auth_required": bool(os.getenv("FRAMECRAWL_API_KEY", "").strip()),
        "proxies_configured": bool(os.getenv("FRAMECRAWL_PROXY_URLS", "").strip()),
    }


@app.get("/v1/platforms")
def list_platforms() -> dict[str, Any]:
    return {"platforms": list(PLATFORMS)}


@app.post("/v1/discover")
async def discover(req: DiscoverRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _verify_auth(authorization)
    try:
        validate_public_url(req.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await run_in_threadpool(website_discovery.discover_page_videos, req.url)


@app.post("/v1/transcribe")
async def transcribe(req: TranscribeRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _verify_auth(authorization)
    started = time.perf_counter()
    try:
        validate_public_url(req.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    cached_entry = None if req.skip_cache else cache.get(req.url)
    if cached_entry:
        data = cached_entry
        cached = True
    else:
        try:
            data = await run_in_threadpool(
                extract_and_transcribe_url,
                req.url,
                prefer_captions=req.prefer_captions,
                referer=req.referer,
            )
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        cache.set(req.url, data)
        cached = False

    segments = data.get("segments") or []
    markdown = render_markdown(str(data.get("title") or "Untitled"), segments, timestamps=req.timestamps)
    elapsed_ms = int((time.perf_counter() - started) * 1000)

    return {
        "platform": data.get("platform"),
        "url": req.url,
        "title": data.get("title"),
        "duration": data.get("duration"),
        "duration_seconds": data.get("duration_seconds"),
        "cached": cached,
        "source": data.get("source"),
        "elapsed_ms": elapsed_ms,
        "markdown": markdown,
        "segments": segments,
    }


@app.post("/v1/transcribe/file", summary="Transcribe media or convert WebVTT captions")
async def transcribe_file(
    file: UploadFile = File(...),
    timestamps: bool = Form(default=True),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_auth(authorization)
    started = time.perf_counter()
    max_mb = max(1, int(os.getenv("FRAMECRAWL_MAX_UPLOAD_MB", "100")))

    raw_suffix = Path(file.filename or "recording.mp3").suffix
    suffix = raw_suffix if re.fullmatch(r"\.[A-Za-z0-9]{1,10}", raw_suffix) else ".mp3"
    # Caption text is parsed in memory. Keep it well below the media limit.
    captions = suffix.lower() == ".vtt"
    if captions:
        max_mb = min(max_mb, 2)
    max_bytes = max_mb * 1024 * 1024
    total = 0
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise HTTPException(status_code=413, detail=f"File exceeds {max_mb} MB limit.")
            tmp.write(chunk)
        tmp.flush()
        try:
            if captions:
                tmp.seek(0)
                segments = await run_in_threadpool(parse_vtt, tmp.read().decode("utf-8-sig"))
                if not segments:
                    raise ValueError("No timed WebVTT captions found.")
                source = "webvtt"
            else:
                segments, source = await run_in_threadpool(transcribe_audio_file, Path(tmp.name))
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    title = Path(file.filename or "Uploaded recording").stem
    markdown = render_markdown(title, segments, timestamps=timestamps)
    return {
        "platform": "upload",
        "title": title,
        "cached": False,
        "source": source,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "markdown": markdown,
        "segments": segments,
    }


MCP_TOOLS = [
    {
        "name": "discover_videos",
        "description": "Scan a public webpage URL and list embedded videos, HLS/DASH streams, and players.",
        "inputSchema": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "Public webpage URL to scan."}},
            "required": ["url"],
        },
    },
    {
        "name": "transcribe_url",
        "description": "Transcribe a public video, webpage, stream, or podcast URL into timestamped Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "format": {"type": "string", "enum": ["markdown", "json"], "default": "markdown"},
                "timestamps": {"type": "boolean", "default": True},
                "prefer_captions": {"type": "boolean", "default": True},
                "referer": {"type": "string"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "list_platforms",
        "description": "List supported video and audio platforms.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


@app.get("/mcp")
def mcp_info() -> dict[str, Any]:
    return {
        "name": "framecrawl",
        "protocol": "mcp",
        "transport": "streamable-http",
        "protocolVersion": MCP_PROTOCOL_VERSION,
        "tools": [t["name"] for t in MCP_TOOLS],
    }


@app.post("/mcp")
async def mcp_endpoint(payload: dict[str, Any], authorization: str | None = Header(default=None)) -> JSONResponse:
    _verify_auth(authorization)
    rpc_id = payload.get("id")
    method = str(payload.get("method") or "")
    params = payload.get("params") if isinstance(payload.get("params"), dict) else {}

    if method == "initialize":
        return JSONResponse(
            {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {"prompts": {}, "resources": {}, "tools": {}},
                    "serverInfo": {"name": "framecrawl", "version": app.version},
                },
            }
        )

    if method == "notifications/initialized":
        return JSONResponse(status_code=202, content=None)

    if method.startswith(("prompts/", "resources/")):
        response = catalog_response(method, params, rpc_id, PLATFORMS)
        if response is not None:
            return JSONResponse(response)

    if method == "tools/list":
        return JSONResponse({"jsonrpc": "2.0", "id": rpc_id, "result": {"tools": MCP_TOOLS}})

    if method == "tools/call":
        name = str(params.get("name") or "")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            if name == "list_platforms":
                result: Any = {"platforms": list(PLATFORMS)}
            elif name == "discover_videos":
                url = str(args.get("url") or "")
                validate_public_url(url)
                result = await run_in_threadpool(website_discovery.discover_page_videos, url)
            elif name == "transcribe_url":
                req = TranscribeRequest(
                    url=str(args.get("url") or ""),
                    format=args.get("format", "markdown"),
                    timestamps=bool(args.get("timestamps", True)),
                    prefer_captions=bool(args.get("prefer_captions", True)),
                    referer=args.get("referer"),
                )
                result = await transcribe(req, authorization=authorization)
            else:
                return JSONResponse(
                    {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32601, "message": f"Unknown tool: {name}"}},
                    status_code=400,
                )
            text = result["markdown"] if isinstance(result, dict) and "markdown" in result and args.get("format", "markdown") == "markdown" else json.dumps(result, ensure_ascii=False)
            return JSONResponse(
                {
                    "jsonrpc": "2.0",
                    "id": rpc_id,
                    "result": {"content": [{"type": "text", "text": text}], "structuredContent": result},
                }
            )
        except Exception as exc:
            return JSONResponse(
                {"jsonrpc": "2.0", "id": rpc_id, "result": {"content": [{"type": "text", "text": str(exc)}], "isError": True}}
            )

    return JSONResponse(
        {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32601, "message": f"Unknown method: {method}"}},
        status_code=400,
    )
