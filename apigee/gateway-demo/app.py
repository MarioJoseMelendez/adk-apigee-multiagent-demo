"""Minimal API gateway with the same contract as the Apigee proxies.

  no x-api-key / unknown key  -> 401
  over the per-key quota      -> 429
  allowed                     -> forwarded upstream, one log line per call

This is NOT Apigee. It is the same policy contract (VerifyAPIKey + Quota +
MessageLogging) written in ~60 lines, so the pattern can be shown without a
paid org. The real gateway lives in Apigee; see README.
"""
import json
import logging
import os
import time
from collections import defaultdict

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("gateway")

UPSTREAM = os.environ.get("UPSTREAM_URL", "https://httpbin.org").rstrip("/")
WINDOW = int(os.environ.get("QUOTA_WINDOW_SECONDS", "60"))
LIMITS = {
    "demo-key-1": int(os.environ.get("QUOTA_DEMO_1", "5")),
    "demo-key-2": int(os.environ.get("QUOTA_DEMO_2", "100")),
}

app = FastAPI(title="Gateway demo")
hits = defaultdict(list)


def emit(event: str, **fields) -> None:
    log.info(json.dumps({"event": event, "ts": int(time.time() * 1000), **fields}))


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.api_route("/{path:path}", methods=["GET", "POST"])
async def gateway(path: str, request: Request):
    apiKey = request.headers.get("x-api-key")
    if apiKey not in LIMITS:
        emit("denied", reason="invalid_api_key", key=apiKey, path=path)
        return JSONResponse({"error": "invalid_api_key"}, status_code=401)

    now = time.time()
    recent = [t for t in hits[apiKey] if now - t < WINDOW]
    hits[apiKey] = recent

    if len(recent) >= LIMITS[apiKey]:
        emit("denied", reason="quota_exceeded", key=apiKey, path=path, limit=LIMITS[apiKey], window=WINDOW)
        return JSONResponse({"error": "quota_exceeded"}, status_code=429)

    recent.append(now)

    body = await request.body()
    started = time.time()
    client = httpx.AsyncClient(timeout=120)
    upstream = await client.send(
        client.build_request(
            request.method,
            f"{UPSTREAM}/{path}",
            content=body,
            headers={"content-type": request.headers.get("content-type", "application/json")},
        ),
        stream=True,
    )

    emit("forwarded", key=apiKey, path=path, status=upstream.status_code, ms=int((time.time() - started) * 1000))

    if "text/event-stream" in upstream.headers.get("content-type", ""):
        async def relay():
            async for chunk in upstream.aiter_raw():
                yield chunk
            await upstream.aclose()
            await client.aclose()
        return StreamingResponse(relay(), media_type="text/event-stream")

    content = await upstream.aread()
    await upstream.aclose()
    await client.aclose()
    return Response(content=content, status_code=upstream.status_code, media_type=upstream.headers.get("content-type"))
