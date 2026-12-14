"""Image engine: OpenCLIP ViT-B-32 zero-shot, run locally on the CPU (no API credits).

Prompt ensembles describe older and newer Sydney flats. Optional reference photos in
backend/examples/old and backend/examples/new are blended in to sharpen the decision.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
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


def autocrop(img: Image.Image) -> tuple[Image.Image, bool]:
    """Cut a listing photo out of a phone screenshot.

    Screenshots have a flat background (white app chrome) around the photo. Rows that mostly
    differ from the corner colour belong to the photo, and the longest run of those rows is kept.
    Returns the image unchanged when there is no clear border.
    """
    rgb = img.convert("RGB")
    a = np.asarray(rgb, dtype=np.int16)
    h, w = a.shape[:2]
    bg = a[5, 5]
    diff = np.abs(a - bg).max(axis=2) > 6
    rows = diff.mean(axis=1) > 0.5
    best, start = (0, 0), None
    for i, r in enumerate(list(rows) + [False]):
        if r and start is None:
            start = i
        elif not r and start is not None:
            if i - start > best[1] - best[0]:
                best = (start, i)
            start = None
    top, bottom = best
    if bottom - top < 0.2 * h or bottom - top > 0.9 * h:
        return rgb, False
    cols = diff[top:bottom].mean(axis=0) > 0.5
    xs = np.flatnonzero(cols)
    left, right = (int(xs[0]), int(xs[-1]) + 1) if xs.size else (0, w)
    return rgb.crop((left, top, right, bottom)), True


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
        img, cropped = autocrop(img)
        e = self._embed(img)
        p = (100 * e @ self.prototypes.T).softmax(-1)
        p_old = float(p[0])
        return {"engine": self.name, "p_pre1990": p_old,
                "reason": f"Looks {'like an older brick flat' if p_old >= 0.5 else 'like a newer build'} "
                          f"(visual match {p_old:.0%} old vs {1 - p_old:.0%} new).",
                "reference_photos": self.n_examples, "cropped_from_screenshot": cropped}


def load_engine() -> ClipEngine:
    return ClipEngine()
