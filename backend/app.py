"""PropertyPixel API: is this Sydney building pre-1990?

Run:  uvicorn app:app --reload --port 8000   (from the backend folder)
"""

from __future__ import annotations

import asyncio
import io
import threading
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image

import propertydata
from classifier import load_engine

_engine = None
_engine_lock = threading.Lock()


def engine():
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = load_engine()
    return _engine


@asynccontextmanager
async def lifespan(_app):
    # Load CLIP in the background so the first check doesn't wait for the model.
    asyncio.get_running_loop().run_in_executor(None, engine)
    yield


app = FastAPI(title="PropertyPixel", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def combine(image: dict | None, records: dict) -> dict:
    """Weighted average in log-odds space. The image counts with weight 1."""
    import math

    def logit(p):
        p = min(max(p, 0.01), 0.99)
        return math.log(p / (1 - p))

    parts = []
    if image:
        parts.append((logit(image["p_pre1990"]), 1.0))
    if records["weight"] > 0:
        parts.append((logit(records["p_pre1990"]), records["weight"]))
    if not parts:
        return {"p_pre1990": None, "verdict": "unknown"}
    z = sum(l * w for l, w in parts) / sum(w for _, w in parts)
    p = 1 / (1 + math.exp(-z))
    verdict = "pre-1990" if p >= 0.6 else "post-1990" if p <= 0.4 else "unsure"
    return {"p_pre1990": round(p, 3), "verdict": verdict}


async def _load_image(file: UploadFile | None, image_url: str | None) -> Image.Image | None:
    if file is not None and file.filename:
        return Image.open(io.BytesIO(await file.read()))
    if image_url:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True,
                                     headers={"User-Agent": "Mozilla/5.0 PropertyPixel/0.1"}) as c:
            r = await c.get(image_url)
            if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image"):
                raise HTTPException(400, f"Could not fetch an image from that URL (HTTP {r.status_code}).")
            return Image.open(io.BytesIO(r.content))
    return None


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/classify")
async def classify(
    address: str = Form(""),
    image_url: str = Form(""),
    image: UploadFile | None = File(None),
):
    img = await _load_image(image, image_url or None)
    if img is None and not address.strip():
        raise HTTPException(400, "Give a photo, an image URL or an address.")

    image_task = asyncio.to_thread(engine().classify, img) if img is not None else None
    records_task = propertydata.lookup(address) if address.strip() else None

    image_result = await image_task if image_task else None
    records = None
    if records_task:
        try:
            records = await records_task
        except httpx.HTTPError as e:
            records = {"error": f"NSW data lookup failed: {e}", "records_score": propertydata.score_from_records(None, None)}

    score = records["records_score"] if records else propertydata.score_from_records(None, None)
    return {"image": image_result, "records": records, "combined": combine(image_result, score)}
