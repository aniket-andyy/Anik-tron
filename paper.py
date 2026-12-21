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
from reportlab.platypus import (BaseDocTemplate, Frame, HRFlowable, Image as RLImage, Indenter,
                                NextPageTemplate, PageTemplate, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

ROOT = Path(__file__).resolve().parent
FONT_DIR = ROOT / "fonts"

# --------------------------------------------------------------------------- #
# Arrangement
# --------------------------------------------------------------------------- #
SECTION_ORDER = ["mcq", "fill_blank", "true_false", "very_short", "short", "long", "match", "other"]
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
    # school design
    "layout": "school", "section": "", "teacher": "", "contact": "", "address_lines": "",
    "footer_quote": "", "footer_author": "", "show_logo": True, "section_attempt": {},
}
PROFILE_PATH = ROOT / "branding" / "school_profile.json"
def _logo_path() -> Path | None:
    for n in ("school_logo.png", "school_logo.jpg"):
        if (ROOT / "branding" / n).exists():
            return ROOT / "branding" / n
    return None


LOGO_PATH = _logo_path()


def load_profile() -> dict:
    """School details (address, teacher, quote...) from branding/school_profile.json, editable without code."""
    import json
    try:
        return json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def fmt_frac(m: Any) -> str:
    """2 -> '2', 0.5 -> '½', 1.5 -> '1½'."""
    m = float(m)
    whole, frac = int(m), m - int(m)
    if abs(frac - 0.5) < 1e-9:
        return f"{whole}½" if whole else "½"
    return fmt_marks(m)


DEFAULT_INSTRUCTION = {
    "mcq": "Choose the correct answer.", "fill_blank": "Fill in the blanks.",
    "true_false": "Write True or False.", "match": "Match Column A with Column B.",
}
_NUM_WORDS = {1: "ONE", 2: "TWO", 3: "THREE", 4: "FOUR", 5: "FIVE", 6: "SIX", 7: "SEVEN", 8: "EIGHT"}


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
    cfg = {**DEFAULT_CONFIG, **load_profile(), **{k: v for k, v in config.items() if v not in (None, "")}}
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
        qs_ = buckets[t]
        marks = [_marks_of(q) for q in qs_]
        try:
            attempt = int(cfg["section_attempt"].get(t) or 0) or None
        except (TypeError, ValueError):
            attempt = None
        count = min(attempt, len(qs_)) if attempt else len(qs_)
        known = [m for m in marks if m is not None]
        formula, total = "", float(sum(known))
        if len(known) == len(marks) and marks and len(set(marks)) == 1:
            formula, total = f"{count} × {fmt_frac(marks[0])} = {fmt_frac(count * marks[0])}", count * marks[0]
        elif len(known) == len(marks) and marks and not attempt:
            formula = f"Total: {fmt_frac(total)}"
        instr = cfg["section_instructions"].get(t) or DEFAULT_INSTRUCTION.get(t, "")
        if not instr:
            instr = (f"Answer any {_NUM_WORDS.get(count, str(count))} of the following."
                     if attempt else "Answer the following questions.")
        sections.append({"title": f"Section {chr(65 + idx)}: {titles[t]}", "letter": chr(65 + idx),
                         "name": titles[t], "type": t, "instruction": instr, "attempt": attempt,
                         "formula": formula, "instructions": cfg["section_instructions"].get(t, ""),
                         "equal_marks": len(set(known)) <= 1, "marks_total": total, "questions": packed})

    # ---- problems to check (shown in the UI, highlighted red in the preview PDF)
    issues: list[dict] = []

    def add(level: str, scope: str, msg: str, sec: str | None = None, qid: str | None = None, pos: str = "") -> None:
        issues.append({"level": level, "scope": scope, "message": msg, "section": sec, "qid": qid, "pos": pos})

    seen: dict[str, str] = {}
    dups: dict[str, str] = {}
    for q in questions:
        key = _norm_text(q.get("text"))
        if key and len(key) > 8:
            if key in seen:
                dups[q["question_id"]] = seen[key]
            else:
                seen[key] = q["question_id"]
    grand = sum(s["marks_total"] for s in sections)
    mm_ = cfg.get("maximum_marks")
    if mm_ not in (None, ""):
        try:
            diff = float(mm_) - grand
            if abs(diff) > 1e-6:
                add("error", "paper", f"Total marks is {fmt_frac(mm_)} but the questions add up to {fmt_frac(grand)} "
                                      f"({'short by' if diff > 0 else 'over by'} {fmt_frac(abs(diff))}).", pos="Paper")
        except (TypeError, ValueError):
            add("error", "paper", "Maximum marks is not a number.", pos="Paper")
    pos_of: dict[str, str] = {}
    for sec, t in zip(sections, order):
        raws = buckets[t]
        for i, (pq, rq) in enumerate(zip(sec["questions"], raws)):
            letter = (chr(97 + i) if i < 26 else str(i + 1)) + ")"
            pos = f"Section {sec['letter']} · {letter}"
            pos_of[pq["question_id"]] = pos
            pq["letter"], pq["pos"], pq["issues"] = letter, pos, []

            def qadd(level: str, msg: str, _pq=pq, _sec=sec, _pos=pos) -> None:
                _pq["issues"].append({"level": level, "message": msg})
                add(level, "question", msg, _sec["letter"], _pq["question_id"], _pos)
            if not (rq.get("text") or "").strip():
                qadd("error", "question text is empty")
            if _marks_of(rq) is None:
                qadd("error", "marks not found")
            if t == "mcq" and len(rq.get("options") or []) < 2:
                qadd("error", f"needs at least 2 options (found {len(rq.get('options') or [])})")
            if rq.get("needs_review") or (rq.get("confidence") or 1) < 0.7:
                note = (rq.get("uncertainty_notes") or "").strip()
                qadd("warn", "handwriting may be misread" + (f": {note[:60]}" if note else ""))
        if sec["attempt"] and sec["attempt"] > len(sec["questions"]):
            add("warn", "section", f"'attempt any {sec['attempt']}' but only {len(sec['questions'])} question(s)", sec["letter"], pos=f"Section {sec['letter']}")
        known = {m for m in (_marks_of(q) for q in raws) if m is not None}
        if len(known) > 1 and not sec["attempt"]:
            add("warn", "section", "questions here have different marks (marks are shown per question)", sec["letter"], pos=f"Section {sec['letter']}")
        if t == "match" and sec["questions"] and _match_rows(sec["questions"]) is None:
            add("warn", "section", "could not build the Column A / Column B table: printed as plain lines", sec["letter"], pos=f"Section {sec['letter']}")
    for qid, first in dups.items():
        if qid in pos_of:
            msg = f"looks like a duplicate of {pos_of.get(first, first)}"
            for sec in sections:
                for pq in sec["questions"]:
                    if pq["question_id"] == qid:
                        pq["issues"].append({"level": "warn", "message": msg})
                        add("warn", "question", msg, sec["letter"], qid, pos_of[qid])
    order_key = {"error": 0, "warn": 1}
    issues.sort(key=lambda i: (order_key.get(i["level"], 2), i["scope"] != "paper"))
    warnings = [f"{i['pos'] or 'Paper'}: {i['message']}" for i in issues]
    return {"config": cfg, "sections": sections, "warnings": warnings, "issues": issues,
            "duplicates": [[v, k] for k, v in dups.items()], "total_marks": grand, "question_count": n}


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


def build_pdf(paper: dict, out_path: str | Path, highlight: bool = False) -> dict:
    """Render the arranged paper to an A4 PDF in the selected layout ('school' design or plain 'flat')."""
    if paper["config"].get("layout", "school") == "flat":
        return _build_pdf_flat(paper, out_path)
    return _build_pdf_school(paper, out_path, highlight)


def _build_pdf_flat(paper: dict, out_path: str | Path) -> dict:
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



NAVY = colors.HexColor("#1c2f5c")
BAND = colors.HexColor("#e6eaf4")
BOXBG = colors.HexColor("#f4f6fb")
BOXLINE = colors.HexColor("#c9d0e2")
GREY = colors.HexColor("#555b6e")
_ROMAN_B = re.compile(r"^(.*?\S)\s+(\((?:i|ii|iii|iv|v|vi|vii|viii|ix|x)\)\s.*)$", re.I)
_BLANK = re.compile(r"_{2,}|\.{4,}|…+|-{4,}")


def _split_match(text: str) -> tuple[str, str] | None:
    t = (text or "").strip()
    m = _ROMAN_B.match(t)
    if m:
        return m.group(1), m.group(2)
    parts = re.split(r"\t+|\s{3,}|\s*\|\s*|\s+[–—]\s+", t, maxsplit=1)
    return (parts[0].strip(), parts[1].strip()) if len(parts) == 2 and parts[0] and parts[1] else None


def _match_rows(questions: list[dict]) -> list[tuple[str, str]] | None:
    rows: list[tuple[str, str]] = []
    for q in questions:
        srcs = [s["text"] for s in q["sub_questions"]] or [ln for ln in q["text"].split("\n")[1:]] or []
        if not srcs and len(questions) > 1:
            srcs = [q["text"]]
        for s in srcs:
            r = _split_match(s)
            if not r:
                return None
            rows.append(r)
    return rows if len(rows) >= 2 else None


def _build_pdf_school(paper: dict, out_path: str | Path, highlight: bool = False) -> dict:
    """School design: logo header, navy title bar, info box, lettered section bars, footer quote, page border."""
    fonts = register_fonts()
    cfg = paper["config"]
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    W, H = A4
    LM = RM = 16 * mm
    TM, BM = 15 * mm, 25 * mm
    avail = W - LM - RM
    max_img_h = (H - TM - BM) * 0.35
    B, R = fonts["bold"], fonts["body"]
    shape = 1 if fonts["embedded"] else 0

    def S(name: str, **kw: Any) -> ParagraphStyle:
        base = dict(fontName=R, fontSize=10, leading=12.5, shaping=shape, bulletFontName=R, bulletFontSize=10)
        base.update(kw)
        return ParagraphStyle(name, **base)

    st = {
        "school": S("school", fontName=B, fontSize=24, leading=28, alignment=1, textColor=NAVY),
        "addr": S("addr", fontSize=9, leading=11, alignment=1, textColor=GREY),
        "title": S("title", fontName=B, fontSize=13, leading=16, alignment=1, textColor=colors.white),
        "info": S("info", fontSize=9.5, leading=12),
        "ins": S("ins", fontSize=8.8, leading=11, textColor=GREY, spaceBefore=5, spaceAfter=2),
        "bar": S("bar", fontName=B, fontSize=11.5, leading=14, textColor=NAVY),
        "barr": S("barr", fontName=B, fontSize=11.5, leading=14, textColor=NAVY, alignment=2),
        "badge": S("badge", fontName=B, fontSize=9.5, leading=11, textColor=colors.white, alignment=1),
        "q": S("q", fontSize=10.2, leading=13, leftIndent=9 * mm, bulletIndent=0, bulletFontName=B, bulletFontSize=10.2, spaceBefore=3),
        "item": S("item", leftIndent=14.5 * mm, bulletIndent=8 * mm, spaceBefore=2.5),
        "cell": S("cell", leftIndent=6.5 * mm, bulletIndent=0),
        "tf": S("tf", alignment=2),
        "sub": S("sub", leftIndent=21 * mm, bulletIndent=14.5 * mm, spaceBefore=1.5),
        "opt": S("opt", fontSize=9.8, leading=12),
        "th": S("th", fontName=B, fontSize=9.5, leading=12),
        "td": S("td", fontSize=9.5, leading=12),
    }
    missing: list[str] = []
    story: list = []
    mk = lambda t: markup(t, fonts)
    RED, AMBER, REDBG = "#c0172b", "#b45f06", colors.HexColor("#fde8ea")
    issues_all = paper.get("issues", []) if highlight else []

    def hl(body: str, q: dict) -> str:
        """Preview only: colour a problem question red/amber and say what is wrong."""
        qi = q.get("issues") or []
        if not (highlight and qi):
            return body
        col = RED if any(i["level"] == "error" for i in qi) else AMBER
        why = "; ".join(i["message"] for i in qi)
        return f'<font color="{col}">{body}</font> <font color="{col}" size="8">[CHECK: {escape(why)}]</font>'

    # ---- header: logo + school name + address
    head_cell = []
    if cfg.get("school_name"):
        head_cell.append(Paragraph(mk(cfg["school_name"]), st["school"]))
    for ln in str(cfg.get("address_lines") or "").split("\n"):
        if ln.strip():
            head_cell.append(Paragraph(mk(ln.strip()), st["addr"]))
    logo = None
    if cfg.get("show_logo", True) and LOGO_PATH:
        logo = RLImage(str(LOGO_PATH), width=24 * mm, height=24 * mm)
    if head_cell:
        ht = Table([[logo or "", head_cell, ""]], colWidths=[28 * mm, avail - 56 * mm, 28 * mm])
        ht.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        story += [ht, Spacer(1, 3 * mm)]

    # ---- navy title bar
    title = " • ".join(x for x in [str(cfg.get("exam_name") or "").upper(), str(cfg.get("subject") or "").upper()] if x)
    if title:
        tb = Table([[Paragraph(mk(title), st["title"])]], colWidths=[avail])
        tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("ROUNDEDCORNERS", [8, 8, 8, 8]),
                                ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        story += [tb, Spacer(1, 3 * mm)]

    # ---- info box
    mm_ = cfg.get("maximum_marks")
    fields = [("Class", cfg.get("class")), ("Section", cfg.get("section")),
              ("Max. Marks", fmt_marks(mm_) if mm_ not in (None, "") else ""),
              ("Teacher", cfg.get("teacher")), ("Contact", cfg.get("contact")), ("Time", cfg.get("duration"))]
    cells = [Paragraph(f"<b>{escape(l)}:</b> {mk(str(v))}", st["info"]) for l, v in fields if v]
    if cells:
        rows = [cells[i:i + 3] + [""] * (3 - len(cells[i:i + 3])) for i in range(0, len(cells), 3)]
        it = Table(rows, colWidths=[avail * 0.30, avail * 0.40, avail * 0.30])
        it.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), BOXBG), ("BOX", (0, 0), (-1, -1), 0.7, BOXLINE),
                                ("ROUNDEDCORNERS", [6, 6, 6, 6]), ("LEFTPADDING", (0, 0), (-1, -1), 9),
                                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                                ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        story.append(it)
    if cfg.get("general_instructions"):
        story.append(Paragraph("<b>Instructions:</b> " + mk(cfg["general_instructions"]), st["ins"]))
    paper_issues = [i for i in issues_all if i["scope"] == "paper"]
    if paper_issues:
        wb = Table([[[Paragraph(f'<font color="{RED}"><b>[CHECK]</b> {escape(i["message"])}</font>', st["info"])
                      for i in paper_issues]]], colWidths=[avail])
        wb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), REDBG), ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor(RED)),
                                ("ROUNDEDCORNERS", [4, 4, 4, 4]), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                                ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        story += [Spacer(1, 2 * mm), wb]
    story.append(Spacer(1, 2 * mm))

    def option_block(opts: list[str], left: float) -> list:
        n, longest = len(opts), max(len(o) for o in opts)
        cols = 4 if (n <= 4 and longest <= 24) else 2 if longest <= 52 else 1
        rows = [[Paragraph(mk(o), st["opt"]) for o in opts[i:i + cols]] for i in range(0, n, cols)]
        rows = [r + [""] * (cols - len(r)) for r in rows]
        w = (avail - left) / cols
        t = Table(rows, colWidths=[w] * cols, hAlign="LEFT")
        t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                               ("TOPPADDING", (0, 0), (-1, -1), 0.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 0.5)]))
        return [Indenter(left=left), t, Indenter(left=-left)]

    def text_of(t: str, sec_type: str) -> str:
        return mk(_BLANK.sub("_" * 22, t)) if sec_type == "fill_blank" else mk(t)

    for k, sec in enumerate(paper["sections"], 1):
        # section bar: [A] Title ........ 7 × 1 = 7
        badge = Table([[Paragraph(sec["letter"], st["badge"])]], colWidths=[6.2 * mm], rowHeights=[6.2 * mm])
        badge.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("ROUNDEDCORNERS", [2, 2, 2, 2]),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                   ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                                   ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        bar = Table([[badge, Paragraph(mk(sec["name"]), st["bar"]), Paragraph(mk(sec["formula"]), st["barr"])]],
                    colWidths=[10 * mm, avail - 10 * mm - 42 * mm, 42 * mm])
        sec_bad = [i for i in issues_all if i.get("section") == sec["letter"]]
        bar.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), REDBG if sec_bad else BAND), ("ROUNDEDCORNERS", [4, 4, 4, 4]),
                                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (0, 0), 4),
                                 ("RIGHTPADDING", (-1, 0), (-1, 0), 6), ("TOPPADDING", (0, 0), (-1, -1), 2),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        bar.keepWithNext = 1
        story += [Spacer(1, 2.5 * mm), bar]
        for si in [i for i in sec_bad if i["scope"] == "section"]:
            story.append(Paragraph(f'<font color="{RED}" size="8.5"><b>[CHECK]</b> {escape(si["message"])}</font>', st["ins"]))
        story.append(Paragraph(mk(sec["instruction"]), st["q"], bulletText=f"Q{k}."))
        story[-1].keepWithNext = 1

        stype, qs_ = sec["type"], sec["questions"]
        rows = _match_rows(qs_) if stype == "match" else None
        if rows:
            data = [[Paragraph("Column A", st["th"]), Paragraph("Column B", st["th"])]] + \
                   [[Paragraph(mk(a), st["td"]), Paragraph(mk(b), st["td"])] for a, b in rows]
            mt = Table(data, colWidths=[avail * 0.30, avail * 0.38], hAlign="LEFT")
            mt.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#8e98bd")),
                                    ("BACKGROUND", (0, 0), (-1, 0), BAND), ("LEFTPADDING", (0, 0), (-1, -1), 5),
                                    ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
            story += [Spacer(1, 1.5 * mm), Indenter(left=9 * mm), mt, Indenter(left=-9 * mm), Spacer(1, 2 * mm)]
            continue

        for i, q in enumerate(qs_):
            letter = (chr(97 + i) if i < 26 else str(i + 1)) + ")"
            body = text_of(q["text"], stype)
            if not sec["equal_marks"] and q["marks"] is not None:
                body += f"&nbsp;&nbsp;<b>[{fmt_frac(q['marks'])}]</b>"
            body = hl(body, q)
            if stype == "true_false":
                row = Table([[Paragraph(body, st["cell"], bulletText=letter),
                              Paragraph("(" + "&nbsp;" * 16 + ")", st["tf"])]],
                            colWidths=[avail - 8 * mm - 26 * mm, 26 * mm], hAlign="LEFT")
                row.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                                         ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                                         ("VALIGN", (0, 0), (-1, -1), "TOP")]))
                story += [Indenter(left=8 * mm), row, Indenter(left=-8 * mm)]
            else:
                story.append(Paragraph(body, st["item"], bulletText=letter))
            for v in q["visuals"]:
                story += _image_flowables(v["path"], v["width_pct"], avail, max_img_h, missing)
            if q["options"]:
                story += option_block(q["options"], 14.5 * mm)
            for j, s in enumerate(q["sub_questions"]):
                lab = s["label"] or ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"][j % 10] + ")"
                story.append(Paragraph(text_of(s["text"], stype), st["sub"], bulletText=lab))
                for v in s["visuals"]:
                    story += _image_flowables(v["path"], v["width_pct"], avail, max_img_h, missing)
                if s["options"]:
                    story += option_block(s["options"], 21 * mm)

    def border_and_footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(NAVY)
        canvas.setLineWidth(1)
        canvas.roundRect(7 * mm, 7 * mm, W - 14 * mm, H - 14 * mm, 4 * mm)  # page border
        canvas.setLineWidth(1.3)
        canvas.line(LM, 21 * mm, W - RM, 21 * mm)
        if cfg.get("footer_quote"):
            canvas.setFillColor(NAVY)
            canvas.setFont(B, 11)
            canvas.drawCentredString(W / 2, 15.5 * mm, str(cfg["footer_quote"]))
        canvas.setFillColor(GREY)
        canvas.setFont(R, 8.5)
        if cfg.get("footer_author"):
            canvas.drawRightString(W - RM, 10.5 * mm, str(cfg["footer_author"]))
        if cfg.get("page_numbering", True):
            canvas.drawString(LM, 10.5 * mm, f"Page {doc.page}")
        canvas.restoreState()

    def first_page(canvas, doc):
        border_and_footer(canvas, doc)

    def later_page(canvas, doc):
        """Continuation pages: small logo + school name so the logo is on every page."""
        border_and_footer(canvas, doc)
        canvas.saveState()
        y = H - 21 * mm
        if cfg.get("show_logo", True) and LOGO_PATH:
            canvas.drawImage(str(LOGO_PATH), LM, y, width=12 * mm, height=12 * mm, mask="auto")
        canvas.setFillColor(NAVY)
        canvas.setFont(B, 13)
        canvas.drawString(LM + 15 * mm, y + 4 * mm, str(cfg.get("school_name") or ""))
        canvas.setStrokeColor(BOXLINE)
        canvas.setLineWidth(0.8)
        canvas.line(LM, y - 2 * mm, W - RM, y - 2 * mm)
        canvas.restoreState()

    def frame(top: float) -> Frame:
        return Frame(LM, BM, avail, H - top - BM, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)

    doc = BaseDocTemplate(str(out_path), pagesize=A4, title=cfg.get("exam_name") or "Question Paper", author="ANIKTRON")
    doc.addPageTemplates([PageTemplate("first", [frame(TM)], onPage=first_page),
                          PageTemplate("later", [frame(26 * mm)], onPage=later_page)])
    doc.build([NextPageTemplate("later")] + story)
    return {"path": str(out_path), "notes": _font_notes(fonts, paper, missing), "missing_visuals": missing}


def _font_notes(fonts: dict, paper: dict, missing: list) -> list[str]:
    notes = []
    if not fonts["embedded"]:
        notes.append("No TrueType body font found: using built-in Times (limited Unicode, not embedded). "
                     "Install fonts-liberation (packages.txt) or put fonts/body-regular.ttf and body-bold.ttf.")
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
    return notes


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
"TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                                         ("VALIGN", (0, 0), (-1, -1), "TOP")]))
                story += [Indenter(left=8 * mm), row, Indenter(left=-8 * mm)]
            else:
                story.append(Paragraph(body, st["item"], bulletText=letter))
            for v in q["visuals"]:
                story += _image_flowables(v["path"], v["width_pct"], avail, max_img_h, missing)
            if q["options"]:
                story += option_block(q["options"], 14.5 * mm)
            for j, s in enumerate(q["sub_questions"]):
                lab = s["label"] or ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"][j % 10] + ")"
                story.append(Paragraph(text_of(s["text"], stype), st["sub"], bulletText=lab))
                for v in s["visuals"]:
                    story += _image_flowables(v["path"], v["width_pct"], avail, max_img_h, missing)
                if s["options"]:
                    story += option_block(s["options"], 21 * mm)

    def decorate(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(NAVY)
        canvas.setLineWidth(1)
        canvas.roundRect(7 * mm, 7 * mm, W - 14 * mm, H - 14 * mm, 4 * mm)  # page border
        canvas.setLineWidth(1.3)
        canvas.line(LM, 21 * mm, W - RM, 21 * mm)
        if cfg.get("footer_quote"):
            canvas.setFillColor(NAVY)
            canvas.setFont(B, 11)
            canvas.drawCentredString(W / 2, 15.5 * mm, str(cfg["footer_quote"]))
        canvas.setFillColor(GREY)
        canvas.setFont(R, 8.5)
        if cfg.get("footer_author"):
            canvas.drawRightString(W - RM, 10.5 * mm, str(cfg["footer_author"]))
        if cfg.get("page_numbering", True):
            canvas.drawString(LM, 10.5 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=LM, rightMargin=RM, topMargin=TM,
                            bottomMargin=BM, title=cfg.get("exam_name") or "Question Paper", author="ANIKTRON")
    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return {"path": str(out_path), "notes": _font_notes(fonts, paper, missing), "missing_visuals": missing}


def _font_notes(fonts: dict, paper: dict, missing: list) -> list[str]:
    notes = []
    if not fonts["embedded"]:
        notes.append("No TrueType body font found: using built-in Times (limited Unicode, not embedded). "
                     "Install fonts-liberation (packages.txt) or put fonts/body-regular.ttf and body-bold.ttf.")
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
    return notes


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
 
