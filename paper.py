"""ANIKTRON paper layer: arrangement + ReportLab PDF + PDF QA.

Pure functions (no LangGraph / Pydantic) so they can be tested without API keys.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (HRFlowable, Image as RLImage, Indenter, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parent
FONT_DIR = ROOT / "fonts"

# --------------------------------------------------------------------------- #
# Arrangement
# --------------------------------------------------------------------------- #
SECTION_ORDER = ["mcq", "fill_blank", "true_false", "match", "very_short", "short", "long", "other"]
SECTION_TITLES = {
    "mcq": "Multiple Choice Questions", "fill_blank": "Fill in the Blanks",
    "true_false": "True or False", "match": "Match the Following",
    "very_short": "Very Short Answer Questions", "short": "Short Answer Questions",
    "long": "Long Answer Questions", "other": "Questions",
}
DEFAULT_CONFIG: dict[str, Any] = {
    "school_name": "", "exam_name": "", "class": "", "subject": "",
    "maximum_marks": None, "duration": "", "question_order": "by_type",
    "section_titles": {}, "section_instructions": {}, "general_instructions": "",
    "page_numbering": True,
}


def normalize_type(t: Any) -> str:
    k = re.sub(r"[^a-z]+", " ", str(t or "").lower()).strip()
    if "mcq" in k or "multiple" in k or "objective" in k:
        return "mcq"
    if "blank" in k:
        return "fill_blank"
    if "true" in k or "false" in k:
        return "true_false"
    if "match" in k:
        return "match"
    if "very short" in k:
        return "very_short"
    if "short" in k:
        return "short"
    if "long" in k or "essay" in k:
        return "long"
    return "other"


def classify_question(q: dict) -> str:
    t = normalize_type(q.get("question_type"))
    if t != "other":
        return t
    if len(q.get("options") or []) >= 2:
        return "mcq"
    if re.search(r"_{3,}|\.{4,}|…{2,}", q.get("text") or ""):
        return "fill_blank"
    m = q.get("marks")
    if m is not None:  # classification from marks the paper itself states; marks are never invented
        return "very_short" if m <= 1 else "short" if m <= 3 else "long"
    return "other"


def _norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", (s or "").lower())).strip()


def _marks_of(q: dict) -> float | None:
    if q.get("marks") is not None:
        return float(q["marks"])
    subs = [s.get("marks") for s in q.get("sub_questions") or [] if s.get("marks") is not None]
    return float(sum(subs)) if subs else None


def fmt_marks(m: Any) -> str:
    if m is None:
        return ""
    m = float(m)
    return str(int(m)) if m == int(m) else str(m)


def arrange_paper(questions: list[dict], visuals: list[dict], config: dict, metadata: dict | None = None) -> dict:
    """Group questions into sections and number them. Never edits wording or invents marks."""
    metadata = metadata or {}
    cfg = {**DEFAULT_CONFIG, **{k: v for k, v in config.items() if v is not None}}
    for k_cfg, k_meta in [("school_name", "school_name"), ("exam_name", "exam_name"), ("class", "class"),
                          ("subject", "subject"), ("duration", "duration")]:
        if not cfg.get(k_cfg) and metadata.get(k_meta):
            cfg[k_cfg] = str(metadata[k_meta])
    if cfg.get("maximum_marks") in (None, "") and metadata.get("maximum_marks") not in (None, ""):
        try:
            cfg["maximum_marks"] = float(re.search(r"\d+(\.\d+)?", str(metadata["maximum_marks"])).group())
        except Exception:
            pass

    vmap = {v["visual_id"]: v for v in visuals}

    def vis_list(q: dict) -> list[dict]:
        out = []
        for vid in q.get("visual_references") or []:
            v = vmap.get(vid)
            if v:
                out.append({"visual_id": vid, "path": v.get("edited_crop") or v.get("source_crop"),
                            "width_pct": float(v.get("width_pct") or 60)})
        return out

    def pack(q: dict, n: int) -> dict:
        return {
            "display_number": n, "question_id": q["question_id"], "original_number": q.get("original_number"),
            "text": q.get("text") or "", "marks": q.get("marks"), "options": list(q.get("options") or []),
            "visuals": vis_list(q), "needs_review": bool(q.get("needs_review")),
            "confidence": q.get("confidence", 0.0), "uncertainty_notes": q.get("uncertainty_notes", ""),
            "sub_questions": [{"label": s.get("original_number") or "", "text": s.get("text") or "",
                               "marks": s.get("marks"), "options": list(s.get("options") or []),
                               "visuals": vis_list(s)} for s in q.get("sub_questions") or []],
        }

    warnings: list[str] = []
    buckets: dict[str, list[dict]] = {}
    if cfg["question_order"] == "original":
        buckets["other"] = list(questions)
        titles = {"other": cfg["section_titles"].get("other") or "Questions"}
        order = ["other"]
    else:
        for q in questions:
            buckets.setdefault(classify_question(q), []).append(q)
        titles = {t: cfg["section_titles"].get(t) or SECTION_TITLES[t] for t in SECTION_ORDER}
        order = [t for t in SECTION_ORDER if t in buckets]

    sections, n = [], 0
    for idx, t in enumerate(order):
        packed = []
        for q in buckets[t]:
            n += 1
            packed.append(pack(q, n))
        total = sum(_marks_of(q) or 0 for q in buckets[t])
        sections.append({"title": f"Section {chr(65 + idx)}: {titles[t]}", "type": t,
                         "instructions": cfg["section_instructions"].get(t, ""),
                         "marks_total": total, "questions": packed})

    # flags
    seen: dict[str, str] = {}
    duplicates = []
    for q in questions:
        key = _norm_text(q.get("text"))
        if key and len(key) > 8:
            if key in seen:
                duplicates.append([seen[key], q["question_id"]])
            else:
                seen[key] = q["question_id"]
    for a, b in duplicates:
        warnings.append(f"Possible duplicate questions: {a} and {b} (kept both).")
    missing = [q["question_id"] for q in questions if _marks_of(q) is None]
    if missing:
        warnings.append(f"{len(missing)} question(s) have no marks on the paper (left blank, not invented).")
    grand = sum(s["marks_total"] for s in sections)
    mm_ = cfg.get("maximum_marks")
    if mm_ not in (None, "") and not missing:
        try:
            if abs(float(mm_) - grand) > 1e-6:
                warnings.append(f"Question marks total {fmt_marks(grand)} but maximum marks is {fmt_marks(mm_)}.")
        except (TypeError, ValueError):
            warnings.append("Maximum marks is not a number.")
    return {"config": cfg, "sections": sections, "warnings": warnings,
            "duplicates": duplicates, "total_marks": grand, "question_count": n}


# --------------------------------------------------------------------------- #
# Fonts
# --------------------------------------------------------------------------- #
_FONT_CANDIDATES = {
    "regular": [FONT_DIR / "body-regular.ttf", "C:/Windows/Fonts/times.ttf",
                "/Library/Fonts/Times New Roman.ttf", "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
                "/usr/share/fonts/truetype/msttcorefonts/Times_New_Roman.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"],
    "bold": [FONT_DIR / "body-bold.ttf", "C:/Windows/Fonts/timesbd.ttf",
             "/Library/Fonts/Times New Roman Bold.ttf", "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf",
             "/usr/share/fonts/truetype/msttcorefonts/Times_New_Roman_Bold.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"],
    "deva": [FONT_DIR / "devanagari.ttf", "C:/Windows/Fonts/Nirmala.ttf",
             "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
             "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Regular.ttf",
             "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf"],
}
_fonts_cache: dict | None = None


def _deva_candidates() -> list:
    """Fixed paths first, then any Devanagari-capable .ttf installed on the system (Noto, Lohit, Mukta...)."""
    cands: list = list(_FONT_CANDIDATES["deva"])
    found: list[Path] = []
    for root in ("/usr/share/fonts", "/usr/local/share/fonts", str(Path.home() / ".fonts")):
        r = Path(root)
        if r.exists():
            found += [f for f in r.rglob("*.ttf") if re.search(r"devanagari|deva|mukta|hind|mangal|nirmala", f.name, re.I)]
    found.sort(key=lambda f: ("[" in f.name or "VF" in f.name, "Regular" not in f.name, "UI" in f.name, len(f.name)))
    return cands + found


def register_fonts() -> dict:
    global _fonts_cache
    if _fonts_cache:
        return _fonts_cache

    def first(key: str, name: str) -> str | None:
        for c in (_deva_candidates() if key == "deva" else _FONT_CANDIDATES[key]):
            if Path(c).exists():
                try:
                    pdfmetrics.registerFont(TTFont(name, str(c)))
                    return name
                except Exception:
                    continue
        return None

    body, bold, deva = first("regular", "ANK-Body"), first("bold", "ANK-Bold"), first("deva", "ANK-Deva")
    if body and bold:
        pdfmetrics.registerFontFamily("ANK-Body", normal="ANK-Body", bold="ANK-Bold",
                                      italic="ANK-Body", boldItalic="ANK-Bold")
    _fonts_cache = {"body": body or "Times-Roman", "bold": bold or "Times-Bold", "deva": deva,
                    "embedded": bool(body)}
    return _fonts_cache


_DEVA = re.compile(r"[\u0900-\u097F\u200c\u200d]+")


def markup(text: str, fonts: dict) -> str:
    t = escape(text or "").replace("\t", "    ")
    t = "\n".join(re.sub(r"^( +)", lambda m: "&nbsp;" * len(m.group(1)), ln) for ln in t.split("\n"))
    t = t.replace("\n", "<br/>")
    if fonts.get("deva"):
        t = _DEVA.sub(lambda m: f'<font name="{fonts["deva"]}">{m.group()}</font>', t)
    return t


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #
def _image_flowables(path: str | None, width_pct: float, avail_w: float, max_h: float, missing: list) -> list:
    try:
        iw, ih = ImageReader(str(path)).getSize()
    except Exception:
        missing.append(str(path))
        return []
    w = (avail_w - 12 * mm) * max(10, min(100, width_pct)) / 100
    h = w * ih / iw
    if h > max_h:
        w, h = w * max_h / h, max_h
    return [Indenter(left=10 * mm), RLImage(str(path), width=w, height=h, hAlign="LEFT"),
            Indenter(left=-10 * mm), Spacer(1, 3 * mm)]


def build_pdf(paper: dict, out_path: str | Path) -> dict:
    """Render the arranged paper to an A4 PDF. Returns notes about fonts / missing diagrams."""
    fonts = register_fonts()
    cfg = paper["config"]
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    LM = RM = 20 * mm
    TM, BM = 18 * mm, 20 * mm
    avail_w = A4[0] - LM - RM
    max_img_h = (A4[1] - TM - BM) * 0.42
    B, R = fonts["bold"], fonts["body"]
    st = {
        "school": ParagraphStyle("school", fontName=B, fontSize=17, leading=21, alignment=1),
        "exam": ParagraphStyle("exam", fontName=B, fontSize=13, leading=17, alignment=1),
        "meta": ParagraphStyle("meta", fontName=R, fontSize=11, leading=14),
        "metar": ParagraphStyle("metar", fontName=R, fontSize=11, leading=14, alignment=2),
        "gen": ParagraphStyle("gen", fontName=R, fontSize=10, leading=13, spaceBefore=4, spaceAfter=4),
        "sec": ParagraphStyle("sec", fontName=B, fontSize=12.5, leading=16, spaceBefore=10, spaceAfter=3,
                              keepWithNext=1),
        "secins": ParagraphStyle("secins", fontName=R, fontSize=10.5, leading=13, spaceAfter=4, keepWithNext=1),
        "q": ParagraphStyle("q", fontName=R, fontSize=11.5, leading=15, leftIndent=10 * mm, bulletIndent=0,
                            bulletFontName=B, bulletFontSize=11.5, spaceBefore=4),
        "opt": ParagraphStyle("opt", fontName=R, fontSize=11, leading=14, leftIndent=16 * mm),
        "sub": ParagraphStyle("sub", fontName=R, fontSize=11, leading=14, leftIndent=20 * mm,
                              bulletIndent=11 * mm, bulletFontName=R, bulletFontSize=11, spaceBefore=2),
        "subopt": ParagraphStyle("subopt", fontName=R, fontSize=11, leading=14, leftIndent=26 * mm),
    }
    shape = 1 if fonts["embedded"] else 0  # complex-script shaping (uses uharfbuzz when installed)
    for _st in st.values():
        _st.shaping = shape
    missing: list[str] = []
    story: list = []
    if cfg.get("school_name"):
        story.append(Paragraph(markup(cfg["school_name"], fonts), st["school"]))
    if cfg.get("exam_name"):
        story.append(Paragraph(markup(cfg["exam_name"], fonts), st["exam"]))
    story.append(Spacer(1, 3 * mm))
    left = " &nbsp;|&nbsp; ".join(markup(f"{lbl}: {cfg[k]}", fonts) for lbl, k in
                                  [("Class", "class"), ("Subject", "subject")] if cfg.get(k))
    right = " &nbsp;|&nbsp; ".join(x for x in [
        markup(f"Maximum Marks: {fmt_marks(cfg['maximum_marks'])}", fonts) if cfg.get("maximum_marks") not in (None, "") else "",
        markup(f"Time: {cfg['duration']}", fonts) if cfg.get("duration") else ""] if x)
    if left or right:
        t = Table([[Paragraph(left, st["meta"]), Paragraph(right, st["metar"])]],
                  colWidths=[avail_w * 0.5, avail_w * 0.5])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        story.append(t)
    story.append(HRFlowable(width="100%", thickness=1, color=colors.black, spaceBefore=3, spaceAfter=3))
    if cfg.get("general_instructions"):
        story.append(Paragraph("<b>General Instructions:</b><br/>" + markup(cfg["general_instructions"], fonts), st["gen"]))
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.grey, spaceAfter=2))

    def marks_tag(m: Any) -> str:
        return f"&nbsp;&nbsp;<b>[{fmt_marks(m)}]</b>" if m is not None else ""

    for sec in paper["sections"]:
        story.append(Paragraph(markup(sec["title"], fonts).replace("&amp;", "&amp;"), st["sec"]))
        if sec.get("instructions"):
            story.append(Paragraph("<i>" + markup(sec["instructions"], fonts) + "</i>", st["secins"]))
        for q in sec["questions"]:
            story.append(Paragraph(markup(q["text"], fonts) + marks_tag(q["marks"]), st["q"],
                                   bulletText=f"{q['display_number']}."))
            for v in q["visuals"]:
                story += _image_flowables(v["path"], v["width_pct"], avail_w, max_img_h, missing)
            for o in q["options"]:
                story.append(Paragraph(markup(o, fonts), st["opt"]))
            for s in q["sub_questions"]:
                story.append(Paragraph(markup(s["text"], fonts) + marks_tag(s["marks"]), st["sub"],
                                       bulletText=s["label"] or "•"))
                for v in s["visuals"]:
                    story += _image_flowables(v["path"], v["width_pct"], avail_w, max_img_h, missing)
                for o in s["options"]:
                    story.append(Paragraph(markup(o, fonts), st["subopt"]))
            story.append(Spacer(1, 2 * mm))

    def footer(canvas, doc):
        if cfg.get("page_numbering", True):
            canvas.saveState()
            canvas.setFont(R, 9)
            canvas.drawCentredString(A4[0] / 2, 10 * mm, f"Page {doc.page}")
            canvas.restoreState()

    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=LM, rightMargin=RM, topMargin=TM,
                            bottomMargin=BM, title=cfg.get("exam_name") or "Question Paper", author="ANIKTRON")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)

    notes = []
    if not fonts["embedded"]:
        notes.append("No TrueType body font found: using built-in Times (limited Unicode, not embedded). "
                     "Put a font at fonts/body-regular.ttf and fonts/body-bold.ttf.")
    alltext = " ".join(q["text"] for s in paper["sections"] for q in s["questions"])
    if _DEVA.search(alltext):
        if not fonts["deva"]:
            notes.append("Devanagari text found but no Devanagari font: put one at fonts/devanagari.ttf.")
        else:
            try:
                import uharfbuzz  # noqa: F401
                notes.append("Devanagari text present: shaped with HarfBuzz. Still check the PDF visually.")
            except ImportError:
                notes.append("Devanagari text present but uharfbuzz is not installed: matras/conjuncts may be "
                             "mispositioned. Add uharfbuzz to requirements.txt.")
    if missing:
        notes.append(f"{len(missing)} diagram image(s) could not be loaded.")
    return {"path": str(out_path), "notes": notes, "missing_visuals": missing}


def render_pdf_pages(pdf_path: str | Path, dpi: int = 80, max_pages: int = 30) -> list[bytes]:
    """PNG bytes for each PDF page (needs PyMuPDF)."""
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz  # older PyMuPDF
    out = []
    with fitz.open(str(pdf_path)) as d:
        for i, p in enumerate(d):
            if i >= max_pages:
                break
            out.append(p.get_pixmap(dpi=dpi).tobytes("png"))
    return out


def check_pdf(pdf_path: str | Path, paper: dict, build_info: dict) -> dict:
    """Quality checks: page size, overflow, missing diagrams, numbering, marks."""
    issues: list[str] = []
    rep: dict[str, Any] = {"issues": issues, "notes": build_info.get("notes", [])}
    nums = [q["display_number"] for s in paper["sections"] for q in s["questions"]]
    if nums != list(range(1, len(nums) + 1)):
        issues.append("Question numbering is not sequential.")
    if build_info.get("missing_visuals"):
        issues.append(f"Missing diagrams: {len(build_info['missing_visuals'])}")
    issues += paper.get("warnings", [])
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        with fitz.open(str(pdf_path)) as d:
            rep["pages"] = len(d)
            for i, p in enumerate(d, 1):
                w, h = p.rect.width, p.rect.height
                if abs(w - 595.28) > 2 or abs(h - 841.89) > 2:
                    issues.append(f"Page {i} is not A4 ({w:.0f}x{h:.0f} pt).")
                for b in p.get_text("blocks"):
                    if b[2] > w - 40 or b[3] > h - 10:
                        issues.append(f"Page {i}: content may touch or overflow the margin.")
                        break
    except ImportError:
        rep["pages"] = None
        issues.append("PyMuPDF not installed: page-size and overflow checks skipped.")
    rep["ok"] = not any(not i.startswith(("Possible duplicate", "PyMuPDF")) for i in issues)
    return rep
 
