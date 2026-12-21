"""ANIKTRON Streamlit interface. Run with:  streamlit run ui.py"""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import os

import streamlit as st

# Make Streamlit secrets visible to the backend (works for top-level keys; nested sections are flattened too).
try:
    for _k, _v in st.secrets.items():
        if isinstance(_v, (str, int, float)):
            os.environ.setdefault(_k, str(_v))
        elif hasattr(_v, "items"):
            for _k2, _v2 in _v.items():
                if isinstance(_v2, (str, int, float)):
                    os.environ.setdefault(_k2, str(_v2))
except Exception:
    pass

import main as backend
import paper

from pathlib import Path as _P
BRAND_DIR = _P(__file__).resolve().parent / "branding"
try:
    from PIL import Image as _PILImage
    _icon = _PILImage.open(BRAND_DIR / "school_logo.jpg")
except Exception:
    _icon = "🟩"
st.set_page_config(page_title="ANIK-TRON · SN CBSE Birpur", page_icon=_icon, layout="centered")

st.markdown("""
<style>
.stApp{background:#efeae2}
.block-container{max-width:760px;padding-top:3.2rem;padding-bottom:3rem}
header[data-testid="stHeader"]{background:transparent}
html,body,[class*="css"]{font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
/* header */
.wa-header{background:linear-gradient(135deg,#008069,#00a884);color:#fff;border-radius:18px;padding:16px 18px;
  display:flex;gap:14px;align-items:center;box-shadow:0 4px 14px rgba(0,128,105,.25)}
.wa-logo{width:62px;height:62px;border-radius:50%;object-fit:cover;border:3px solid #fff;background:#fff;flex:none}
.wa-title{font-size:1.45rem;font-weight:800;line-height:1.15;letter-spacing:.01em;color:#fff}
.wa-sub{font-size:.85rem;color:#d9fdd3;margin-top:3px;letter-spacing:.03em}
/* stepper */
.stepper{position:relative;display:flex;margin:16px 0 10px;background:#fff;border-radius:16px;padding:14px 4px 10px;
  box-shadow:0 1px 2px rgba(11,20,26,.15)}
.track{position:absolute;top:28px;left:10%;right:10%;height:4px;background:#d1d7db;border-radius:4px}
.fill{height:100%;background:#00a884;border-radius:4px;transition:width .6s ease}
.stp{flex:1;text-align:center;position:relative;z-index:1}
.dot{width:32px;height:32px;line-height:32px;border-radius:50%;margin:0 auto;font-weight:700;font-size:.85rem;background:#d1d7db;color:#fff}
.stp.done .dot{background:#00a884}
.stp.now .dot{background:#00a884;box-shadow:0 0 0 5px rgba(0,168,132,.25);animation:pulse 1.4s infinite}
.stp.fail .dot{background:#ea0038;box-shadow:0 0 0 5px rgba(234,0,56,.2)}
.lbl{font-size:.7rem;color:#667781;margin-top:5px}
.stp.now .lbl,.stp.fail .lbl{color:#111b21;font-weight:700}
@keyframes pulse{50%{box-shadow:0 0 0 9px rgba(0,168,132,.08)}}
/* hero + developer */
.hero{background:#fff;border-radius:6px 18px 18px 18px;padding:18px 20px;margin:8px 0;box-shadow:0 1px 2px rgba(11,20,26,.15)}
.wordmark{font-size:2.3rem;font-weight:900;letter-spacing:.08em;line-height:1;
  background:linear-gradient(90deg,#008069,#25d366);-webkit-background-clip:text;background-clip:text;color:transparent}
.tagline{color:#667781;margin-top:6px;font-size:.95rem}
.dev{display:flex;gap:16px;align-items:center;background:#fff;border-radius:18px;padding:16px 18px;margin:10px 0;
  box-shadow:0 1px 2px rgba(11,20,26,.15)}
.dev-av{width:84px;height:84px;border-radius:50%;object-fit:cover;flex:none;padding:3px;
  background:linear-gradient(135deg,#25d366,#008069)}
.dev-label{font-size:.72rem;letter-spacing:.18em;text-transform:uppercase;color:#667781;font-weight:700}
.dev-name{font-size:1.55rem;font-weight:900;color:#111b21;line-height:1.1;margin:2px 0 8px}
.pill{display:inline-block;padding:5px 14px;margin:0 6px 4px 0;border-radius:999px;background:#d9fdd3;color:#075e54!important;
  font-weight:700;font-size:.8rem;text-decoration:none!important;border:1px solid #b7e8b0}
.pill:hover{background:#25d366;color:#fff!important}
.dev.sm .dev-av{width:52px;height:52px}.dev.sm .dev-name{font-size:1.15rem;margin-bottom:4px}
/* streamlit widgets */
[data-testid="stMetric"]{background:#fff;border-radius:14px;padding:10px 14px;box-shadow:0 1px 2px rgba(11,20,26,.15)}
[data-testid="stExpander"]{background:#fff;border:0;border-radius:14px;box-shadow:0 1px 2px rgba(11,20,26,.15)}
.stButton>button,.stDownloadButton>button{border-radius:999px;font-weight:700}
.stButton>button[kind="primary"],.stDownloadButton>button[kind="primary"]{background:#00a884;border:0;color:#fff}
[data-testid="stFileUploaderDropzone"]{border:2px dashed #00a884;border-radius:16px;background:#fff;padding:2rem 1rem}
[data-testid="stAlert"]{border-radius:12px}
h1,h2,h3{color:#111b21}
</style>""", unsafe_allow_html=True)

PAGES = ["Home", "New Scan", "Extracted", "Arrange",
         "Approve", "PDF"]
STEP_LABELS = {"upload_node": "Validating upload", "preprocessing_node": "Preprocessing images",
               "extraction_node": "Extracting text", "visual_extraction_node": "Extracting diagrams",
               "merge_extraction_node": "Merging", "validation_node": "Validating",
               "extraction_retry_node": "Retrying extraction", "arrangement_node": "Arranging paper",
               "preview_node": "Building preview", "human_review_node": "Waiting for review",
               "pdf_generator_node": "Generating final PDF"}
STEP_ORDER = list(STEP_LABELS)



import base64
import html as _html

GITHUB_URL = "https://github.com/aniket-andyy"
LINKEDIN_URL = ("https://www.linkedin.com/in/aniket-sharma-42a700418?utm_source=share_via"
                "&utm_content=profile&utm_medium=member_android")
STAGES = ["Upload", "Extraction", "Arrangement", "Approval", "PDF"]
# graph node that just finished -> stage that is running next
NODE_STAGE = {"upload_node": 1, "preprocessing_node": 1, "extraction_node": 1, "visual_extraction_node": 1,
              "merge_extraction_node": 1, "extraction_retry_node": 1, "validation_node": 2,
              "arrangement_node": 2, "preview_node": 3, "human_review_node": 3, "pdf_generator_node": 5}


def img_uri(name: str) -> str:
    p = BRAND_DIR / name
    if not p.exists():
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode()


def header_html() -> str:
    logo = img_uri("school_logo.jpg")
    img = f'<img class="wa-logo" src="{logo}"/>' if logo else ""
    return (f'<div class="wa-header">{img}<div><div class="wa-title">SN CBSE BIRPUR, SUPAUL</div>'
            f'<div class="wa-sub">ANIK-TRON · a Question Scanner to PDF</div></div></div>')


def hero_html() -> str:
    return ('<div class="hero"><div class="wordmark">ANIK-TRON</div>'
            '<div class="tagline">a Question Scanner to PDF<br>Photo of a handwritten paper in, '
            'print-ready question paper out.</div></div>')


def dev_card_html(small: bool = False) -> str:
    av = img_uri("developer.jpg")
    img = f'<img class="dev-av" src="{av}"/>' if av else ""
    return (f'<div class="dev{" sm" if small else ""}">{img}<div><div class="dev-label">Developer</div>'
            f'<div class="dev-name">ANIKET SHARMA</div>'
            f'<a class="pill" href="{_html.escape(GITHUB_URL)}" target="_blank">GitHub</a>'
            f'<a class="pill" href="{_html.escape(LINKEDIN_URL)}" target="_blank">LinkedIn</a></div></div>')


def stepper_html(active: int, failed: bool = False) -> str:
    n = len(STAGES)
    pct = min(active, n - 1) / (n - 1) * 100
    items = []
    for i, name in enumerate(STAGES):
        if i < active:
            cls, mark = "done", "✓"
        elif i == active:
            cls, mark = ("fail", "!") if failed else ("now", str(i + 1))
        else:
            cls, mark = "todo", str(i + 1)
        items.append(f'<div class="stp {cls}"><div class="dot">{mark}</div><div class="lbl">{name}</div></div>')
    return f'<div class="stepper"><div class="track"><div class="fill" style="width:{pct}%"></div></div>{"".join(items)}</div>'


def stage_of(stt: dict | None) -> tuple[int, bool]:
    if not stt or not stt.get("values"):
        return 0, False
    v = stt["values"]
    if stt["status"] == "completed":
        return 5, False
    if stt["status"] == "awaiting_approval":
        return (3, False) if v.get("arranged_paper") else (1, True)
    return 1, False

# ----------------------------------------------------------------------------- helpers
def current_job() -> str | None:
    return st.query_params.get("job")


def goto(page: str) -> None:
    st.session_state["goto"] = page
    st.rerun()


def set_job(job_id: str) -> None:
    st.query_params["job"] = job_id  # survives a browser refresh


def run_with_progress(label: str, fn, *args, **kw):
    note = st.empty()
    note.caption("⏳ " + label + "…")

    def on_step(node: str) -> None:
        SLOT.markdown(stepper_html(NODE_STAGE.get(node, 1)), unsafe_allow_html=True)
        note.caption("⏳ " + STEP_LABELS.get(node, node) + "…")
    try:
        res = fn(*args, on_step=on_step, **kw)
        note.empty()
        return res
    except Exception as e:
        note.empty()
        SLOT.markdown(stepper_html(1, True), unsafe_allow_html=True)
        st.error(f"Processing failed: {type(e).__name__}: {str(e)[:300]}")
        return None


def load_status() -> dict | None:
    j = current_job()
    if not j:
        return None
    try:
        return backend.job_status(j)
    except Exception as e:
        st.error(f"Could not load job: {e}")
        return None


def confidence_badge(c: float, review: bool) -> str:
    return ("🔴" if c < 0.6 else "🟡" if (c < 0.85 or review) else "🟢") + f" {c:.0%}"


def show_pdf(path: str | None, key: str) -> None:
    if not path or not Path(path).exists():
        st.info("No PDF yet.")
        return
    try:
        pages = paper.render_pdf_pages(path, dpi=90)
    except ImportError:
        st.warning("Install PyMuPDF (pip install pymupdf) to preview PDF pages here.")
        return
    n = len(pages)
    p = st.number_input("Page", 1, max(n, 1), 1, key=f"{key}_pg") if n > 1 else 1
    st.image(pages[p - 1], caption=f"Page {p} of {n}", width="stretch")


def need_review_state(stt: dict | None) -> bool:
    if not stt or stt["status"] != "awaiting_approval":
        st.info("Nothing to review yet. Upload and scan a paper first.")
        return False
    return True


def no_paper(v: dict) -> bool:
    """True (and shows the reason + rescan) when extraction produced nothing to arrange."""
    if v.get("arranged_paper"):
        return False
    st.error("No questions were extracted, so there is nothing to review yet.")
    errs = (v.get("quality_report") or {}).get("errors", []) + v.get("errors", [])[-8:]
    for e in errs:
        st.warning(e)
    st.caption("Fix the cause above (usually the API key or model), then rescan the same upload.")
    note = st.text_input("Rescan instructions (optional)", key="nopaper_note")
    if st.button("↩ Rescan now", type="primary"):
        res = run_with_progress("Rescanning", backend.resume_job, current_job(), "reject", None, scan_instructions=note)
        if res:
            st.session_state.pop("wc_key", None)
            goto("Extracted")
    return True


# ----------------------------------------------------------------------------- pages
def page_dashboard() -> None:
    st.markdown(hero_html(), unsafe_allow_html=True)
    st.markdown(dev_card_html(), unsafe_allow_html=True)
    jobs = backend.list_jobs()
    c1, c2, c3 = st.columns(3)
    c1.metric("Papers", len(jobs))
    c2.metric("Awaiting review", sum(j.get("status") == "awaiting_approval" for j in jobs))
    c3.metric("Completed", sum(j.get("status") == "completed" for j in jobs))
    if st.button("➕ New question paper", type="primary"):
        st.query_params.clear()
        st.session_state.pop("pages", None)
        goto("New Scan")
    st.subheader("Recent projects")
    if not jobs:
        st.info("No projects yet.")
    for j in jobs[:15]:
        a, b, c, d = st.columns([4, 2, 2, 1])
        a.write(f"**{j.get('name', j['job_id'])}**  \n`{j['job_id']}`")
        b.write(j.get("subject", ""))
        b.caption(j["created"][:16].replace("T", " "))
        c.write({"awaiting_approval": "🟠 Awaiting review", "completed": "🟢 Completed", "running": "🔵 Running",
                 "error": "🔴 Error"}.get(j.get("status"), j.get("status", "")))
        if j.get("error"):
            c.caption(j["error"])
        if d.button("Open", key=f"open_{j['job_id']}"):
            set_job(j["job_id"])
            goto("PDF" if j.get("status") == "completed" else "Approve")


def page_upload() -> None:
    st.header("New Scan")
    pages: list[dict] = st.session_state.setdefault("pages", [])
    ctr = st.session_state.setdefault("uploader_ctr", 0)
    st.markdown("### 📷 Upload handwritten question paper pages")
    imgs = st.file_uploader("Drop images here (JPG, PNG, WEBP, TIFF). Several pages allowed.",
                            type=["jpg", "jpeg", "png", "webp", "tif", "tiff"], accept_multiple_files=True,
                            key=f"img_up_{ctr}")
    with st.expander("Or upload a DOCX / TXT question file"):
        docs = st.file_uploader("DOCX or TXT", type=["docx", "txt"], accept_multiple_files=True, key=f"doc_up_{ctr}")
    new = list(imgs or []) + list(docs or [])
    if new:
        prog = st.progress(0.0, text="Reading uploads")
        for i, f in enumerate(new, 1):
            err = backend.validate_upload(f.name, f.size)
            if err:
                st.error(err)
            else:
                pages.append({"name": f.name, "data": f.getvalue()})
            prog.progress(i / len(new), text=f"Read {f.name}")
        st.session_state["uploader_ctr"] = ctr + 1
        st.rerun()

    if pages:
        st.markdown("#### Pages (in order)")
        for i, p in enumerate(pages):
            c0, c1, c2, c3, c4 = st.columns([1.4, 5, 1, 1, 1])
            if Path(p["name"]).suffix.lower() in backend.IMAGE_EXT:
                c0.image(p["data"], width=90)
            else:
                c0.write("📄")
            c1.write(f"**{i + 1}.** {p['name']}")
            if c2.button("↑", key=f"up{i}") and i > 0:
                pages[i - 1], pages[i] = pages[i], pages[i - 1]
                st.rerun()
            if c3.button("↓", key=f"dn{i}") and i < len(pages) - 1:
                pages[i + 1], pages[i] = pages[i], pages[i + 1]
                st.rerun()
            if c4.button("✕", key=f"rm{i}"):
                pages.pop(i)
                st.rerun()

    subjects = backend.list_subjects()
    labels = {"auto": "Automatic detection"} | {s["id"]: s["name"] for s in subjects}
    c1, c2 = st.columns(2)
    subject = c1.selectbox("Subject", list(labels), format_func=labels.get)
    name = c2.text_input("Project name")
    with st.expander("Paper settings (optional, can be changed later)"):
        a, b = st.columns(2)
        school = a.text_input("School name")
        exam = b.text_input("Exam name")
        cls = a.text_input("Class")
        dur = b.text_input("Duration")
        mx = a.text_input("Maximum marks")
    scan_note = st.text_area("Scan instructions (optional)", placeholder="e.g. Page 2 is rotated; questions are in Hindi.")
    if st.button("🔍 Scan", type="primary", disabled=not pages):
        job = backend.new_job_id()
        recs = backend.save_uploads(job, [(p["name"], p["data"]) for p in pages])
        cfg = {"school_name": school, "exam_name": exam, "class": cls, "duration": dur,
               "maximum_marks": backend._num(mx), "subject": labels[subject] if subject != "auto" else ""}
        set_job(job)
        res = run_with_progress("Starting", backend.start_job, job, recs, subject, cfg, name=name,
                                scan_instructions=scan_note)
        if res:
            st.session_state.pop("pages", None)
            goto("Extracted")


def page_extraction() -> None:
    st.header("Extracted")
    stt = load_status()
    if not stt or not stt["values"]:
        st.info("No job selected.")
        return
    v = stt["values"]
    qr = v.get("quality_report", {})
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Questions", qr.get("num_questions", 0))
    c2.metric("Diagrams", qr.get("num_visuals", 0))
    c3.metric("Need review", qr.get("needs_review_count", 0))
    c4.metric("Avg confidence", f"{qr.get('average_confidence', 0):.0%}")
    for e in qr.get("errors", []) + v.get("errors", [])[-8:]:
        st.error(e)
    for w in qr.get("warnings", []):
        st.warning(w)
    tabs = st.tabs(["Questions", "Diagrams", "JSON"])
    with tabs[0]:
        for q in v.get("extracted_questions", []):
            tag = confidence_badge(q["confidence"], q["needs_review"])
            with st.expander(f"{tag}  Q{q.get('original_number') or '?'} (page {q['source_page']})  {q['text'][:70]}"):
                st.text(q["text"])
                for o in q["options"]:
                    st.text(o)
                if q["needs_review"]:
                    st.warning(q.get("uncertainty_notes") or "Needs review")
                for s in q["sub_questions"]:
                    st.text(f"{s.get('original_number') or ''} {s['text']}")
    with tabs[1]:
        for va in v.get("visual_assets", []):
            c1, c2 = st.columns([1, 2])
            if Path(va["source_crop"]).exists():
                c1.image(va["source_crop"])
            c2.write(f"**{va['visual_id']}** · {va['type']} · page {va['source_page']}")
            c2.caption(va["description"])
            c2.write(f"Linked to: {[q['original_number'] for q in v.get('extracted_questions', []) if va['visual_id'] in q['visual_references']]} ({va['link_method']})")
    with tabs[2]:
        hist = v.get("extraction_history", [])
        if hist:
            p = Path(hist[-1]["json"])
            if p.exists():
                st.json(json.loads(p.read_text(encoding="utf-8")), expanded=False)
    if stt["status"] == "awaiting_approval" and st.button("Continue to arrangement ➜", type="primary"):
        goto("Arrange")


def working_copy(v: dict) -> tuple[list[dict], dict]:
    key = f"wc_{current_job()}_{v.get('arrangement_version', 0)}_{v.get('extraction_version', 1)}"
    if st.session_state.get("wc_key") != key:
        edits = v.get("human_edits") or {}
        st.session_state["wc_key"] = key
        st.session_state["wq"] = deepcopy(edits.get("questions") or v.get("extracted_questions", []))
        st.session_state["wv"] = deepcopy(edits.get("visuals") or {})
    return st.session_state["wq"], st.session_state["wv"]


def question_editor(wq: list[dict], text_mode: bool) -> None:
    for i, q in enumerate(wq):
        qid = q["question_id"]
        head = f"{confidence_badge(q.get('confidence', 0), q.get('needs_review', False))}  {i + 1}. {q['text'][:60]}"
        with st.expander(head):
            if q.get("needs_review"):
                st.warning(q.get("uncertainty_notes") or "Needs review")
            if text_mode:
                q["text"] = st.text_area("Text", q["text"], key=f"t_{qid}", height=120)
                opts = st.text_area("Options (one per line)", "\n".join(q["options"]), key=f"o_{qid}")
                q["options"] = [o for o in opts.split("\n") if o.strip()]
                for s in q["sub_questions"]:
                    s["text"] = st.text_area(f"Sub-question {s.get('original_number') or ''}", s["text"], key=f"s_{s['question_id']}")
                q["needs_review"] = st.checkbox("Still needs review", q.get("needs_review", False), key=f"nr_{qid}")
            else:
                a, b, c = st.columns(3)
                mk = a.text_input("Marks", paper.fmt_marks(q.get("marks")), key=f"m_{qid}")
                q["marks"] = backend._num(mk)
                types = paper.SECTION_ORDER
                cur = paper.classify_question(q)
                q["question_type"] = b.selectbox("Type", types, index=types.index(cur), key=f"ty_{qid}")
            c1, c2, c3, c4 = st.columns([1, 1, 2, 1])
            if c1.button("↑ Up", key=f"u_{qid}") and i > 0:
                wq[i - 1], wq[i] = wq[i], wq[i - 1]
                st.rerun()
            if c2.button("↓ Down", key=f"d_{qid}") and i < len(wq) - 1:
                wq[i + 1], wq[i] = wq[i], wq[i + 1]
                st.rerun()
            ok = c3.checkbox("Confirm delete", key=f"cd_{qid}")
            if c4.button("Delete", key=f"del_{qid}", disabled=not ok):
                wq.pop(i)
                st.rerun()


def submit_edit(job: str, edits: dict, then: str | None = None) -> None:
    res = run_with_progress("Rebuilding arrangement", backend.resume_job, job, "edit", edits)
    if res:
        if then:
            goto(then)  # move on to the next stage
        st.success("Saved. Arrangement rebuilt from your edits (no re-scan).")
        st.rerun()


def page_arrangement() -> None:
    st.header("Arrange")
    stt = load_status()
    if not need_review_state(stt):
        return
    v = stt["values"]
    if no_paper(v):
        return
    cfg = v["arranged_paper"]["config"]
    wq, wv = working_copy(v)
    with st.expander("Paper settings", expanded=True):
        a, b = st.columns(2)
        c = {"school_name": a.text_input("School", cfg.get("school_name", "")),
             "exam_name": b.text_input("Exam", cfg.get("exam_name", "")),
             "class": a.text_input("Class", cfg.get("class", "")),
             "subject": b.text_input("Subject", cfg.get("subject", "")),
             "duration": a.text_input("Duration", cfg.get("duration", "")),
             "maximum_marks": backend._num(b.text_input("Maximum marks", paper.fmt_marks(cfg.get("maximum_marks")))),
             "question_order": a.selectbox("Question order", ["by_type", "original"],
                                           index=["by_type", "original"].index(cfg.get("question_order", "by_type")),
                                           format_func={"by_type": "Group into sections by type", "original": "Keep original order"}.get),
             "general_instructions": st.text_area("General instructions", cfg.get("general_instructions", ""))}
        titles = {}
        for t in paper.SECTION_ORDER[:-1]:
            titles[t] = st.text_input(f"Section title: {t}", cfg.get("section_titles", {}).get(t, ""), key=f"st_{t}")
        c["section_titles"] = {k: x for k, x in titles.items() if x}
        st.markdown("**School design details**")
        d1, d2 = st.columns(2)
        c["section"] = d1.text_input("Section (A / B / C)", cfg.get("section", ""))
        c["teacher"] = d2.text_input("Teacher", cfg.get("teacher", ""))
        c["contact"] = d1.text_input("Contact email", cfg.get("contact", ""))
        c["layout"] = d2.selectbox("PDF design", ["school", "flat"], index=["school", "flat"].index(cfg.get("layout", "school")),
                                   format_func={"school": "School design", "flat": "Plain"}.get)
        c["address_lines"] = st.text_area("Address lines under school name", cfg.get("address_lines", ""))
        c["footer_quote"] = d1.text_input("Footer quote", cfg.get("footer_quote", ""))
        c["footer_author"] = d2.text_input("Footer signature", cfg.get("footer_author", ""))
        st.markdown("**Sections: internal choice and instruction**")
        attempt, instr = {}, {}
        for sec in v["arranged_paper"]["sections"]:
            t = sec["type"]
            e1, e2 = st.columns([1, 2])
            n = e1.number_input(f"{sec['letter']}: attempt any", 0, 30, int(sec.get("attempt") or 0), key=f"at_{t}",
                                help="0 = answer all. Marks become N × marks each.")
            if n:
                attempt[t] = int(n)
            ins = e2.text_input(f"{sec['letter']}: instruction (empty = automatic)",
                                (cfg.get("section_instructions") or {}).get(t, ""), key=f"in_{t}",
                                placeholder=sec.get("instruction", ""))
            if ins.strip():
                instr[t] = ins.strip()
        c["section_attempt"], c["section_instructions"] = attempt, instr
    for w in v["arranged_paper"].get("warnings", []):
        st.warning(w)
    st.subheader("Questions: order, marks, type")
    question_editor(wq, text_mode=False)
    b1, b2 = st.columns(2)
    if b1.button("Save and continue to approval ➜", type="primary"):
        submit_edit(current_job(), {"questions": wq, "visuals": wv, "paper_config": c}, then="Approve")
    if b2.button("💾 Save only"):
        submit_edit(current_job(), {"questions": wq, "visuals": wv, "paper_config": c})


def diagram_editor(v: dict, wv: dict) -> None:
    job = current_job()
    for va in v.get("visual_assets", []):
        vid = va["visual_id"]
        e = wv.setdefault(vid, {"crop": [0, 0, 0, 0], "width_pct": va.get("width_pct", 60)})
        with st.expander(f"Diagram {vid} · {va['type']}"):
            shown = va.get("edited_crop") or va["source_crop"]
            if Path(shown).exists():
                st.image(shown, width=300)
            up = st.file_uploader("Replace diagram", type=["png", "jpg", "jpeg"], key=f"rep_{vid}")
            if up:
                d = backend.ASSETS_DIR / job / "replacements"
                d.mkdir(parents=True, exist_ok=True)
                p = d / f"{vid}{Path(up.name).suffix.lower()}"
                p.write_bytes(up.getvalue())
                e["replacement"] = str(p)
            a, b = st.columns(2)
            e["crop"] = [a.slider("Trim left %", 0, 40, int(e["crop"][0]), key=f"cl_{vid}"),
                         b.slider("Trim top %", 0, 40, int(e["crop"][1]), key=f"ct_{vid}"),
                         a.slider("Trim right %", 0, 40, int(e["crop"][2]), key=f"cr_{vid}"),
                         b.slider("Trim bottom %", 0, 40, int(e["crop"][3]), key=f"cb_{vid}")]
            e["width_pct"] = st.slider("Width on paper %", 20, 100, int(e["width_pct"]), key=f"w_{vid}")


def page_approval() -> None:
    st.header("Approve")
    stt = load_status()
    if not need_review_state(stt):
        return
    v = stt["values"]
    if no_paper(v):
        return
    job = current_job()
    wq, wv = working_copy(v)
    left, right = st.columns([1.1, 1])
    with left:
        st.subheader("PDF preview")
        show_pdf(v.get("preview_pdf_path"), "prev")
        for w in v["arranged_paper"].get("warnings", []):
            st.warning(w)
    with right:
        t1, t2 = st.tabs(["Text editor", "Diagram editor"])
        with t1:
            question_editor(wq, text_mode=True)
        with t2:
            diagram_editor(v, wv)
    st.divider()
    pending = sum(1 for q in wq if q.get("needs_review"))
    ack = True
    if pending:
        ack = st.checkbox(f"I reviewed the {pending} uncertain question(s) and accept the paper as it is.")
    c1, c2, c3 = st.columns(3)
    if c1.button("💾 Save edits and rebuild preview"):
        submit_edit(job, {"questions": wq, "visuals": wv})
    if c2.button("✅ Approve and generate PDF", type="primary", disabled=not ack):
        res = run_with_progress("Generating", backend.resume_job, job, "approve", {"questions": wq, "visuals": wv})
        if res:
            goto("PDF")
    with c3:
        note = st.text_input("Rescan instructions", key="rescan_note")
        if st.button("↩ Reject and rescan"):
            res = run_with_progress("Rescanning", backend.resume_job, job, "reject", None, scan_instructions=note)
            if res:
                st.session_state.pop("wc_key", None)
                goto("Extracted")


def page_output() -> None:
    st.header("PDF")
    stt = load_status()
    if not stt or stt["status"] != "completed":
        st.info("The final PDF appears here after approval.")
        return
    v = stt["values"]
    path = v["final_pdf_path"]
    show_pdf(path, "final")
    st.download_button("⬇ Download PDF", Path(path).read_bytes(), file_name=Path(path).name,
                       mime="application/pdf", type="primary")
    rep = v.get("pdf_report", {})
    for i in rep.get("issues", []):
        st.warning(i)
    for n in rep.get("notes", []):
        st.info(n)
    st.subheader("Document metadata")
    ap = v["arranged_paper"]
    st.json({"job_id": v["job_id"], "subject": v["subject"], "questions": ap["question_count"],
             "total_marks": ap["total_marks"], "pages": rep.get("pages"), "config": ap["config"],
             "extraction_version": v.get("extraction_version")}, expanded=False)


# ----------------------------------------------------------------------------- router
STT = load_status()
if "goto" in st.session_state:
    st.session_state["nav"] = st.session_state.pop("goto")
elif "nav" not in st.session_state:
    st.session_state["nav"] = ("PDF" if STT and STT["status"] == "completed" else
                               "Approve" if STT and STT["status"] == "awaiting_approval" else "Home")

st.markdown(header_html(), unsafe_allow_html=True)
SLOT = st.empty()  # live progress line (updated while a job runs)
SLOT.markdown(stepper_html(*stage_of(STT)), unsafe_allow_html=True)
_sel = st.segmented_control("Menu", PAGES, key="nav", label_visibility="collapsed")
page = _sel or st.session_state.get("last_page", "Home")
st.session_state["last_page"] = page

{"Home": page_dashboard, "New Scan": page_upload, "Extracted": page_extraction,
 "Arrange": page_arrangement, "Approve": page_approval, "PDF": page_output}[page]()

st.divider()
st.markdown(dev_card_html(small=True), unsafe_allow_html=True)
with st.expander("⚙️ Settings and diagnostics"):
    if current_job():
        st.caption(f"Job `{current_job()}`")
    st.caption(f"Model: `{backend.default_model()}`")
    st.caption("Gemini key: " + ("set" if os.getenv("GOOGLE_API_KEY") else "MISSING")
               + " · Groq (Qwen) key: " + ("set" if os.getenv("GROQ_API_KEY") else "not set")
               + " · OpenRouter key: " + ("set" if os.getenv("OPENROUTER_API_KEY") else "not set"))
    if st.button("List Gemini models"):
        try:
            from google import genai
            _c = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
            st.session_state["model_list"] = sorted(
                m.name.replace("models/", "") for m in _c.models.list()
                if "generateContent" in (m.supported_actions or []))
        except Exception as e:
            st.error(f"{type(e).__name__}: {str(e)[:300]}")
    if st.session_state.get("model_list"):
        _pick = st.selectbox("Use model (this session)", st.session_state["model_list"])
        if st.button("Use and test this model"):
            os.environ["DEFAULT_VISION_MODEL"] = _pick
            try:
                st.success("OK: " + backend._call_gemini('Reply with {"ok": true}', [])[:80])
            except Exception as e:
                st.error(f"{type(e).__name__}: {str(e)[:300]}")
        st.caption("To keep it, set DEFAULT_VISION_MODEL in Streamlit Secrets.")
 
