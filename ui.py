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

st.set_page_config(page_title="ANIKTRON", page_icon="🟧", layout="wide")

st.markdown("""
<style>
.block-container{padding-top:1.5rem;max-width:1200px}
h1,h2,h3{letter-spacing:-.01em}
.ank-brand{font-size:1.6rem;font-weight:800;color:#ff7a1a}
.ank-card{background:#26262b;border:1px solid #34343b;border-radius:12px;padding:1rem 1.2rem}
.stButton>button[kind="primary"]{background:#ff7a1a;border:0;color:#111;font-weight:700}
[data-testid="stFileUploaderDropzone"]{border:2px dashed #ff7a1a;padding:2.5rem 1rem;background:#202024}
</style>""", unsafe_allow_html=True)

PAGES = ["Dashboard", "Upload Workspace", "Extraction Workspace", "Arrangement Workspace",
         "Human Approval Workspace", "Output Workspace"]
STEP_LABELS = {"upload_node": "Validating upload", "preprocessing_node": "Preprocessing images",
               "extraction_node": "Extracting text", "visual_extraction_node": "Extracting diagrams",
               "merge_extraction_node": "Merging", "validation_node": "Validating",
               "extraction_retry_node": "Retrying extraction", "arrangement_node": "Arranging paper",
               "preview_node": "Building preview", "human_review_node": "Waiting for review",
               "pdf_generator_node": "Generating final PDF"}
STEP_ORDER = list(STEP_LABELS)


# ----------------------------------------------------------------------------- helpers
def current_job() -> str | None:
    return st.query_params.get("job")


def goto(page: str) -> None:
    st.session_state["goto"] = page
    st.rerun()


def set_job(job_id: str) -> None:
    st.query_params["job"] = job_id  # survives a browser refresh


def run_with_progress(label: str, fn, *args, **kw):
    bar = st.progress(0.0, text=label)

    def on_step(node: str) -> None:
        i = STEP_ORDER.index(node) + 1 if node in STEP_ORDER else 0
        bar.progress(min(i / len(STEP_ORDER), 1.0), text=STEP_LABELS.get(node, node))
    try:
        res = fn(*args, on_step=on_step, **kw)
        bar.progress(1.0, text="Done")
        return res
    except Exception as e:
        bar.empty()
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
    st.image(pages[p - 1], caption=f"Page {p} of {n}", use_container_width=True)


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
            goto("Extraction Workspace")
    return True


# ----------------------------------------------------------------------------- pages
def page_dashboard() -> None:
    st.markdown('<div class="ank-brand">ANIKTRON</div>', unsafe_allow_html=True)
    st.caption("Handwritten question paper extraction and reconstruction")
    jobs = backend.list_jobs()
    c1, c2, c3 = st.columns(3)
    c1.metric("Papers", len(jobs))
    c2.metric("Awaiting review", sum(j.get("status") == "awaiting_approval" for j in jobs))
    c3.metric("Completed", sum(j.get("status") == "completed" for j in jobs))
    if st.button("➕ New question paper", type="primary"):
        st.query_params.clear()
        st.session_state.pop("pages", None)
        goto("Upload Workspace")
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
            goto("Output Workspace" if j.get("status") == "completed" else "Human Approval Workspace")


def page_upload() -> None:
    st.header("Upload Workspace")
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
            goto("Extraction Workspace")


def page_extraction() -> None:
    st.header("Extraction Workspace")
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
        goto("Arrangement Workspace")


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


def submit_edit(job: str, edits: dict) -> None:
    res = run_with_progress("Rebuilding arrangement", backend.resume_job, job, "edit", edits)
    if res:
        st.success("Saved. Arrangement rebuilt from your edits (no re-scan).")
        st.rerun()


def page_arrangement() -> None:
    st.header("Arrangement Workspace")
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
    for w in v["arranged_paper"].get("warnings", []):
        st.warning(w)
    st.subheader("Questions: order, marks, type")
    question_editor(wq, text_mode=False)
    if st.button("💾 Save and rebuild arrangement", type="primary"):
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
    st.header("Human Approval Workspace")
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
            goto("Output Workspace")
    with c3:
        note = st.text_input("Rescan instructions", key="rescan_note")
        if st.button("↩ Reject and rescan"):
            res = run_with_progress("Rescanning", backend.resume_job, job, "reject", None, scan_instructions=note)
            if res:
                st.session_state.pop("wc_key", None)
                goto("Extraction Workspace")


def page_output() -> None:
    st.header("Output Workspace")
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
if "goto" in st.session_state:
    st.session_state["nav"] = st.session_state.pop("goto")
elif "nav" not in st.session_state:
    s = load_status()
    st.session_state["nav"] = ("Output Workspace" if s and s["status"] == "completed" else
                               "Human Approval Workspace" if s and s["status"] == "awaiting_approval" else "Dashboard")
with st.sidebar:
    st.markdown('<div class="ank-brand">ANIKTRON</div>', unsafe_allow_html=True)
    page = st.radio("Stage", PAGES, key="nav")
    if current_job():
        st.caption(f"Job `{current_job()}`")
    with st.expander("Diagnostics"):
        st.caption(f"Model: `{backend.default_model()}`")
        st.caption("Gemini key: " + ("set" if os.getenv("GOOGLE_API_KEY") else "MISSING")
                   + " · Groq key: " + ("set" if os.getenv("GROQ_API_KEY") else "not set"))
        if st.button("List Gemini models"):
            try:
                from google import genai
                c = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
                st.session_state["model_list"] = sorted(
                    m.name.replace("models/", "") for m in c.models.list()
                    if "generateContent" in (m.supported_actions or []))
            except Exception as e:
                st.error(f"{type(e).__name__}: {str(e)[:300]}")
        if st.session_state.get("model_list"):
            pick = st.selectbox("Use model (this session)", st.session_state["model_list"])
            if st.button("Use and test this model"):
                os.environ["DEFAULT_VISION_MODEL"] = pick
                try:
                    st.success("OK: " + backend._call_gemini('Reply with {"ok": true}', [])[:80])
                except Exception as e:
                    st.error(f"{type(e).__name__}: {str(e)[:300]}")
            st.caption("To keep it, set DEFAULT_VISION_MODEL in Streamlit Secrets.")
{"Dashboard": page_dashboard, "Upload Workspace": page_upload, "Extraction Workspace": page_extraction,
 "Arrangement Workspace": page_arrangement, "Human Approval Workspace": page_approval,
 "Output Workspace": page_output}[page]()
 
