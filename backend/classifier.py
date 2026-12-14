"""Image engines. Both run on your own machine, so there are no API credits.

ENGINE=clip   (default) OpenCLIP ViT-B-32 zero-shot with prompt ensembles, plus optional
              reference photos in backend/examples/{old,new}/ that sharpen the decision.
ENGINE=ollama A local vision LLM served by Ollama (qwen2.5vl, qwen3-vl, gemma3 ...).
"""

from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path

from PIL import Image

EXAMPLES_DIR = Path(__file__).parent / "examples"

OLD_PROMPTS = [
    "a photo of a 1960s or 1970s red brick walk-up apartment block in Sydney",
    "a photo of an old three storey brick flat building with a hipped tile roof",
    "a photo of a 1970s blond brick apartment building with small aluminium windows",
    "a photo of a post-war Australian brick unit block with simple balconies",
    "a photo of a dated low-rise brick residential flat building",
]
NEW_PROMPTS = [
    "a photo of a modern apartment building with glass balustrades and rendered facade",
    "a photo of a new 2010s Sydney apartment development with timber battens and cladding",
    "a photo of a contemporary mid-rise apartment block with large glass sliding doors",
    "a photo of a recently built concrete apartment building with fibre cement panels",
    "a photo of a new residential tower with basement car park entry",
]


class ClipEngine:
    name = "clip"

    def __init__(self, model: str = "ViT-B-32", pretrained: str = "laion2b_s34b_b79k"):
        import open_clip
        import torch

        self.torch = torch
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(model, pretrained=pretrained)
        self.model.eval()
        tok = open_clip.get_tokenizer(model)
        with torch.no_grad():
            t = self.model.encode_text(tok(OLD_PROMPTS + NEW_PROMPTS))
            t = t / t.norm(dim=-1, keepdim=True)
        old = self._unit(t[: len(OLD_PROMPTS)].mean(0))
        new = self._unit(t[len(OLD_PROMPTS):].mean(0))
        # Blend in reference photos if the user has dropped some into examples/.
        old_ex = self._embed_folder(EXAMPLES_DIR / "old")
        new_ex = self._embed_folder(EXAMPLES_DIR / "new")
        if old_ex is not None:
            old = self._unit(old + old_ex)
        if new_ex is not None:
            new = self._unit(new + new_ex)
        self.prototypes = torch.stack([old, new])
        self.n_examples = {"old": self._count(EXAMPLES_DIR / "old"), "new": self._count(EXAMPLES_DIR / "new")}

    def _unit(self, v):
        return v / v.norm()

    @staticmethod
    def _count(folder: Path) -> int:
        return len([p for p in folder.glob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]) if folder.exists() else 0

    def _embed(self, img: Image.Image):
        with self.torch.no_grad():
            e = self.model.encode_image(self.preprocess(img.convert("RGB")).unsqueeze(0))[0]
        return self._unit(e)

    def _embed_folder(self, folder: Path):
        if not folder.exists():
            return None
        embs = [self._embed(Image.open(p)) for p in sorted(folder.glob("*"))
                if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]
        return self._unit(self.torch.stack(embs).mean(0)) if embs else None

    def classify(self, img: Image.Image) -> dict:
        e = self._embed(img)
        p = (100 * e @ self.prototypes.T).softmax(-1)
        p_old = float(p[0])
        return {"engine": self.name, "p_pre1990": p_old,
                "reason": f"Looks {'like an older brick flat' if p_old >= 0.5 else 'like a newer build'} "
                          f"(visual match {p_old:.0%} old vs {1 - p_old:.0%} new).",
                "reference_photos": self.n_examples}


OLLAMA_PROMPT = """You are judging the construction era of a residential building in Sydney, Australia,
from a listing photo. Older stock (built before 1990) is typically red or blond face brick walk-up
flats of 2 to 4 storeys, hipped roofs with eaves, small aluminium windows, simple steel balustrades,
open car parks. Newer stock has rendered or clad facades, glass balustrades, timber or aluminium
battens, large glazing, basement parking, 5+ storeys.
Reply with JSON only: {"p_pre1990": <0..1>, "estimated_decade": "<e.g. 1970s>", "reason": "<one sentence>"}"""


class OllamaEngine:
    name = "ollama"

    def __init__(self, model: str | None = None, host: str | None = None):
        self.model = model or os.getenv("OLLAMA_MODEL", "qwen2.5vl:7b")
        self.host = host or os.getenv("OLLAMA_HOST", "http://localhost:11434")

    def classify(self, img: Image.Image) -> dict:
        import httpx

        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=90)
        r = httpx.post(f"{self.host}/api/generate", timeout=180, json={
            "model": self.model, "prompt": OLLAMA_PROMPT, "format": "json", "stream": False,
            "images": [base64.b64encode(buf.getvalue()).decode()], "options": {"temperature": 0},
        })
        r.raise_for_status()
        data = json.loads(r.json()["response"])
        p = max(0.0, min(1.0, float(data.get("p_pre1990", 0.5))))
        return {"engine": f"ollama:{self.model}", "p_pre1990": p,
                "reason": f"{data.get('estimated_decade', '?')}: {data.get('reason', '')}"}


def load_engine():
    which = os.getenv("ENGINE", "clip").lower()
    return OllamaEngine() if which == "ollama" else ClipEngine()
