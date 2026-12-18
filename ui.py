"""ANIK-TRON Streamlit interface (WhatsApp-inspired, modern). Run with:  streamlit run ui.py

Images (either next to this file or in an assets/ folder):  school_logo.png  and  developer.png
"""
from __future__ import annotations

import base64
import html
import json
import os
from copy import deepcopy
from pathlib import Path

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

HERE = Path(__file__).parent
SCHOOL_NAME = "SN CBSE BIRPUR, SUPAUL"
APP_NAME = "ANIK-TRON"
APP_TAGLINE = "a Question Scanner to PDF"
DEV_NAME = "ANIKET SHARMA"
GITHUB_URL = "https://github.com/aniket-andyy"
LINKEDIN_URL = ("https://www.linkedin.com/in/aniket-sharma-42a700418"
                "?utm_source=share_via&utm_content=profile&utm_medium=member_android")

st.set_page_config(page_title="ANIK-TRON", page_icon="🟩", layout="wide", initial_sidebar_state="collapsed")

# ----------------------------------------------------------------------------- styling (WhatsApp design language)
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
:root{--wa-bg:#0b141a;--wa-panel:#111b21;--wa-bar:#202c33;--wa-line:#2a3942;--wa-green:#00a884;--wa-green2:#25d366;
--wa-out:#005c4b;--wa-text:#e9edef;--wa-mute:#8696a0;--wa-blue:#53bdeb}
html,body,[class*="css"],.stApp{font-family:'Plus Jakarta Sans','Segoe UI',Helvetica,Arial,sans-serif}
.stApp{background:var(--wa-bg);
background-image:radial-gradient(circle at 20% 10%,rgba(0,168,132,.07),transparent 40%),
radial-gradient(circle at 85% 90%,rgba(83,189,235,.05),transparent 40%);color:var(--wa-text)}
header[data-testid="stHeader"],#MainMenu,footer{visibility:hidden;height:0}
.block-container{padding-top:0!important;padding-bottom:3rem;max-width:1100px}
h1,h2,h3,h4{letter-spacing:-.01em;color:var(--wa-text)}
p,label,span,li{color:inherit}
[data-testid="stSidebar"]{background:var(--wa-panel);border-right:1px solid var(--wa-line)}

/* top app bar */
.wa-top{display:flex;align-items:center;gap:16px;background:var(--wa-bar);margin:0 -4rem 0;padding:14px 4rem;
border-bottom:1px solid var(--wa-line);position:relative}
.wa-top:after{content:"";position:absolute;left:0;right:0;bottom:-1px;height:3px;background:linear-gradient(90deg,var(--wa-green),var(--wa-green2),var(--wa-blue))}
.wa-logo{width:68px;height:68px;border-radius:50%;object-fit:cover;border:2px solid var(--wa-green);background:#f3f6a8;flex:none}
.wa-school{font-size:clamp(1.25rem,3.4vw,2.2rem);font-weight:800;letter-spacing:.01em;line-height:1.1;color:#fff}
.wa-school small{display:block;font-size:.78rem;font-weight:500;color:var(--wa-mute);letter-spacing:.08em;margin-top:4px;text-transform:uppercase}
@media(max-width:900px){.wa-top{margin:0 -1rem;padding:12px 1rem}}

/* hero */
.hero{display:grid;grid-template-columns:1.25fr 1fr;gap:18px;margin:20px 0 8px}
@media(max-width:760px){.hero{grid-template-columns:1fr}}
.brand-card,.dev-card{border:1px solid var(--wa-line);border-radius:20px;padding:22px 24px;position:relative;overflow:hidden}
.brand-card{background:linear-gradient(135deg,#0f2a26 0%,#111b21 60%)}
.brand-card:before{content:"";position:absolute;width:240px;height:240px;right:-70px;top:-90px;border-radius:50%;
background:radial-gradient(circle,rgba(37,211,102,.28),transparent 70%)}
.brand{font-size:clamp(2.2rem,6vw,3.6rem);font-weight:800;letter-spacing:.04em;line-height:1;
background:linear-gradient(90deg,#25d366,#00a884 45%,#53bdeb);-webkit-background-clip:text;background-clip:text;color:transparent}
.tag{display:inline-block;margin-top:14px;padding:6px 14px;border-radius:999px;background:rgba(0,168,132,.15);
border:1px solid rgba(0,168,132,.45);color:#7fe9c9;font-weight:600;font-size:.9rem}
.sub{margin-top:12px;color:var(--wa-mute);font-size:.92rem}
.dev-card{background:linear-gradient(160deg,#1a2830,#111b21);display:flex;gap:16px;align-items:center}
.dev-ring{padding:3px;border-radius:50%;background:conic-gradient(#25d366,#53bdeb,#ff9f43,#25d366);flex:none}
.dev-img{width:92px;height:92px;border-radius:50%;object-fit:cover;display:block;border:3px solid var(--wa-panel)}
.dev-lab{font-size:.7rem;letter-spacing:.2em;color:var(--wa-green2);font-weight:700;text-transform:uppercase}
.dev-name{font-size:clamp(1.3rem,3.4vw,1.9rem);font-weight:800;line-height:1.1;color:#fff;margin:4px 0 10px}
.links{display:flex;gap:8px;flex-wrap:wrap}
.pill{display:inline-flex;align-items:center;gap:7px;padding:6px 13px;border-radius:999px;background:var(--wa-bar);
border:1px solid var(--wa-line);color:var(--wa-text)!important;text-decoration:none!important;font-size:.82rem;font-weight:600;transition:.15s}
.pill:hover{border-color:var(--wa-green);background:#16352f;transform:translateY(-1px)}
.pill svg{width:15px;height:15px;fill:currentColor}

/* pipeline progress line */
.pipe{background:var(--wa-panel);border:1px solid var(--wa-line);border-radius:20px;padding:20px 22px 14px;margin:12px 0 16px}
.pipe-track{position:relative;height:8px;margin:14px 38px 74px;border-radius:99px;background:var(--wa-line)}
.pipe-fill{position:absolute;left:0;top:0;bottom:0;border-radius:99px;background:linear-gradient(90deg,#00a884,#25d366);
transition:width .5s ease;box-shadow:0 0 12px rgba(37,211,102,.55)}
.pdot{position:absolute;top:50%;transform:translate(-50%,-50%);width:30px;height:30px;border-radius:50%;
background:var(--wa-bar);border:2px solid var(--wa-line);display:flex;align-items:center;justify-content:center;
font-size:.78rem;font-weight:700;color:var(--wa-mute)}
.pdot.done{background:var(--wa-green);border-color:var(--wa-green);color:#06231c}
.pdot.active{background:#0b141a;border-color:var(--wa-green2);color:var(--wa-green2);animation:pulse 1.6s infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(37,211,102,.55)}100%{box-shadow:0 0 0 14px rgba(37,211,102,0)}}
.plab{position:absolute;top:26px;transform:translateX(-50%);width:92px;text-align:center;font-size:.74rem;font-weight:600;
color:var(--wa-mute);line-height:1.15}
.plab.on{color:#fff}
.pnote{text-align:center;color:var(--wa-mute);font-size:.82rem;margin-top:0;padding:10px 0 6px;border-top:1px solid var(--wa-line)}
.pnote b{color:var(--wa-blue)}

/* chat bubbles */
.bub{max-width:640px;padding:10px 14px 8px;border-radius:12px;margin:8px 0;font-size:.95rem;line-height:1.45;position:relative}
.bub.in{background:var(--wa-bar);border-top-left-radius:2px}
.bub.out{background:var(--wa-out);border-top-right-radius:2px;margin-left:auto}
.bub .t{display:block;text-align:right;font-size:.68rem;color:var(--wa-mute);margin-top:3px}
.bub .t .tick{color:var(--wa-blue)}

/* chat list rows */
.wa-row{display:flex;align-items:center;gap:14px;padding:10px 4px;border-bottom:1px solid var(--wa-line)}
.wa-av{width:48px;height:48px;border-radius:50%;background:linear-gradient(135deg,#00a884,#128c7e);display:flex;
align-items:center;justify-content:center;font-weight:800;color:#fff;font-size:1.15rem;flex:none}
.wa-meta{flex:1;min-width:0}
.wa-name{font-weight:700;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wa-sub{font-size:.8rem;color:var(--wa-mute);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wa-st{text-align:right;font-size:.78rem;color:var(--wa-mute);flex:none}
.stat{background:var(--wa-panel);border:1px solid var(--wa-line);border-radius:16px;padding:14px 16px}
.stat .n{font-size:1.9rem;font-weight:800;color:var(--wa-green2);line-height:1}
.stat .l{font-size:.78rem;color:var(--wa-mute);margin-top:4px}

/* streamlit widgets */
.stButton>button,.stDownloadButton>button{border-radius:999px;border:1px solid var(--wa-line);background:var(--wa-bar);
color:var(--wa-text);font-weight:600;padding:.45rem 1.1rem;transition:.15s}
.stButton>button:hover,.stDownloadButton>button:hover{border-color:var(--wa-green);color:#fff}
.stButton>button[kind="primary"],.stDownloadButton>button[kind="primary"]{background:var(--wa-green);border:0;color:#04201a;font-weight:700}
.stButton>button[kind="primary"]:hover{background:var(--wa-green2);color:#04201a}
.stTextInput input,.stTextArea textarea,.stNumberInput input,div[data-baseweb="select"]>div{background:var(--wa-bar)!important;
color:var(--wa-text)!important;border:1px solid var(--wa-line)!important;border-radius:12px!important}
[data-testid="stExpander"]{background:var(--wa-panel);border:1px solid var(--wa-line);border-radius:14px}
[data-testid="stMetric"]{background:var(--wa-panel);border:1px solid var(--wa-line);border-radius:16px;padding:12px 16px}
[data-testid="stMetricValue"]{color:var(--wa-green2)}
[data-testid="stFileUploaderDropzone"]{border:2px dashed var(--wa-green);border-radius:18px;padding:2.2rem 1rem;background:var(--wa-panel)}
.stTabs [data-baseweb="tab-list"]{gap:6px;border-bottom:1px solid var(--wa-line)}
.stTabs [aria-selected="true"]{color:var(--wa-green2)!important}
.stTabs [data-baseweb="tab-highlight"]{background:var(--wa-green2)}
.stProgress>div>div>div>div{background:linear-gradient(90deg,#00a884,#25d366)}
[data-testid="stAlert"]{border-radius:14px}

/* top navigation pills (radio) */
div[role="radiogroup"]{gap:6px;flex-wrap:wrap}
div[role="radiogroup"] label{background:var(--wa-bar);border:1px solid var(--wa-line);border-radius:999px;padding:5px 15px;cursor:pointer}
div[role="radiogroup"] label>div:first-child{display:none}
div[role="radiogroup"] label:has(input:checked){background:var(--wa-green);border-color:var(--wa-green)}
div[role="radiogroup"] label:has(input:checked) p{color:#04201a!important;font-weight:700}
div[role="radiogroup"] label p{font-size:.85rem;font-weight:600}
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

# pipeline stages shown in the middle progress line
STAGES = ["Upload", "Extraction", "Arrangement", "Human Approval", "Output"]
NODE_STAGE = {"upload_node": 0,
              "preprocessing_node": 1, "extraction_node": 1, "visual_extraction_node": 1,
              "merge_extraction_node": 1, "validation_node": 1, "extraction_retry_node": 1,
              "arrangement_node": 2, "preview_node": 2,
              "human_review_node": 3, "pdf_generator_node": 4}
PAGE_STAGE = {"Upload Workspace": 0, "Extraction Workspace": 1, "Arrangement Workspace": 2,
              "Human Approval Workspace": 3, "Output Workspace": 4}
PAGE_LABEL = {"Dashboard": "Chats", "Upload Workspace": "Upload", "Extraction Workspace": "Extraction",
              "Arrangement Workspace": "Arrangement", "Human Approval Workspace": "Human Approval",
              "Output Workspace": "Output"}

_STATUS: dict = {}  # per-run cache of job status


# ----------------------------------------------------------------------------- ui building blocks
ICON_GH = ('<svg viewBox="0 0 24 24"><path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.58.1.79-.25.79-.56v-2c-3.2.7'
           '-3.87-1.37-3.87-1.37-.52-1.33-1.28-1.69-1.28-1.69-1.05-.72.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.77 2.7 1.26 '
           '3.36.96.1-.75.4-1.26.73-1.55-2.55-.29-5.24-1.28-5.24-5.68 0-1.25.45-2.28 1.19-3.08-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 '
           '3.17 1.18a11 11 0 0 1 5.77 0c2.2-1.49 3.17-1.18 3.17-1.18.63 1.59.23 2.76.11 3.05.74.8 1.18 1.83 1.18 3.08 0 4.41-2.69 '
           '5.38-5.25 5.67.41.36.78 1.06.78 2.14v3.17c0 .31.21.67.8.56A11.5 11.5 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z"/></svg>')
ICON_LI = ('<svg viewBox="0 0 24 24"><path d="M20.45 20.45h-3.56v-5.57c0-1.33-.03-3.04-1.85-3.04-1.86 0-2.14 1.45-2.14 2.95v5.66H9.35V9'
           'h3.41v1.56h.05c.48-.9 1.64-1.85 3.37-1.85 3.6 0 4.27 2.37 4.27 5.46v6.28ZM5.34 7.43a2.06 2.06 0 1 1 0-4.12 2.06 2.06 0 0 1 '
           '0 4.12ZM7.12 20.45H3.56V9h3.56v11.45ZM22.22 0H1.77C.79 0 0 .77 0 1.73v20.54C0 23.23.79 24 1.77 24h20.45c.98 0 1.78-.77 '
           '1.78-1.73V1.73C24 .77 23.2 0 22.22 0Z"/></svg>')


def find_asset(stem: str) -> Path:
    """Locate school_logo / developer image: next to ui.py, in assets/, or in the working folder (png/jpg/jpeg/webp)."""
    for folder in (HERE, HERE / "assets", Path.cwd(), Path.cwd() / "assets"):
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            p = folder / f"{stem}{ext}"
            if p.exists():
                return p
    return HERE / f"{stem}.png"


def _b64(path: Path) -> str:
    try:
        mime = {".png": "image/png", ".webp": "image/webp"}.get(path.suffix.lower(), "image/jpeg")
        return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()
    except Exception:
        return ""


def render_header() -> None:
    logo = _b64(find_asset("school_logo"))
    dev = _b64(find_asset("developer"))
    top = (f'<div class="wa-top"><img class="wa-logo" src="{logo}" alt="logo">'
           f'<div class="wa-school">{html.escape(SCHOOL_NAME)}<small>Question Paper Studio</small></div></div>')
    hero = (f'<div class="hero"><div class="brand-card"><div class="brand">{html.escape(APP_NAME)}</div>'
            f'<span class="tag">{html.escape(APP_TAGLINE)}</span>'
            f'<div class="sub">Snap handwritten pages. Review like a chat. Get a clean, print-ready PDF.</div></div>'
            f'<div class="dev-card"><div class="dev-ring"><img class="dev-img" src="{dev}" alt="developer"></div>'
            f'<div><div class="dev-lab">Developer</div><div class="dev-name">{html.escape(DEV_NAME)}</div>'
            f'<div class="links"><a class="pill" href="{html.escape(GITHUB_URL)}" target="_blank">{ICON_GH}GitHub</a>'
            f'<a class="pill" href="{html.escape(LINKEDIN_URL)}" target="_blank">{ICON_LI}LinkedIn</a></div></div></div></div>')
    st.markdown(top + hero, unsafe_allow_html=True)


def pipeline_html(active: int, frac: float = 0.0, all_done: bool = False, note: str = "") -> str:
    n = len(STAGES)
    if all_done:
        pct = 100.0
    elif active < 0:
        pct = 0.0
    else:
        pct = max(0.0, min(100.0, (active + max(0.0, min(frac, 1.0))) / (n - 1) * 100))
    dots = []
    for i, label in enumerate(STAGES):
        left = i / (n - 1) * 100
        if all_done or (active >= 0 and i < active):
            cls, inner = "done", "✓"
        elif i == active:
            cls, inner = "active", str(i + 1)
        else:
            cls, inner = "", str(i + 1)
        on = " on" if (all_done or (active >= 0 and i <= active)) else ""
        dots.append(f'<div class="pdot {cls}" style="left:{left:.2f}%">{inner}</div>'
                    f'<div class="plab{on}" style="left:{left:.2f}%">{html.escape(label)}</div>')
    if not note:
        note = ("<b>✓✓</b> All steps complete" if all_done else
                f"Now: <b>{STAGES[active]}</b>" if active >= 0 else "Pick a chat or start a new paper")
    return (f'<div class="pipe"><div class="pipe-track"><div class="pipe-fill" style="width:{pct:.1f}%"></div>'
            f'{"".join(dots)}</div><div class="pnote">{note}</div></div>')


def bubble(text: str, out: bool = False, tick: bool = False) -> None:
    t = '<span class="t">now' + (' <span class="tick">✓✓</span>' if tick else "") + "</span>"
    st.markdown(f'<div class="bub {"out" if out else "in"}">{text}{t}</div>', unsafe_allow_html=True)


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
        stage = NODE_STAGE.get(node)
        if stage is not None and "PIPE" in globals():
            group = [k for k, s in NODE_STAGE.items() if s == stage]
            frac = (group.index(node) + 1) / len(group)
            PIPE.markdown(pipeline_html(stage, frac * 0.9, note=f"<b>{html.escape(STEP_LABELS.get(node, node))}…</b>"),
                          unsafe_allow_html=True)
    try:
        res = fn(*args, on_step=on_step, **kw)
        bar.progress(1.0, text="Done")
        return res
    except Exception as e:
        bar.empty()
        st.error(f"Processing failed: {type(e).__name__}: {str(e)[:300]}")
        return None
    finally:
        _STATUS.clear()


def load_status() -> dict | None:
    j = current_job()
    if not j:
        return None
    if j in _STATUS:
        return _STATUS[j]
    try:
        _STATUS[j] = backend.job_status(j)
        return _STATUS[j]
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
        bubble("Nothing to review yet. Upload and scan a paper first 📷")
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
    bubble("Hi! 👋 Send me photos of a handwritten question paper and I'll turn them into a clean PDF.")
    jobs = backend.list_jobs()
    stats = [("Papers", len(jobs)),
             ("Awaiting review", sum(j.get("status") == "awaiting_approval" for j in jobs)),
             ("Completed", sum(j.get("status") == "completed" for j in jobs))]
    for col, (label, n) in zip(st.columns(3), stats):
        col.markdown(f'<div class="stat"><div class="n">{n}</div><div class="l">{label}</div></div>',
                     unsafe_allow_html=True)
    st.write("")
    if st.button("➕ New question paper", type="primary"):
        st.query_params.clear()
        st.session_state.pop("pages", None)
        goto("Upload Workspace")
    st.markdown("#### Chats")
    if not jobs:
        bubble("No papers yet. Tap <b>New question paper</b> to start.")
    status_txt = {"awaiting_approval": "🟠 Awaiting review", "completed": '<span style="color:#53bdeb">✓✓ Completed</span>',
                  "running": "🔵 Running", "error": "🔴 Error"}
    for j in jobs[:15]:
        name = str(j.get("name") or j["job_id"])
        a, b = st.columns([8, 1.3])
        a.markdown(
            f'<div class="wa-row"><div class="wa-av">{html.escape(name[:1].upper())}</div>'
            f'<div class="wa-meta"><div class="wa-name">{html.escape(name)}</div>'
            f'<div class="wa-sub">{html.escape(str(j.get("subject", "")))} · {html.escape(j["job_id"])}'
            f'{" · " + html.escape(str(j["error"])[:80]) if j.get("error") else ""}</div></div>'
            f'<div class="wa-st">{html.escape(j["created"][:16].replace("T", " "))}<br>'
            f'{status_txt.get(j.get("status"), html.escape(str(j.get("status", ""))))}</div></div>',
            unsafe_allow_html=True)
        if b.button("Open", key=f"open_{j['job_id']}"):
            set_job(j["job_id"])
            goto("Output Workspace" if j.get("status") == "completed" else "Human Approval Workspace")


def page_upload() -> None:
    pages: list[dict] = st.session_state.setdefault("pages", [])
    ctr = st.session_state.setdefault("uploader_ctr", 0)
    bubble("📷 Upload the handwritten question paper pages (JPG, PNG, WEBP, TIFF). Several pages allowed.")
    imgs = st.file_uploader("Drop images here", type=["jpg", "jpeg", "png", "webp", "tif", "tiff"],
                            accept_multiple_files=True, key=f"img_up_{ctr}", label_visibility="collapsed")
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
        school = a.text_input("School name", value=SCHOOL_NAME)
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
    stt = load_status()
    if not stt or not stt["values"]:
        bubble("No job selected. Open a chat from the Dashboard.")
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
    stt = load_status()
    if not stt or stt["status"] != "completed":
        bubble("The final PDF appears here after approval.")
        return
    v = stt["values"]
    path = v["final_pdf_path"]
    bubble("Your question paper is ready 🎉", tick=True)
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


# ----------------------------------------------------------------------------- layout + router
if "goto" in st.session_state:
    st.session_state["nav"] = st.session_state.pop("goto")
elif "nav" not in st.session_state:
    s = load_status()
    st.session_state["nav"] = ("Output Workspace" if s and s["status"] == "completed" else
                               "Human Approval Workspace" if s and s["status"] == "awaiting_approval" else "Dashboard")

render_header()
PIPE = st.empty()  # the live processing line (middle of the screen)
page = st.radio("Stage", PAGES, key="nav", horizontal=True, label_visibility="collapsed",
                format_func=PAGE_LABEL.get)

# work out where the paper is in the pipeline
if page == "Dashboard":
    PIPE.markdown(pipeline_html(-1), unsafe_allow_html=True)
else:
    _s = load_status() if current_job() else None
    _done = bool(_s and _s["status"] == "completed")
    PIPE.markdown(pipeline_html(PAGE_STAGE[page], 0.0, all_done=_done and page == "Output Workspace"),
                  unsafe_allow_html=True)

with st.sidebar:
    st.markdown("**ANIK-TRON**")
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
 
