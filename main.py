"""ANIKTRON backend: schemas, Gemini/Groq extraction, LangGraph workflow, job API.

Arrangement and PDF rendering live in paper.py. The Streamlit UI is ui.py.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import operator
import os
import random
import re
import sqlite3
import time
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Callable, Optional

import cv2
import numpy as np
from dotenv import load_dotenv
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from PIL import Image, ImageOps, ImageSequence
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from typing_extensions import TypedDict

import paper

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("aniktron")  # never log document content, only ids and counts

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
ROOT = Path(__file__).resolve().parent


def _dir(env: str, default: str) -> Path:
    p = Path(os.getenv(env) or ROOT / default)
    p.mkdir(parents=True, exist_ok=True)
    return p


PROMPTS_DIR = ROOT / "prompts"
UPLOADS_DIR = _dir("ANIKTRON_UPLOADS_DIR", "uploads")
EXTRACTED_DIR = _dir("ANIKTRON_EXTRACTED_DIR", "extracted")
ASSETS_DIR = _dir("ANIKTRON_ASSETS_DIR", "assets")
OUTPUT_DIR = _dir("ANIKTRON_OUTPUT_DIR", "output")
TEMP_DIR = _dir("ANIKTRON_TEMP_DIR", "temp")
CHECKPOINT_DB = Path(os.getenv("ANIKTRON_CHECKPOINT_DB") or ROOT / "checkpoints.sqlite")
JOBS_INDEX = EXTRACTED_DIR / "jobs.json"
MAX_FILE_MB = float(os.getenv("MAX_FILE_MB", "20"))
MAX_RETRIES = 2
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
DOC_EXT = {".docx", ".txt"}


_model_override: Optional[str] = None  # set automatically when the configured model does not exist


def default_model() -> str:
    return _model_override or os.getenv("DEFAULT_VISION_MODEL") or "gemini-3.5-flash-lite"


# --------------------------------------------------------------------------- #
# Pydantic schemas
# --------------------------------------------------------------------------- #
def _num(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"\d+(\.\d+)?", str(v))
    return float(m.group()) if m else None


def _bbox(v: Any) -> Optional[list[float]]:
    """Normalise a bounding box to [ymin, xmin, ymax, xmax] on a 0-1000 scale, or None."""
    try:
        b = [float(x) for x in v]
    except (TypeError, ValueError):
        return None
    if len(b) != 4:
        return None
    if max(b) <= 1.0:
        b = [x * 1000 for x in b]
    b = [min(1000.0, max(0.0, x)) for x in b]
    return b if b[2] > b[0] and b[3] > b[1] else None


class Question(BaseModel):
    model_config = ConfigDict(extra="ignore")
    question_id: str = ""
    original_number: Optional[str] = None
    question_type: str = "other"
    text: str = ""
    marks: Optional[float] = None
    sub_questions: list["Question"] = Field(default_factory=list)
    options: list[str] = Field(default_factory=list)
    source_page: int = 1
    bounding_box: Optional[list[float]] = None
    visual_references: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    needs_review: bool = False
    uncertainty_notes: str = ""

    @field_validator("original_number", mode="before")
    @classmethod
    def _n(cls, v: Any) -> Optional[str]:
        return None if v is None or str(v).strip() == "" else str(v).strip()

    @field_validator("marks", mode="before")
    @classmethod
    def _m(cls, v: Any) -> Optional[float]:
        return _num(v)

    @field_validator("text", "uncertainty_notes", "question_type", mode="before")
    @classmethod
    def _s(cls, v: Any) -> str:
        return "" if v is None else str(v)

    @field_validator("options", mode="before")
    @classmethod
    def _o(cls, v: Any) -> list[str]:
        return [str(x) for x in v] if isinstance(v, list) else []

    @field_validator("bounding_box", mode="before")
    @classmethod
    def _b(cls, v: Any) -> Optional[list[float]]:
        return _bbox(v)

    @field_validator("confidence", mode="before")
    @classmethod
    def _c(cls, v: Any) -> float:
        x = _num(v) or 0.0
        return x / 100 if x > 1 else x


Question.model_rebuild()


class VisualAsset(BaseModel):
    model_config = ConfigDict(extra="ignore")
    visual_id: str
    type: str = "other"
    source_page: int = 1
    source_crop: str
    bounding_box: Optional[list[float]] = None
    description: str = ""
    labels: list[str] = Field(default_factory=list)
    measurements: list[str] = Field(default_factory=list)
    relationships: str = ""
    reconstruction_instructions: str = ""
    related_question: Optional[str] = None
    link_method: str = "explicit"
    edited_crop: Optional[str] = None
    width_pct: float = 60.0

    @field_validator("labels", "measurements", mode="before")
    @classmethod
    def _l(cls, v: Any) -> list[str]:
        return [str(x) for x in v] if isinstance(v, list) else []

    @field_validator("description", "relationships", "reconstruction_instructions", "type", mode="before")
    @classmethod
    def _s(cls, v: Any) -> str:
        return "" if v is None else (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v))

    @field_validator("related_question", mode="before")
    @classmethod
    def _r(cls, v: Any) -> Optional[str]:
        return None if v is None or str(v).strip() == "" else str(v).strip()

    @field_validator("bounding_box", mode="before")
    @classmethod
    def _b(cls, v: Any) -> Optional[list[float]]:
        return _bbox(v)


class ExtractionResult(BaseModel):
    document_metadata: dict[str, Any]
    questions: list[Question]
    visual_assets: list[VisualAsset]
    quality_report: dict[str, Any]
    extraction_metadata: dict[str, Any]


# --------------------------------------------------------------------------- #
# Prompt registry (editable JSON, no Python changes needed)
# --------------------------------------------------------------------------- #
def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def list_subjects() -> list[dict]:
    out = []
    for p in sorted(PROMPTS_DIR.glob("*.json")):
        if p.stem != "common":
            out.append({"id": p.stem, "name": load_json(p).get("name", p.stem)})
    return out


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items)


def build_prompt(subject: str, kind: str, scan_instructions: str = "", page: int = 1, total: int = 1) -> str:
    common = load_json(PROMPTS_DIR / "common.json")
    parts = [common["role"]]
    if subject != "auto" and kind in ("text", "visual"):
        s = load_json(PROMPTS_DIR / f"{subject}.json")
        parts.append(f"SUBJECT: {s['name']} (language: {s['language']})")
        parts.append("SUBJECT RULES:\n" + _bullets(s["special_rules"]))
        if s.get("extra_instructions"):
            parts.append(s["extra_instructions"])
    parts.append("RULES:\n" + _bullets(common[f"{kind}_rules"]))
    parts.append("OUTPUT FORMAT (JSON only):\n" + json.dumps(common[f"{kind}_schema"], ensure_ascii=False, indent=1))
    if kind != "detect":
        parts.append(f"You are looking at page {page} of {total}.")
    if scan_instructions.strip():
        parts.append("EXTRA INSTRUCTIONS FROM THE HUMAN REVIEWER (follow them):\n" + scan_instructions.strip())
    return "\n\n".join(parts)


# --------------------------------------------------------------------------- #
# Vision API calls (Gemini primary, Groq optional fallback)
# --------------------------------------------------------------------------- #
def _retry(fn: Callable[[], Any], tries: int = 4) -> Any:
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if getattr(e, "code", None) in (400, 401, 403, 404) or getattr(e, "status_code", None) in (400, 401, 403, 404):
                raise  # permanent errors: retrying cannot help
            if i == tries - 1:
                raise
            time.sleep(2 ** i + random.random())  # exponential backoff (rate limits, network errors)


def _gemini_once(model: str, prompt: str, images: list[Image.Image]) -> str:
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])

    def go() -> str:
        r = client.models.generate_content(
            model=model, contents=[prompt, *images],
            config=types.GenerateContentConfig(response_mime_type="application/json"))  # no temperature: Gemini 3.5+ rejects it
        return r.text or ""
    return _retry(go)


def _is_missing_model(e: Exception) -> bool:
    return getattr(e, "code", None) == 404 or "NOT_FOUND" in str(e) or "404" in str(e)


def _candidate_models() -> list[str]:
    """Flash models this key can call, stable first, full Flash before Lite."""
    from google import genai
    c = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    names = [m.name.replace("models/", "") for m in c.models.list()
             if "generateContent" in (m.supported_actions or [])]
    bad = ("image", "tts", "live", "embedding", "audio", "robotics", "computer", "native")
    flash = [n for n in names if "flash" in n and not any(b in n for b in bad)]
    return sorted(flash, key=lambda n: (("preview" in n or "exp" in n), "lite" in n, n))


def _call_gemini(prompt: str, images: list[Image.Image]) -> str:
    global _model_override
    first = default_model()
    try:
        return _gemini_once(first, prompt, images)
    except Exception as e:
        if not _is_missing_model(e):
            raise
        last: Exception = e
    for m in _candidate_models()[:6]:  # configured model does not exist: try the ones the key really has
        if m == first:
            continue
        try:
            out = _gemini_once(m, prompt, images)
            _model_override = m
            log.warning("Model %s not available; using %s instead", first, m)
            return out
        except Exception as e2:
            last = e2
    raise last


def _call_groq(prompt: str, images: list[Image.Image]) -> str:
    """Qwen 3.8 27B (vision) on Groq. Instruct mode (no thinking) gives direct JSON for transcription."""
    from groq import Groq
    client = Groq(api_key=os.environ["GROQ_API_KEY"])
    content: list[dict] = [{"type": "text", "text": prompt}]
    for im in images[:3]:  # Groq allows at most 3 images per request
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=90)
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()}})
    model = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")

    def go() -> str:
        kw: dict[str, Any] = dict(model=model, messages=[{"role": "user", "content": content}], temperature=0.2,
                                  max_completion_tokens=8192, response_format={"type": "json_object"})
        try:
            r = client.chat.completions.create(extra_body={"reasoning_effort": "none"}, **kw)
        except Exception as e:
            if getattr(e, "status_code", None) != 400:
                raise
            r = client.chat.completions.create(**kw)  # model rejected reasoning_effort: retry plain
        return r.choices[0].message.content or ""
    return _retry(go)


def _call_qwen(prompt: str, images: list[Image.Image]) -> str:
    """Qwen3.8 27B (vision-language) through OpenRouter's OpenAI-compatible API."""
    import requests
    content: list[dict] = [{"type": "text", "text": prompt}]
    for im in images[:5]:
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=90)
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()}})

    def go() -> str:
        r = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"], "Content-Type": "application/json"},
            json={"model": os.getenv("QWEN_MODEL", "qwen/qwen3.8-27b"),
                  "messages": [{"role": "user", "content": content}],
                  "temperature": 0, "response_format": {"type": "json_object"}},
            timeout=180)
        if r.status_code >= 400:
            e = RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
            e.code = r.status_code  # type: ignore[attr-defined]
            raise e
        return r.json()["choices"][0]["message"]["content"] or ""
    return _retry(go)


def call_vision(prompt: str, images: Optional[list[Image.Image]] = None) -> str:
    """Try providers in order. VISION_PROVIDER=gemini|groq|openrouter|auto (auto: Gemini, Groq, OpenRouter)."""
    images = images or []
    pref = os.getenv("VISION_PROVIDER", "auto").lower()
    providers = [("Gemini", "GOOGLE_API_KEY", _call_gemini), ("Groq", "GROQ_API_KEY", _call_groq),
                 ("OpenRouter", "OPENROUTER_API_KEY", _call_qwen)]
    providers.sort(key=lambda p: 0 if p[0].lower() == pref else 1)  # stable: preferred one first
    errors = []
    for name, key, fn in providers:
        if not os.getenv(key):
            continue
        try:
            return fn(prompt, images)
        except Exception as e:
            errors.append(f"{name}: {type(e).__name__} {str(e)[:200]}")
    if not errors:
        raise RuntimeError("No API key configured. Set GOOGLE_API_KEY and/or GROQ_API_KEY in Secrets.")
    raise RuntimeError("All vision providers failed (" + "; ".join(errors) + ").")


def parse_json(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    t = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        out = json.loads(t)
    except json.JSONDecodeError:
        a, b = t.find("{"), t.rfind("}")
        if a < 0 or b <= a:
            raise
        out = json.loads(t[a:b + 1])
    if not isinstance(out, dict):
        raise json.JSONDecodeError("not an object", t, 0)
    return out


def ask_json(prompt: str, images: Optional[list[Image.Image]] = None, tries: int = 2) -> dict:
    last: Exception | None = None
    for i in range(tries):
        p = prompt if i == 0 else prompt + "\n\nYour previous reply was not valid JSON. Reply with ONLY the JSON object."
        try:
            return parse_json(call_vision(p, images))
        except json.JSONDecodeError as e:  # malformed JSON is rejected and retried
            last = e
    raise ValueError("Model returned malformed JSON") from last


# --------------------------------------------------------------------------- #
# Image helpers
# --------------------------------------------------------------------------- #
def preprocess_page(img: Image.Image) -> Image.Image:
    """Orient, resize and boost local contrast (CLAHE) without altering geometry."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    w, h = img.size
    long_side = max(w, h)
    target = 2600 if long_side > 2600 else 1800 if long_side < 1400 else long_side
    if target != long_side:
        s = target / long_side
        img = img.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
    lab = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l)
    return Image.fromarray(cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2RGB))


def crop_normalised(img: Image.Image, bb: list[float], pad: float = 0.01) -> Image.Image:
    w, h = img.size
    y0, x0, y1, x1 = bb
    box = (int(max(0, x0 / 1000 - pad) * w), int(max(0, y0 / 1000 - pad) * h),
           int(min(1, x1 / 1000 + pad) * w), int(min(1, y1 / 1000 + pad) * h))
    return img.crop(box)


def read_text_file(path: Path) -> str:
    if path.suffix.lower() == ".txt":
        raw = path.read_bytes()
        for enc in ("utf-8-sig", "utf-16", "cp1252"):
            try:
                return raw.decode(enc)
            except UnicodeError:
                continue
        return raw.decode("utf-8", errors="replace")
    import docx
    d = docx.Document(str(path))
    lines = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            lines.append(" | ".join(c.text for c in row.cells))
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Graph state
# --------------------------------------------------------------------------- #
class JobState(TypedDict, total=False):
    job_id: str
    thread_id: str
    uploaded_files: list
    pages: list
    subject: str
    scan_instructions: str
    paper_config: dict
    document_metadata: dict
    extracted_questions: list
    visual_assets: list
    quality_report: dict
    extraction_version: int
    extraction_history: list
    retry_count: int
    arrangement_version: int
    arranged_paper: dict
    preview_pdf_path: str
    human_edits: dict
    human_decision: str
    final_pdf_path: str
    pdf_report: dict
    errors: Annotated[list, operator.add]


# --------------------------------------------------------------------------- #
# Nodes
# --------------------------------------------------------------------------- #
def upload_node(state: JobState) -> dict:
    valid, errs = [], []
    for f in state.get("uploaded_files", []):
        p = Path(f["path"])
        ext = p.suffix.lower()
        if not p.exists():
            errs.append(f"{f['name']}: file not found")
        elif ext not in IMAGE_EXT | DOC_EXT:
            errs.append(f"{f['name']}: unsupported format {ext}")
        elif p.stat().st_size > MAX_FILE_MB * 1024 * 1024:
            errs.append(f"{f['name']}: larger than {MAX_FILE_MB:g} MB")
        else:
            valid.append({**f, "kind": "image" if ext in IMAGE_EXT else "text"})
    if not valid:
        raise ValueError("No valid files to process: " + "; ".join(errs))
    return {"uploaded_files": valid, "errors": errs}


def detect_subject(pages: list[dict]) -> Optional[str]:
    ids = [s["id"] for s in list_subjects()]
    prompt = build_prompt("auto", "detect") + "\n\nAllowed ids: " + ", ".join(ids)
    pg = pages[0]
    if pg["kind"] == "image":
        with Image.open(pg["path"]) as im:
            data = ask_json(prompt, [im.copy()])
    else:
        data = ask_json(prompt + "\n\nTEXT:\n" + pg["text"][:4000])
    sid = str(data.get("subject", "")).strip().lower()
    return sid if sid in ids else None


def preprocessing_node(state: JobState) -> dict:
    job, ver = state["job_id"], state.get("extraction_version", 1)
    tdir = TEMP_DIR / job / f"v{ver}"
    tdir.mkdir(parents=True, exist_ok=True)
    pages, n, errors = [], 0, []
    for f in state["uploaded_files"]:
        p = Path(f["path"])
        if f["kind"] == "image":
            with Image.open(p) as im:  # originals are never modified
                for frame in ImageSequence.Iterator(im):
                    n += 1
                    out = tdir / f"page_{n:03d}.png"
                    preprocess_page(frame.copy()).save(out)
                    pages.append({"page": n, "kind": "image", "path": str(out), "source_file": f["name"]})
        else:
            n += 1
            pages.append({"page": n, "kind": "text", "text": read_text_file(p), "source_file": f["name"]})
    subject = state.get("subject") or "auto"
    if subject == "auto":
        try:
            subject = detect_subject(pages) or ""
        except Exception as e:
            errors.append(f"Subject auto-detection failed ({type(e).__name__}).")
            subject = ""
        if not subject:
            subject = "english"
            errors.append("Subject could not be detected: defaulted to English. Choose a subject and rescan if wrong.")
    log.info("job %s v%d: %d page(s), subject=%s", job, ver, len(pages), subject)
    return {"pages": pages, "subject": subject, "retry_count": 0, "errors": errors}


def _finalize_q(q: dict, page: int, qid: str) -> None:
    q["question_id"], q["source_page"] = qid, page
    for i, s in enumerate(q.get("sub_questions") or [], 1):
        _finalize_q(s, page, f"{qid}.{i}")


def extraction_node(state: JobState) -> dict:
    subject, pages = state["subject"], state["pages"]
    qs: list[dict] = []
    meta: dict[str, Any] = {}
    errors: list[str] = []
    for pg in pages:
        prompt = build_prompt(subject, "text", state.get("scan_instructions", ""), pg["page"], len(pages))
        try:
            if pg["kind"] == "image":
                with Image.open(pg["path"]) as im:
                    data = ask_json(prompt, [im.copy()])
            else:
                data = ask_json(prompt + "\n\nSOURCE TEXT:\n" + pg["text"])
        except Exception as e:
            errors.append(f"Page {pg['page']}: text extraction failed ({type(e).__name__}: {str(e)[:150]})")
            continue
        for k, v in (data.get("document_metadata") or {}).items():
            if v not in (None, "", []) and k not in meta:
                meta[k] = v
        for i, raw in enumerate(data.get("questions") or [], 1):
            try:
                q = Question.model_validate(raw).model_dump()
            except ValidationError:
                errors.append(f"Page {pg['page']}: question {i} had an invalid structure and was skipped.")
                continue
            _finalize_q(q, pg["page"], f"P{pg['page']}-Q{i}")
            q["has_visual_hint"] = bool(raw.get("has_visual")) if isinstance(raw, dict) else False
            qs.append(q)
        log.info("job %s: page %d -> %d question(s)", state["job_id"], pg["page"], len(data.get("questions") or []))
    return {"extracted_questions": qs, "document_metadata": meta, "errors": errors}


def visual_extraction_node(state: JobState) -> dict:
    job, ver, subject = state["job_id"], state.get("extraction_version", 1), state["subject"]
    adir = ASSETS_DIR / job / f"v{ver}"
    adir.mkdir(parents=True, exist_ok=True)
    visuals, errors = [], []
    pages = state["pages"]
    for pg in pages:
        if pg["kind"] != "image":
            continue
        try:
            with Image.open(pg["path"]) as im:
                img = im.convert("RGB")
            data = ask_json(build_prompt(subject, "visual", state.get("scan_instructions", ""), pg["page"], len(pages)), [img])
        except Exception as e:
            errors.append(f"Page {pg['page']}: visual extraction failed ({type(e).__name__}: {str(e)[:150]})")
            continue
        for i, raw in enumerate(data.get("visuals") or [], 1):
            bb = _bbox(raw.get("bounding_box")) if isinstance(raw, dict) else None
            if not bb:
                errors.append(f"Page {pg['page']}: visual {i} had no valid bounding box and was skipped.")
                continue
            vid = f"V{pg['page']}-{i}"
            path = adir / f"{vid}.png"
            crop_normalised(img, bb).save(path)
            try:
                va = VisualAsset.model_validate({**raw, "visual_id": vid, "source_page": pg["page"],
                                                 "source_crop": str(path), "bounding_box": bb})
            except ValidationError:
                errors.append(f"Page {pg['page']}: visual {i} invalid and skipped.")
                continue
            visuals.append(va.model_dump())
    return {"visual_assets": visuals, "errors": errors}


def link_visuals(questions: list[dict], visuals: list[dict]) -> list[str]:
    """Attach each visual to a question: explicit number first, then nearest question above it."""
    warnings = []
    for q in questions:
        q["visual_references"] = []
    clean = lambda s: str(s or "").strip().rstrip(".):").lstrip("Qq.( ").lower()
    for v in visuals:
        same = [q for q in questions if q["source_page"] == v["source_page"]]
        target, v["link_method"] = None, "explicit"
        if v.get("related_question"):
            target = next((q for q in same if clean(q.get("original_number")) == clean(v["related_question"])), None)
        if not target and same:
            v["link_method"] = "heuristic"
            vy = (v.get("bounding_box") or [0])[0]
            above = [q for q in same if q.get("bounding_box") and q["bounding_box"][0] <= vy + 20]
            target = max(above, key=lambda q: q["bounding_box"][0]) if above else same[0]
        if target:
            target["visual_references"].append(v["visual_id"])
        else:
            warnings.append(f"Visual {v['visual_id']} could not be linked to any question.")
    return warnings


def merge_extraction_node(state: JobState) -> dict:
    qs = deepcopy(state.get("extracted_questions", []))
    vs = deepcopy(state.get("visual_assets", []))
    warns = link_visuals(qs, vs)
    return {"extracted_questions": qs, "visual_assets": vs, "errors": warns}


def validation_node(state: JobState) -> dict:
    job, ver = state["job_id"], state.get("extraction_version", 1)
    qs, vs = state.get("extracted_questions", []), state.get("visual_assets", [])
    warnings, errors = [], []
    try:
        res = ExtractionResult(document_metadata=state.get("document_metadata", {}),
                               questions=qs, visual_assets=vs, quality_report={}, extraction_metadata={})
    except ValidationError as e:
        res = None
        errors.append(f"Schema validation failed: {e.error_count()} problem(s).")
    nums = [str(q.get("original_number")) for q in qs if q.get("original_number")]
    dup = sorted({n for n in nums if nums.count(n) > 1})
    if dup:
        warnings.append("Repeated question numbers: " + ", ".join(dup))
    ints = sorted({int(re.sub(r"\D", "", n)) for n in nums if re.sub(r"\D", "", n)})
    if ints and ints != list(range(ints[0], ints[-1] + 1)):
        warnings.append("Gaps in question numbering (check for a missed question).")
    ids = {v["visual_id"] for v in vs}
    for q in qs:
        for r in q.get("visual_references", []):
            if r not in ids:
                errors.append(f"Question {q['question_id']} references missing visual {r}.")
        if q.get("confidence", 0) < 0.7:
            q["needs_review"] = True
            if not q.get("uncertainty_notes"):
                q["uncertainty_notes"] = "Low extraction confidence."
    for v in vs:
        if not Path(v["source_crop"]).exists():
            errors.append(f"Crop file missing for {v['visual_id']}.")
        if v.get("link_method") == "heuristic":
            warnings.append(f"Visual {v['visual_id']} was linked to a question by position: verify.")
    qr = {"num_questions": len(qs), "num_visuals": len(vs),
          "needs_review_count": sum(1 for q in qs if q.get("needs_review")),
          "average_confidence": round(sum(q.get("confidence", 0) for q in qs) / len(qs), 3) if qs else 0.0,
          "warnings": warnings, "errors": errors, "schema_valid": res is not None}
    result = {"document_metadata": state.get("document_metadata", {}), "questions": qs, "visual_assets": vs,
              "quality_report": qr,
              "extraction_metadata": {"job_id": job, "version": ver, "model": default_model(),
                                      "subject": state["subject"], "pages": len(state.get("pages", [])),
                                      "timestamp": datetime.now(timezone.utc).isoformat()}}
    path = EXTRACTED_DIR / f"{job}_v{ver}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    hist = [h for h in state.get("extraction_history", []) if h["version"] != ver]
    hist.append({"version": ver, "json": str(path), "timestamp": result["extraction_metadata"]["timestamp"]})
    return {"quality_report": qr, "extracted_questions": qs, "extraction_history": hist}


def route_after_validation(state: JobState) -> str:
    if state["quality_report"]["num_questions"] == 0:
        return "extraction_retry_node" if state.get("retry_count", 0) < MAX_RETRIES else "human_review_node"
    return "arrangement_node"


def extraction_retry_node(state: JobState) -> dict:
    return {"retry_count": state.get("retry_count", 0) + 1}


def apply_visual_edits(job: str, visuals: list[dict], edits: dict) -> list[dict]:
    """Replace / crop / resize diagrams. The original crop is never overwritten."""
    out = deepcopy(visuals)
    edir = ASSETS_DIR / job / "edited"
    edir.mkdir(parents=True, exist_ok=True)
    for v in out:
        e = edits.get(v["visual_id"])
        if not e:
            continue
        v["width_pct"] = float(e.get("width_pct", v.get("width_pct", 60)))
        base = e.get("replacement") or v["source_crop"]
        crop = e.get("crop") or [0, 0, 0, 0]  # percent trimmed from left, top, right, bottom
        if e.get("replacement") or any(crop):
            try:
                with Image.open(base) as im:
                    im = im.convert("RGB")
                    w, h = im.size
                    box = (int(w * crop[0] / 100), int(h * crop[1] / 100),
                           int(w * (1 - crop[2] / 100)), int(h * (1 - crop[3] / 100)))
                    p = edir / f"{v['visual_id']}.png"
                    im.crop(box).save(p)
                    v["edited_crop"] = str(p)
            except Exception:
                log.warning("visual edit failed for %s", v["visual_id"])
    return out


def arrangement_node(state: JobState) -> dict:
    job = state["job_id"]
    edits = state.get("human_edits") or {}
    questions = deepcopy(edits.get("questions") or state.get("extracted_questions", []))
    visuals = apply_visual_edits(job, state.get("visual_assets", []), edits.get("visuals") or {})
    arranged = paper.arrange_paper(questions, visuals, state.get("paper_config") or {}, state.get("document_metadata"))
    ver = state.get("arrangement_version", 0) + 1
    (EXTRACTED_DIR / f"{job}_arranged_v{ver}.json").write_text(
        json.dumps(arranged, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"arranged_paper": arranged, "arrangement_version": ver}


def preview_node(state: JobState) -> dict:
    out = OUTPUT_DIR / state["job_id"] / "preview.pdf"
    paper.build_pdf(state["arranged_paper"], out, highlight=True)  # preview marks problems in red
    return {"preview_pdf_path": str(out)}


def human_review_node(state: JobState) -> dict:
    """Interrupts the graph; resumes with {'decision': approve|edit|reject, ...}."""
    resp = interrupt({"job_id": state["job_id"], "preview_pdf": state.get("preview_pdf_path"),
                      "quality_report": state.get("quality_report"), "errors": state.get("errors", [])[-10:]})
    decision = resp.get("decision")
    if decision not in ("approve", "edit", "reject"):
        raise ValueError(f"Invalid decision: {decision}")
    upd: dict[str, Any] = {"human_decision": decision}
    edits = deepcopy(state.get("human_edits") or {})
    new = resp.get("edits") or {}
    if "questions" in new:
        edits["questions"] = new["questions"]
    if "visuals" in new:
        edits["visuals"] = new["visuals"]
    if "paper_config" in new:
        upd["paper_config"] = {**(state.get("paper_config") or {}), **new["paper_config"]}
    if decision in ("edit", "approve") and edits:
        job, ver = state["job_id"], state.get("arrangement_version", 1)
        (EXTRACTED_DIR / f"{job}_corrected_v{state.get('extraction_version', 1)}.json").write_text(
            json.dumps(edits, ensure_ascii=False, indent=2), encoding="utf-8")  # saved separately from the original
    if decision == "reject":
        upd.update(human_edits={}, extraction_version=state.get("extraction_version", 1) + 1,
                   scan_instructions=resp.get("scan_instructions", state.get("scan_instructions", "")))
    else:
        upd["human_edits"] = edits
    return upd


def route_after_review(state: JobState) -> str:
    return {"approve": "pdf_generator_node", "edit": "arrangement_node",
            "reject": "preprocessing_node"}[state["human_decision"]]


def pdf_generator_node(state: JobState) -> dict:
    existing = state.get("final_pdf_path")
    if existing and Path(existing).exists():  # prevent duplicate generation
        return {}
    cfg = state["arranged_paper"]["config"]
    safe = lambda s: re.sub(r"[^A-Za-z0-9]+", "_", str(s or "")).strip("_") or "NA"
    subj = safe(cfg.get("subject"))
    if subj == "NA":  # e.g. subject written in Devanagari: fall back to the subject id
        subj = safe(state["subject"])
    out = OUTPUT_DIR / state["job_id"] / f"ANIKTRON_Question_Paper_{subj}_{safe(cfg.get('class'))}.pdf"
    info = paper.build_pdf(state["arranged_paper"], out)
    return {"final_pdf_path": str(out), "pdf_report": paper.check_pdf(out, state["arranged_paper"], info)}


def build_graph(checkpointer) -> Any:
    g = StateGraph(JobState)
    for name, fn in [("upload_node", upload_node), ("preprocessing_node", preprocessing_node),
                     ("extraction_node", extraction_node), ("visual_extraction_node", visual_extraction_node),
                     ("merge_extraction_node", merge_extraction_node), ("validation_node", validation_node),
                     ("extraction_retry_node", extraction_retry_node), ("arrangement_node", arrangement_node),
                     ("preview_node", preview_node), ("human_review_node", human_review_node),
                     ("pdf_generator_node", pdf_generator_node)]:
        g.add_node(name, fn)
    g.add_edge(START, "upload_node")
    g.add_edge("upload_node", "preprocessing_node")
    g.add_edge("preprocessing_node", "extraction_node")          # text and visual extraction run in parallel
    g.add_edge("preprocessing_node", "visual_extraction_node")
    g.add_edge("extraction_node", "merge_extraction_node")
    g.add_edge("visual_extraction_node", "merge_extraction_node")
    g.add_edge("merge_extraction_node", "validation_node")
    g.add_conditional_edges("validation_node", route_after_validation,
                            ["arrangement_node", "extraction_retry_node", "human_review_node"])
    g.add_edge("extraction_retry_node", "extraction_node")
    g.add_edge("arrangement_node", "preview_node")
    g.add_edge("preview_node", "human_review_node")
    g.add_conditional_edges("human_review_node", route_after_review,
                            ["pdf_generator_node", "arrangement_node", "preprocessing_node"])
    g.add_edge("pdf_generator_node", END)
    return g.compile(checkpointer=checkpointer)


_graph = None


def get_graph():
    global _graph
    if _graph is None:
        conn = sqlite3.connect(str(CHECKPOINT_DB), check_same_thread=False)
        _graph = build_graph(SqliteSaver(conn))  # persistent checkpoints
    return _graph


# --------------------------------------------------------------------------- #
# Job API used by the UI
# --------------------------------------------------------------------------- #
def _cfg(job_id: str) -> dict:
    return {"configurable": {"thread_id": job_id}, "recursion_limit": 80}


def _index() -> dict:
    return json.loads(JOBS_INDEX.read_text(encoding="utf-8")) if JOBS_INDEX.exists() else {}


def update_index(job_id: str, **kw: Any) -> None:
    idx = _index()
    idx.setdefault(job_id, {"created": datetime.now(timezone.utc).isoformat()}).update(kw)
    JOBS_INDEX.write_text(json.dumps(idx, indent=2, ensure_ascii=False), encoding="utf-8")


def list_jobs() -> list[dict]:
    return sorted(({"job_id": k, **v} for k, v in _index().items()), key=lambda j: j["created"], reverse=True)


def new_job_id() -> str:
    return uuid.uuid4().hex[:12]


def save_uploads(job_id: str, files: list[tuple[str, bytes]]) -> list[dict]:
    """Store uploads (in page order) under uploads/<job>/ keeping original names. Returns file records."""
    d = UPLOADS_DIR / job_id
    d.mkdir(parents=True, exist_ok=True)
    recs = []
    for i, (name, data) in enumerate(files, 1):
        safe = re.sub(r"[^\w.\- ]+", "_", Path(name).name)
        p = d / f"{i:02d}_{safe}"
        p.write_bytes(data)
        recs.append({"name": name, "path": str(p)})
    return recs


def validate_upload(name: str, size: int) -> Optional[str]:
    ext = Path(name).suffix.lower()
    if ext not in IMAGE_EXT | DOC_EXT:
        return f"{name}: unsupported format {ext or '(none)'}"
    if size > MAX_FILE_MB * 1024 * 1024:
        return f"{name}: larger than {MAX_FILE_MB:g} MB"
    return None


def _run(job_id: str, inp: Any, on_step: Optional[Callable[[str], None]]) -> dict:
    g = get_graph()
    try:
        for chunk in g.stream(inp, _cfg(job_id), stream_mode="updates"):
            for node in chunk:
                if on_step and node != "__interrupt__":
                    on_step(node)
    except Exception as e:
        update_index(job_id, status="error", error=f"{type(e).__name__}: {str(e)[:200]}")
        raise
    st = job_status(job_id)
    update_index(job_id, status=st["status"], pdf=st["values"].get("final_pdf_path"))
    return st


def start_job(job_id: str, files: list[dict], subject: str, paper_config: dict, name: str = "",
              scan_instructions: str = "", on_step: Optional[Callable[[str], None]] = None) -> dict:
    if get_graph().get_state(_cfg(job_id)).values:
        raise RuntimeError("This job already exists (duplicate processing prevented).")
    update_index(job_id, name=name or paper_config.get("exam_name") or "Untitled paper", subject=subject, status="running")
    init = {"job_id": job_id, "thread_id": job_id, "uploaded_files": files, "subject": subject,
            "scan_instructions": scan_instructions, "paper_config": paper_config, "extraction_version": 1,
            "arrangement_version": 0, "human_edits": {}, "extraction_history": [], "errors": []}
    return _run(job_id, init, on_step)


def resume_job(job_id: str, decision: str, edits: Optional[dict] = None, scan_instructions: str = "",
               on_step: Optional[Callable[[str], None]] = None) -> dict:
    if job_status(job_id)["status"] != "awaiting_approval":
        raise RuntimeError("Job is not waiting for review.")
    update_index(job_id, status="running")
    return _run(job_id, Command(resume={"decision": decision, "edits": edits or {},
                                        "scan_instructions": scan_instructions}), on_step)


def job_status(job_id: str) -> dict:
    snap = get_graph().get_state(_cfg(job_id))
    if not snap.values:
        return {"status": "unknown", "values": {}}
    if snap.next:
        waiting = any(getattr(t, "interrupts", None) for t in snap.tasks)
        return {"status": "awaiting_approval" if waiting else "interrupted", "values": snap.values}
    return {"status": "completed" if snap.values.get("final_pdf_path") else "unknown", "values": snap.values}
 
