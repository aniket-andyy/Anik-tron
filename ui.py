"""ANIK-TRON Streamlit interface: opening screen, Simple mode, Pro mode.  Run: streamlit run ui.py"""
from __future__ import annotations

import base64
import html as _html
import io
import json
import os
from copy import deepcopy
from pathlib import Path

import streamlit as st

# Make Streamlit secrets visible to the backend (top-level keys; nested sections are flattened too).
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

BRAND_DIR = Path(__file__).resolve().parent / "branding"
esc = _html.escape


def find_brand(*stems: str) -> Path | None:
    for stem in stems:
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            p = BRAND_DIR / (stem + ext)
            if p.exists():
                return p
    if any(s.endswith("logo") for s in stems):  # e.g. "school_logo (1).png"
        for f in sorted(BRAND_DIR.glob("*logo*")):
            if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                return f
    return None


LOGO = find_brand("school_logo", "logo")
DEV_IMG = find_brand("developer", "profile", "aniket")
PROFILE = paper.load_profile()

try:
    from PIL import Image as _PILImage
    _icon = _PILImage.open(LOGO) if LOGO else "🟩"
except Exception:
    _icon = "🟩"
st.set_page_config(page_title="ANIK-TRON · SN CBSE Birpur", page_icon=_icon, layout="centered",
                   initial_sidebar_state="collapsed")

GITHUB_URL = "https://github.com/aniket-andyy"
LINKEDIN_URL = ("https://www.linkedin.com/in/aniket-sharma-42a700418?utm_source=share_via"
                "&utm_content=profile&utm_medium=member_android")
STAGES = ["Upload", "Extraction", "Arrangement", "Approval", "PDF"]
NODE_STAGE = {"upload_node": 1, "preprocessing_node": 1, "extraction_node": 1, "visual_extraction_node": 1,
              "merge_extraction_node": 1, "extraction_retry_node": 1, "validation_node": 2,
              "arrangement_node": 2, "preview_node": 3, "human_review_node": 3, "pdf_generator_node": 5}
STAGE_LABEL = {0: "Getting your files", 1: "Reading your question paper", 2: "Arranging the paper",
               3: "Building the preview", 4: "Making your PDF", 5: "Making your PDF"}
PAGES = ["Home", "New Scan", "Extracted", "Arrange", "Approve", "PDF"]

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Kalam:wght@400;700&display=swap');
:root{--g:#00a884;--gd:#008069;--bg:#efeae2;--card:#ffffff;--ink:#111b21;--mut:#667781;--line:#d1d7db;
  --pill:#d9fdd3;--pill-ink:#075e54;--pill-line:#b7e8b0;--ring:#d9fdd3;--overlay:rgba(239,234,226,.96);
  --red:#d92d46;--red-bg:#fff4f4;--red-line:#f3b6bd;--red-ink:#a3152c;--warn-ink:#9a5b00;
  --ok-bg:#e7f8ee;--ok-line:#b7e8c6;--ok-ink:#0a5a3a;--shadow:rgba(11,20,26,.16)}
.stApp{background:var(--bg)}
.block-container{max-width:720px;padding:3rem .9rem 3rem}
header[data-testid="stHeader"]{background:transparent}
html,body,[class*="css"]{font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
h1,h2,h3,h4{color:var(--ink)}
/* ---------- header ---------- */
.wa-header{position:relative;overflow:hidden;background:linear-gradient(135deg,#006b58,#00a884);color:#fff;border-radius:22px;
  padding:18px 16px;margin-bottom:16px;display:flex;gap:14px;align-items:center;box-shadow:0 8px 22px rgba(0,128,105,.32)}
.wa-header::after{content:"";position:absolute;right:-34px;top:-34px;width:150px;height:150px;border-radius:50%;background:rgba(255,255,255,.08)}
.wa-logo{width:72px;height:72px;border-radius:50%;object-fit:cover;border:3px solid #fff;background:#fff;flex:none;position:relative;z-index:1}
.wa-head-text{position:relative;z-index:1}
.wa-title{font-size:clamp(1.3rem,5.8vw,1.85rem);font-weight:900;line-height:1.1;letter-spacing:.01em;color:#fff;
  text-shadow:0 2px 8px rgba(0,0,0,.3)}
.wa-addr{font-size:.76rem;color:#eafff0;margin-top:6px;line-height:1.4}
/* ---------- stepper ---------- */
.stepper{position:relative;display:flex;margin:14px 0 12px;background:var(--card);border-radius:18px;padding:14px 4px 10px;
  box-shadow:0 1px 3px var(--shadow)}
.track{position:absolute;top:28px;left:10%;right:10%;height:4px;background:var(--line);border-radius:4px}
.fill{height:100%;background:var(--g);border-radius:4px;transition:width .6s ease}
.stp{flex:1;text-align:center;position:relative;z-index:1}
.dot{width:32px;height:32px;line-height:32px;border-radius:50%;margin:0 auto;font-weight:700;font-size:.85rem;background:var(--line);color:#fff}
.stp.done .dot{background:var(--g)}
.stp.now .dot{background:var(--g);box-shadow:0 0 0 5px rgba(0,168,132,.25);animation:pulse 1.4s infinite}
.stp.fail .dot{background:var(--red);box-shadow:0 0 0 5px rgba(217,45,70,.2)}
.lbl{font-size:.68rem;color:var(--mut);margin-top:5px}
.stp.now .lbl,.stp.fail .lbl{color:var(--ink);font-weight:700}
@keyframes pulse{50%{box-shadow:0 0 0 9px rgba(0,168,132,.08)}}
/* ---------- round loader ---------- */
.ldr-overlay{position:fixed;inset:0;z-index:99999;background:var(--overlay);display:flex;align-items:center;
  justify-content:center;backdrop-filter:blur(4px)}
.ldr-card{width:min(92vw,420px);text-align:center}
.ldr{position:relative;width:176px;height:176px;margin:0 auto 20px}
.ldr-track,.ldr-ring{position:absolute;inset:0;border-radius:50%}
.ldr-track{border:13px solid var(--ring)}
.ldr-ring{border:13px solid transparent;border-top-color:#00a884;border-right-color:#25d366;animation:spin 1s linear infinite}
.ldr-core{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;
  font-weight:900;letter-spacing:.14em;color:var(--g);font-size:1.3rem;line-height:1.2;animation:breathe 2s ease-in-out infinite}
.ldr-label{font-size:1.15rem;font-weight:800;color:var(--ink)}
.ldr-hint{font-size:.82rem;color:var(--mut);margin:4px 0 6px}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes breathe{50%{transform:scale(.94);opacity:.8}}
/* ---------- first-open intro ---------- */
.intro{position:fixed;inset:0;z-index:100000;background:linear-gradient(160deg,#075e54,#00a884 60%,#25d366);
  display:flex;align-items:center;justify-content:center;animation:introOut .7s ease 5.7s forwards}
.intro .g{position:absolute;font-family:'Kalam','Segoe Script','Bradley Hand',cursive;font-size:clamp(2.8rem,15vw,4.6rem);
  font-weight:700;color:#fff;opacity:0;white-space:nowrap;animation:greet .85s ease both}
.g1{animation-delay:.3s!important}.g2{animation-delay:1.15s!important}.g3{animation-delay:2s!important}.g4{animation-delay:2.85s!important}
@keyframes greet{0%{opacity:0;clip-path:inset(0 100% 0 0)}12%{opacity:1}60%{opacity:1;clip-path:inset(0 0 0 0)}
  85%{opacity:1;clip-path:inset(0 0 0 0)}100%{opacity:0;clip-path:inset(0 0 0 0)}}
.fin{position:absolute;text-align:center;opacity:0;animation:finIn .9s ease 3.8s forwards}
.fin-logo{width:108px;height:108px;border-radius:50%;border:4px solid #fff;object-fit:cover;background:#fff;
  box-shadow:0 12px 30px rgba(0,0,0,.3);animation:pop .8s cubic-bezier(.2,1.4,.4,1) 3.8s both}
.fin-namaste{font-family:'Kalam','Segoe Script',cursive;font-size:clamp(2.6rem,13vw,3.8rem);font-weight:700;color:#fff;
  margin-top:10px;animation:write 1s ease 4.1s both}
.fin-sub{font-size:1.1rem;color:#e7fbe4;letter-spacing:.09em;margin-top:4px;animation:fadeUp .8s ease 4.9s both}
.intro-skip{position:absolute;top:18px;right:20px;color:#fff!important;font-weight:700;font-size:.9rem;opacity:.85;
  text-decoration:none!important;border:1px solid rgba(255,255,255,.6);border-radius:999px;padding:4px 14px}
@keyframes finIn{from{opacity:0;transform:translateY(14px) scale(.96)}to{opacity:1;transform:none}}
@keyframes pop{from{transform:scale(.4);opacity:0}to{transform:scale(1);opacity:1}}
@keyframes write{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(0 0 0 0)}}
@keyframes fadeUp{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@keyframes introOut{to{opacity:0;visibility:hidden}}
/* ---------- landing ---------- */
.landing{text-align:center;padding:26px 8px 6px}
.land-logo{width:116px;height:116px;border-radius:50%;border:4px solid #fff;box-shadow:0 8px 22px var(--shadow);object-fit:cover;background:#fff}
.namaste{font-size:2.4rem;font-weight:900;color:var(--g);margin-top:12px;line-height:1.1}
.land-school{font-size:1.5rem;font-weight:800;letter-spacing:.07em;color:var(--ink);margin-top:4px}
.land-sub{color:var(--mut);font-size:.88rem;margin-top:2px}
.pick-title{font-weight:800;font-size:1.05rem;margin:18px 2px 4px;color:var(--ink)}
.pick{background:var(--card);border-radius:18px;padding:14px 16px;margin:8px 0 6px;box-shadow:0 1px 3px var(--shadow);border-left:6px solid var(--g)}
.pick.pro{border-left-color:#25d366}
.pick h4{margin:0;font-size:1.15rem;color:var(--ink)}
.pick p{margin:4px 0 0;color:var(--mut);font-size:.9rem}
/* ---------- cards ---------- */
.hero{background:var(--card);border-radius:6px 18px 18px 18px;padding:18px 20px;margin:8px 0;box-shadow:0 1px 3px var(--shadow)}
.wordmark{font-size:2.2rem;font-weight:900;letter-spacing:.08em;line-height:1;
  background:linear-gradient(90deg,#00a884,#25d366);-webkit-background-clip:text;background-clip:text;color:transparent}
.tagline{color:var(--mut);margin-top:6px;font-size:.95rem}
.page-title{font-size:1.35rem;font-weight:800;margin:6px 0 2px;color:var(--ink)}
.dev{display:flex;gap:16px;align-items:center;background:var(--card);border-radius:18px;padding:16px 18px;margin:10px 0;
  box-shadow:0 1px 3px var(--shadow)}
.dev-av{width:84px;height:84px;border-radius:50%;object-fit:cover;flex:none;padding:3px;background:linear-gradient(135deg,#25d366,#008069)}
.dev-label{font-size:.72rem;letter-spacing:.18em;text-transform:uppercase;color:var(--mut);font-weight:700}
.dev-name{font-size:1.5rem;font-weight:900;color:var(--ink);line-height:1.1;margin:2px 0 8px}
.pill{display:inline-block;padding:6px 15px;margin:0 6px 4px 0;border-radius:999px;background:var(--pill);color:var(--pill-ink)!important;
  font-weight:700;font-size:.82rem;text-decoration:none!important;border:1px solid var(--pill-line)}
.pill:hover{background:#25d366;color:#fff!important}
.dev.sm .dev-av{width:52px;height:52px}.dev.sm .dev-name{font-size:1.1rem;margin-bottom:4px}
.thumbs{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
.thumbs img{width:78px;height:98px;object-fit:cover;border-radius:10px;border:2px solid var(--card);box-shadow:0 1px 3px var(--shadow)}
/* ---------- problems ---------- */
.issues{background:var(--red-bg);border:1px solid var(--red-line);border-left:7px solid var(--red);border-radius:14px;padding:12px 14px;margin:10px 0}
.issues-t{font-weight:800;color:var(--red-ink);font-size:1rem}
.issues ul{margin:6px 0 0;padding-left:1.1rem}
.issues li{font-size:.9rem;margin:3px 0}
.issues li.error{color:var(--red-ink)}.issues li.warn{color:var(--warn-ink)}
.ok-banner{background:var(--ok-bg);border:1px solid var(--ok-line);border-left:7px solid var(--g);border-radius:14px;padding:11px 14px;margin:10px 0;color:var(--ok-ink);font-weight:700}
.sec-card{border-radius:12px;padding:9px 12px;margin:6px 0;background:var(--card);border-left:7px solid var(--g);box-shadow:0 1px 2px var(--shadow);color:var(--ink)}
.sec-card.bad{border-left-color:var(--red);background:var(--red-bg)}
.sec-card b{color:var(--ink)}.sec-card .why{color:var(--red-ink);font-size:.85rem;margin-top:2px}
.sec-card .f{color:var(--mut)}
/* ---------- premium buttons ---------- */
.stButton>button,.stDownloadButton>button,.stLinkButton>a{
  min-height:3.1rem;border-radius:16px;font-weight:800;font-size:1rem;letter-spacing:.01em;
  transition:transform .15s ease,box-shadow .15s ease,border-color .15s ease,background .15s ease}
button[data-testid="stBaseButton-primary"],.stButton>button[kind="primary"],.stDownloadButton>button[kind="primary"]{
  background:linear-gradient(135deg,#00a884 0%,#14c58f 100%)!important;border:0!important;color:#fff!important;
  box-shadow:0 8px 20px rgba(0,168,132,.38),inset 0 1px 0 rgba(255,255,255,.28)}
button[data-testid="stBaseButton-primary"]:hover,.stButton>button[kind="primary"]:hover{
  transform:translateY(-2px);box-shadow:0 12px 26px rgba(0,168,132,.46),inset 0 1px 0 rgba(255,255,255,.28)}
button[data-testid="stBaseButton-secondary"],.stButton>button[kind="secondary"],.stDownloadButton>button[kind="secondary"]{
  background:var(--card)!important;color:var(--ink)!important;border:1.6px solid var(--line)!important;box-shadow:0 2px 8px var(--shadow)}
button[data-testid="stBaseButton-secondary"]:hover,.stButton>button[kind="secondary"]:hover{
  border-color:var(--g)!important;color:var(--g)!important;transform:translateY(-1px)}
.stButton>button:active,.stDownloadButton>button:active{transform:scale(.98)}
.stButton>button:disabled{opacity:.45;box-shadow:none}
.st-key-chg_mode button{min-height:2.4rem;font-size:.85rem;border-radius:999px;padding:0 16px}
.st-key-chg_mode{margin-bottom:6px}
/* ---------- other widgets ---------- */
.stTextInput input,.stTextArea textarea,.stNumberInput input{border-radius:12px;font-size:1rem}
[data-testid="stMetric"]{background:var(--card);border-radius:14px;padding:10px 14px;box-shadow:0 1px 3px var(--shadow)}
[data-testid="stExpander"]{background:var(--card);border:0;border-radius:14px;box-shadow:0 1px 3px var(--shadow)}
[data-testid="stFileUploaderDropzone"]{border:2px dashed var(--g);border-radius:18px;background:var(--card);padding:2rem 1rem}
[data-testid="stAlert"]{border-radius:12px}
@media (max-width:640px){
  .block-container{padding:2.6rem .6rem 3rem}
  .wa-logo{width:60px;height:60px}.wa-addr{font-size:.7rem}
  .namaste{font-size:2rem}.land-school{font-size:1.25rem}
  .dev{padding:12px}.dev-av{width:68px;height:68px}.dev-name{font-size:1.25rem}
  .lbl{font-size:.62rem}.dot{width:28px;height:28px;line-height:28px}.track{top:26px}
}
</style>"""

# Dark mode: follow the app theme (phone dark mode). Same colours via variables, nothing hard-coded to light.
DARK_VARS = ("--bg:#0b141a;--card:#16232b;--ink:#e9edef;--mut:#9aa8b0;--line:#34454f;--pill:#15382f;--pill-ink:#7ee8b8;"
             "--pill-line:#1f5a49;--ring:#173a31;--overlay:rgba(11,20,26,.96);--red-bg:#3a1b21;--red-line:#7a2c38;"
             "--red-ink:#ffb3be;--warn-ink:#ffcc80;--ok-bg:#12332a;--ok-line:#1f6a52;--ok-ink:#9af0c9;--shadow:rgba(0,0,0,.55);")


def theme_css() -> str:
    try:
        t = st.context.theme.type
    except Exception:
        t = None
    if t == "dark":
        return "<style>:root{" + DARK_VARS + "}</style>"
    if t == "light":
        return ""
    return "<style>@media (prefers-color-scheme: dark){:root{" + DARK_VARS + "}}</style>"  # theme not known yet


st.markdown(CSS + theme_css(), unsafe_allow_html=True)


# ----------------------------------------------------------------------------- html helpers
@st.cache_data(show_spinner=False)
def _img_b64(path: str, mtime: float, px: int) -> str:
    """Shrink a branding image once (any size you upload) and cache it as a small data URI."""
    from PIL import Image
    im = Image.open(path)
    im.thumbnail((px, px))
    buf = io.BytesIO()
    if im.mode in ("RGBA", "LA", "P"):
        im.convert("RGBA").save(buf, "PNG", optimize=True)
        mime = "image/png"
    else:
        im.convert("RGB").save(buf, "JPEG", quality=88)
        mime = "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(buf.getvalue()).decode()


def img_uri(path: Path | None, px: int = 320) -> str:
    if not path or not path.exists():
        return ""
    try:
        return _img_b64(str(path), path.stat().st_mtime, px)
    except Exception:
        mime = {".png": "image/png", ".webp": "image/webp"}.get(path.suffix.lower(), "image/jpeg")
        return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def header_html() -> str:
    logo = img_uri(LOGO)
    img = f'<img class="wa-logo" src="{logo}"/>' if logo else ""
    lines = "<br>".join(esc(x.strip()) for x in str(PROFILE.get("address_lines", "")).split("\n") if x.strip())
    name = esc(PROFILE.get("school_name", "S.N. CBSE School Birpur"))
    return f'<div class="wa-header">{img}<div class="wa-head-text"><div class="wa-title">{name}</div><div class="wa-addr">{lines}</div></div></div>'


def dev_card_html(small: bool = False) -> str:
    av = img_uri(DEV_IMG)
    img = f'<img class="dev-av" src="{av}"/>' if av else ""
    return (f'<div class="dev{" sm" if small else ""}">{img}<div><div class="dev-label">Developer</div>'
            f'<div class="dev-name">ANIKET SHARMA</div>'
            f'<a class="pill" href="{esc(GITHUB_URL)}" target="_blank">GitHub</a>'
            f'<a class="pill" href="{esc(LINKEDIN_URL)}" target="_blank">LinkedIn</a></div></div>')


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


def loader_html(stage: int) -> str:
    """Full-screen round loader: spinning ring around ANIK-TRON, with the progress line below."""
    return ('<div class="ldr-overlay"><div class="ldr-card"><div class="ldr"><div class="ldr-track"></div>'
            '<div class="ldr-ring"></div><div class="ldr-core"><span>ANIK</span><span>TRON</span></div></div>'
            f'<div class="ldr-label">{esc(STAGE_LABEL.get(stage, "Working"))}…</div>'
            '<div class="ldr-hint">Please keep this screen open</div>'
            f'{stepper_html(stage)}</div></div>')


def stage_of(stt: dict | None) -> tuple[int, bool]:
    if not stt or not stt.get("values"):
        return 0, False
    v = stt["values"]
    if stt["status"] == "completed":
        return 5, False
    if stt["status"] == "awaiting_approval":
        return (3, False) if v.get("arranged_paper") else (1, True)
    return 1, False


# ----------------------------------------------------------------------------- state helpers
def current_job() -> str | None:
    return st.query_params.get("job")


def set_job(job_id: str) -> None:
    st.query_params["job"] = job_id  # survives a browser refresh


def clear_job() -> None:
    if "job" in st.query_params:
        del st.query_params["job"]


def goto(page: str) -> None:
    st.session_state["goto"] = page
    st.rerun()


def set_mode(mode: str | None) -> None:
    st.session_state["mode"] = mode
    if mode:
        st.query_params["mode"] = mode
    elif "mode" in st.query_params:
        del st.query_params["mode"]
    st.rerun()


def load_status() -> dict | None:
    j = current_job()
    if not j:
        return None
    try:
        return backend.job_status(j)
    except Exception as e:
        st.error(f"Could not load job: {e}")
        return None


# teacher details: typed once (landing or any teacher box), remembered on the server
DETAIL_FIELDS = {"teacher": "Teacher name", "contact": "Teacher contact (email / phone)",
                 "footer_quote": "Footer quote", "footer_author": "Footer signature"}
DETAILS_FILE = backend.EXTRACTED_DIR / "teacher_details.json"


def init_details() -> None:
    if "details_loaded" in st.session_state:
        return
    saved: dict = {}
    try:
        saved = json.loads(DETAILS_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    for k in DETAIL_FIELDS:
        st.session_state["d_" + k] = saved.get(k, "")
    st.session_state["details_loaded"] = True


def _sync(prefix: str, k: str) -> None:
    st.session_state["d_" + k] = st.session_state[f"{prefix}_{k}"]


def detail_input(prefix: str, k: str, multiline: bool = False, placeholder: str = "") -> None:
    wk = f"{prefix}_{k}"
    st.session_state[wk] = st.session_state.get("d_" + k, "")  # the shared value is the source of truth
    fn = st.text_area if multiline else st.text_input
    kw = {"height": 90} if multiline else {}
    fn(DETAIL_FIELDS[k], key=wk, on_change=_sync, args=(prefix, k), placeholder=placeholder, **kw)


def teacher_box(prefix: str, expanded: bool = True) -> None:
    with st.expander("👩‍🏫 Teacher details", expanded=expanded):
        detail_input(prefix, "teacher", placeholder="e.g. Aniket Sir")
        detail_input(prefix, "contact")
        detail_input(prefix, "footer_quote", multiline=True)
        detail_input(prefix, "footer_author", placeholder="e.g. — Aniket Sir")
        st.caption("School name, address, phone, email and website are fixed in branding/school_profile.json.")


def side_vals() -> dict:
    vals = {k: str(st.session_state.get("d_" + k, "")).strip() for k in DETAIL_FIELDS}
    try:
        if not DETAILS_FILE.exists() or json.loads(DETAILS_FILE.read_text(encoding="utf-8")) != vals:
            DETAILS_FILE.write_text(json.dumps(vals, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return vals


def details_changed(cfg: dict) -> bool:
    return any((cfg.get(k) or "") != v for k, v in SIDE.items())


def run_with_progress(label: str, fn, *args, **kw):
    """Run a backend job with the full-screen round loader (ANIK-TRON in a spinning ring)."""
    ph = st.empty()
    ph.markdown(loader_html(1), unsafe_allow_html=True)

    def on_step(node: str) -> None:
        ph.markdown(loader_html(NODE_STAGE.get(node, 1)), unsafe_allow_html=True)
    try:
        res = fn(*args, on_step=on_step, **kw)
        ph.empty()
        return res
    except Exception as e:
        ph.empty()
        st.error(f"Processing failed: {type(e).__name__}: {str(e)[:300]}")
        return None


# ----------------------------------------------------------------------------- shared widgets
@st.cache_data(show_spinner=False)
def _render(path: str, mtime: float) -> list[bytes]:
    return paper.render_pdf_pages(path, dpi=100)


def show_pdf(path: str | None) -> None:
    if not path or not Path(path).exists():
        st.info("No PDF yet.")
        return
    try:
        pages = _render(path, Path(path).stat().st_mtime)
    except ImportError:
        st.warning("Install PyMuPDF (pip install pymupdf) to preview PDF pages here.")
        return
    if len(pages) == 1:
        st.image(pages[0], width="stretch")
    else:
        for t, img in zip(st.tabs([f"Page {i + 1}" for i in range(len(pages))]), pages):
            t.image(img, width="stretch")


def issues_banner(ap: dict) -> None:
    issues = ap.get("issues") or []
    if not issues:
        st.markdown('<div class="ok-banner">✅ No problems found. Check the preview and approve.</div>', unsafe_allow_html=True)
        return
    errs = sum(1 for i in issues if i["level"] == "error")
    rows = "".join(f'<li class="{i["level"]}"><b>{esc(i["pos"] or "Paper")}</b> · {esc(i["message"])}</li>' for i in issues[:8])
    more = f'<li>…and {len(issues) - 8} more</li>' if len(issues) > 8 else ""
    st.markdown(f'<div class="issues"><div class="issues-t">⚠️ {len(issues)} thing(s) to check · {errs} serious</div>'
                f'<ul>{rows}{more}</ul></div>', unsafe_allow_html=True)


def sections_overview(ap: dict) -> None:
    by_sec: dict[str, list[dict]] = {}
    for i in ap.get("issues") or []:
        if i.get("section"):
            by_sec.setdefault(i["section"], []).append(i)
    for s in ap["sections"]:
        bad = by_sec.get(s["letter"], [])
        why = "".join(f'<div class="why">{esc(i["pos"])} · {esc(i["message"])}</div>' for i in bad)
        st.markdown(f'<div class="sec-card{" bad" if bad else ""}"><b>{esc(s["letter"])} · {esc(s["name"])}</b> '
                    f'<span class="f">{esc(s["formula"])}</span>{why}</div>', unsafe_allow_html=True)


def issue_maps(ap: dict) -> tuple[dict, dict]:
    by_q: dict[str, list[dict]] = {}
    pos: dict[str, str] = {}
    for s in ap["sections"]:
        for q in s["questions"]:
            pos[q["question_id"]] = q.get("pos", "")
            if q.get("issues"):
                by_q[q["question_id"]] = q["issues"]
    return by_q, pos


def confidence_badge(c: float, review: bool) -> str:
    return ("🔴" if c < 0.6 else "🟡" if (c < 0.85 or review) else "🟢") + f" {c:.0%}"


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
    if st.button("↩ Rescan now", type="primary", width="stretch"):
        if run_with_progress("Rescanning", backend.resume_job, current_job(), "reject", None, scan_instructions=note):
            st.session_state.pop("wc_key", None)
            st.rerun()
    return True


def thumbs_html(files: list) -> str:
    out = []
    for f in files:
        if Path(f.name).suffix.lower() in backend.IMAGE_EXT:
            try:
                from PIL import Image
                im = Image.open(io.BytesIO(f.getvalue()))
                im.thumbnail((200, 260))
                buf = io.BytesIO()
                im.convert("RGB").save(buf, "JPEG", quality=70)
                out.append(f'<img src="data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode()}"/>')
                continue
            except Exception:
                pass
        out.append('<img alt="file" src="data:image/svg+xml;utf8,<svg xmlns=\'http://www.w3.org/2000/svg\' width=\'78\' height=\'98\'><rect width=\'78\' height=\'98\' fill=\'%23d9fdd3\'/></svg>"/>')
    return f'<div class="thumbs">{"".join(out)}</div>'


def subject_choices() -> tuple[list[str], dict]:
    subjects = backend.list_subjects()
    labels = {"auto": "Automatic detection"} | {s["id"]: s["name"] for s in subjects}
    return list(labels), labels


# ----------------------------------------------------------------------------- landing
def intro_html() -> str:
    logo = img_uri(LOGO)
    img = f'<img class="fin-logo" src="{logo}"/>' if logo else ""
    return ('<div class="intro"><a class="intro-skip" href="?intro=0" target="_self">Skip</a>'
            '<div class="g g1">नमस्ते</div><div class="g g2">Hello</div><div class="g g3">வணக்கம்</div>'
            '<div class="g g4">নমস্কার</div>'
            f'<div class="fin">{img}<div class="fin-namaste">नमस्ते !!!</div>'
            '<div class="fin-sub">Teacher of SN CBSE</div></div></div>')


def landing() -> None:
    if not st.session_state.get("intro_shown") and st.query_params.get("intro") != "0":
        st.markdown(intro_html(), unsafe_allow_html=True)  # plays once per visit, then fades out by itself
    st.session_state["intro_shown"] = True
    logo = img_uri(LOGO)
    img = f'<img class="land-logo" src="{logo}"/>' if logo else ""
    st.markdown(f'<div class="landing">{img}<div class="namaste">नमस्ते !!!</div>'
                f'<div class="land-school">Teacher of SN CBSE</div><div class="land-sub">Birpur · Supaul · Bihar</div></div>',
                unsafe_allow_html=True)
    detail_input("land", "teacher", placeholder="Enter teacher name…")
    st.markdown('<div class="pick-title">How do you want to work?</div>', unsafe_allow_html=True)
    st.markdown('<div class="pick"><h4>⚡ Simple</h4><p>Upload photos of the paper. We do everything and '
                'show the preview. You check it and download the PDF.</p></div>', unsafe_allow_html=True)
    if st.button("Use Simple", type="primary", width="stretch", key="pick_simple"):
        set_mode("simple")
    st.markdown('<div class="pick pro"><h4>🛠 Pro</h4><p>Full control: arrange sections, edit every question, '
                'fix diagrams, school details and more.</p></div>', unsafe_allow_html=True)
    if st.button("Use Pro", width="stretch", key="pick_pro"):
        set_mode("pro")
    st.markdown(dev_card_html(), unsafe_allow_html=True)


# ----------------------------------------------------------------------------- SIMPLE mode
def page_simple() -> None:
    st.markdown('<div class="page-title">⚡ Simple</div>', unsafe_allow_html=True)
    stt = STT
    if stt and stt["values"]:
        if stt["status"] == "completed":
            return simple_done(stt)
        if stt["status"] == "awaiting_approval":
            return simple_preview(stt)
    simple_upload()


def simple_upload() -> None:
    ctr = st.session_state.setdefault("simple_ctr", 0)
    st.markdown("#### 1 · Upload the question paper")
    st.caption("Photos of the pages (in order), or a Word / text file.")
    files = st.file_uploader("Tap to choose photos or a file", accept_multiple_files=True, key=f"simple_up_{ctr}",
                             type=["jpg", "jpeg", "png", "webp", "tif", "tiff", "docx", "txt"],
                             label_visibility="collapsed")
    good = []
    for f in files or []:
        err = backend.validate_upload(f.name, f.size)
        if err:
            st.error(err)
        else:
            good.append(f)
    if good:
        st.markdown(thumbs_html(good), unsafe_allow_html=True)
        st.caption(f"{len(good)} file(s) ready")
    ids, labels = subject_choices()
    with st.expander("More details (optional)"):
        subject = st.selectbox("Subject", ids, format_func=labels.get)
        a, b = st.columns(2)
        exam = a.text_input("Exam name", placeholder="e.g. Unit 2 Examination")
        cls = b.text_input("Class", placeholder="e.g. 8")
        sec = a.text_input("Section", placeholder="e.g. A")
        mx = b.text_input("Maximum marks", placeholder="e.g. 25")
        dur = a.text_input("Time", placeholder="e.g. 1 hour")
    st.markdown("#### 2 · Make the paper")
    if st.button("✨ Make question paper", type="primary", width="stretch", disabled=not good):
        job = backend.new_job_id()
        recs = backend.save_uploads(job, [(f.name, f.getvalue()) for f in good])
        cfg = {"exam_name": exam, "class": cls, "section": sec, "duration": dur,
               "maximum_marks": backend._num(mx), "subject": labels[subject] if subject != "auto" else "", **SIDE}
        set_job(job)
        if run_with_progress("Starting", backend.start_job, job, recs, subject, cfg, name=exam or "Question paper"):
            st.session_state["simple_ctr"] = ctr + 1
            st.rerun()


def simple_preview(stt: dict) -> None:
    v, job = stt["values"], current_job()
    if no_paper(v):
        if st.button("🔄 Start over", width="stretch"):
            clear_job()
            st.rerun()
        return
    ap = v["arranged_paper"]
    st.markdown("#### 3 · Check the preview")
    issues_banner(ap)
    show_pdf(v.get("preview_pdf_path"))
    st.caption("Red text in this preview shows what to check. The final PDF will not have red marks.")
    has_err = any(i["level"] == "error" for i in ap.get("issues", []))
    ack = True
    if has_err:
        ack = st.checkbox("I checked the serious problems above and want to continue")
    changed = details_changed(ap["config"])
    if st.button("✅ Approve and download PDF", type="primary", width="stretch", disabled=not ack):
        ok = True
        if changed:
            ok = bool(run_with_progress("Applying details", backend.resume_job, job, "edit", {"paper_config": dict(SIDE)}))
        if ok and run_with_progress("Making your PDF", backend.resume_job, job, "approve", None):
            st.rerun()
    c1, c2 = st.columns(2)
    if c1.button("✏️ Fix problems in Pro", width="stretch"):
        st.session_state["goto"] = "Approve"
        set_mode("pro")
    if c2.button("🔄 Start over", width="stretch"):
        clear_job()
        st.rerun()


def simple_done(stt: dict) -> None:
    v = stt["values"]
    path = v["final_pdf_path"]
    st.markdown('<div class="ok-banner">🎉 Your question paper is ready</div>', unsafe_allow_html=True)
    st.download_button("⬇ Download PDF", Path(path).read_bytes(), file_name=Path(path).name,
                       mime="application/pdf", type="primary", width="stretch")
    for n in (v.get("pdf_report") or {}).get("notes", []):
        st.info(n)
    show_pdf(path)
    if st.button("➕ New question paper", width="stretch"):
        clear_job()
        st.rerun()


# ----------------------------------------------------------------------------- PRO mode
def page_dashboard() -> None:
    st.markdown('<div class="hero"><div class="wordmark">ANIK-TRON</div>'
                '<div class="tagline">a Question Scanner to PDF · Pro</div></div>', unsafe_allow_html=True)
    teacher_box("pro_home", expanded=True)
    jobs = backend.list_jobs()
    c1, c2, c3 = st.columns(3)
    c1.metric("Papers", len(jobs))
    c2.metric("To review", sum(j.get("status") == "awaiting_approval" for j in jobs))
    c3.metric("Done", sum(j.get("status") == "completed" for j in jobs))
    if st.button("➕ New question paper", type="primary", width="stretch"):
        clear_job()
        st.session_state.pop("pages", None)
        goto("New Scan")
    st.markdown("#### Recent projects")
    if not jobs:
        st.info("No projects yet.")
    for j in jobs[:15]:
        status = {"awaiting_approval": "🟠 Awaiting review", "completed": "🟢 Completed", "running": "🔵 Running",
                  "error": "🔴 Error"}.get(j.get("status"), j.get("status", ""))
        with st.container(border=True):
            st.write(f"**{j.get('name', j['job_id'])}** · {j.get('subject', '')}")
            st.caption(f"{status} · {j['created'][:16].replace('T', ' ')} · `{j['job_id']}`")
            if j.get("error"):
                st.caption(j["error"])
            if st.button("Open", key=f"open_{j['job_id']}", width="stretch"):
                set_job(j["job_id"])
                goto("PDF" if j.get("status") == "completed" else "Approve")


def page_upload() -> None:
    st.markdown('<div class="page-title">New Scan</div>', unsafe_allow_html=True)
    teacher_box("pro_up", expanded=False)
    pages: list[dict] = st.session_state.setdefault("pages", [])
    ctr = st.session_state.setdefault("uploader_ctr", 0)
    imgs = st.file_uploader("📷 Drop images here (JPG, PNG, WEBP, TIFF). Several pages allowed.",
                            type=["jpg", "jpeg", "png", "webp", "tif", "tiff"], accept_multiple_files=True,
                            key=f"img_up_{ctr}")
    with st.expander("Or upload a DOCX / TXT question file"):
        docs = st.file_uploader("DOCX or TXT", type=["docx", "txt"], accept_multiple_files=True, key=f"doc_up_{ctr}")
    new = list(imgs or []) + list(docs or [])
    if new:
        for f in new:
            err = backend.validate_upload(f.name, f.size)
            if err:
                st.error(err)
            else:
                pages.append({"name": f.name, "data": f.getvalue()})
        st.session_state["uploader_ctr"] = ctr + 1
        st.rerun()
    if pages:
        st.markdown("#### Pages (in order)")
        for i, p in enumerate(pages):
            c0, c1, c2, c3, c4 = st.columns([1.3, 4, 1, 1, 1])
            if Path(p["name"]).suffix.lower() in backend.IMAGE_EXT:
                c0.image(p["data"], width=70)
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
    ids, labels = subject_choices()
    subject = st.selectbox("Subject", ids, format_func=labels.get)
    name = st.text_input("Project name")
    with st.expander("Paper settings (optional, can be changed later)"):
        a, b = st.columns(2)
        exam = a.text_input("Exam name")
        cls = b.text_input("Class")
        sec = a.text_input("Section")
        dur = b.text_input("Duration")
        mx = a.text_input("Maximum marks")
    scan_note = st.text_area("Scan instructions (optional)", placeholder="e.g. Page 2 is rotated; questions are in Hindi.")
    if st.button("🔍 Scan", type="primary", width="stretch", disabled=not pages):
        job = backend.new_job_id()
        recs = backend.save_uploads(job, [(p["name"], p["data"]) for p in pages])
        cfg = {"exam_name": exam, "class": cls, "section": sec, "duration": dur, "maximum_marks": backend._num(mx),
               "subject": labels[subject] if subject != "auto" else "", **SIDE}
        set_job(job)
        if run_with_progress("Starting", backend.start_job, job, recs, subject, cfg, name=name, scan_instructions=scan_note):
            st.session_state.pop("pages", None)
            goto("Extracted")


def page_extraction() -> None:
    st.markdown('<div class="page-title">Extracted</div>', unsafe_allow_html=True)
    stt = STT
    if not stt or not stt["values"]:
        st.info("No job selected.")
        return
    v = stt["values"]
    qr = v.get("quality_report", {})
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Questions", qr.get("num_questions", 0))
    c2.metric("Diagrams", qr.get("num_visuals", 0))
    c3.metric("Review", qr.get("needs_review_count", 0))
    c4.metric("Confidence", f"{qr.get('average_confidence', 0):.0%}")
    for e in qr.get("errors", []) + v.get("errors", [])[-8:]:
        st.error(e)
    for w in qr.get("warnings", []):
        st.warning(w)
    tabs = st.tabs(["Questions", "Diagrams", "JSON"])
    with tabs[0]:
        for q in v.get("extracted_questions", []):
            tag = confidence_badge(q["confidence"], q["needs_review"])
            with st.expander(f"{tag}  Q{q.get('original_number') or '?'} (p{q['source_page']})  {q['text'][:60]}"):
                st.text(q["text"])
                for o in q["options"]:
                    st.text(o)
                if q["needs_review"]:
                    st.warning(q.get("uncertainty_notes") or "Needs review")
                for s in q["sub_questions"]:
                    st.text(f"{s.get('original_number') or ''} {s['text']}")
    with tabs[1]:
        for va in v.get("visual_assets", []):
            if Path(va["source_crop"]).exists():
                st.image(va["source_crop"], width=260)
            st.caption(f"**{va['visual_id']}** · {va['type']} · page {va['source_page']} · {va['description']}")
    with tabs[2]:
        hist = v.get("extraction_history", [])
        if hist and Path(hist[-1]["json"]).exists():
            st.json(json.loads(Path(hist[-1]["json"]).read_text(encoding="utf-8")), expanded=False)
    if stt["status"] == "awaiting_approval" and st.button("Continue to arrangement ➜", type="primary", width="stretch"):
        goto("Arrange")


def working_copy(v: dict) -> tuple[list[dict], dict]:
    key = f"wc_{current_job()}_{v.get('arrangement_version', 0)}_{v.get('extraction_version', 1)}"
    if st.session_state.get("wc_key") != key:
        edits = v.get("human_edits") or {}
        st.session_state["wc_key"] = key
        st.session_state["wq"] = deepcopy(edits.get("questions") or v.get("extracted_questions", []))
        st.session_state["wv"] = deepcopy(edits.get("visuals") or {})
    return st.session_state["wq"], st.session_state["wv"]


def question_editor(wq: list[dict], text_mode: bool, ap: dict) -> None:
    by_q, pos = issue_maps(ap)
    for i, q in enumerate(wq):
        qid = q["question_id"]
        qi = by_q.get(qid, [])
        serious = any(x["level"] == "error" for x in qi)
        flag = "🔴" if serious else "🟠" if qi else confidence_badge(q.get("confidence", 0), q.get("needs_review", False))
        with st.expander(f"{flag} {pos.get(qid, '')}  {q['text'][:50]}", expanded=serious):
            for x in qi:
                (st.error if x["level"] == "error" else st.warning)(x["message"])
            if q.get("needs_review") and not qi:
                st.warning(q.get("uncertainty_notes") or "Needs review")
            if text_mode:
                q["text"] = st.text_area("Text", q["text"], key=f"t_{qid}", height=120)
                opts = st.text_area("Options (one per line)", "\n".join(q["options"]), key=f"o_{qid}")
                q["options"] = [o for o in opts.split("\n") if o.strip()]
                for s in q["sub_questions"]:
                    s["text"] = st.text_area(f"Sub-question {s.get('original_number') or ''}", s["text"], key=f"s_{s['question_id']}")
                q["needs_review"] = st.checkbox("Still needs review", q.get("needs_review", False), key=f"nr_{qid}")
            else:
                a, b = st.columns(2)
                q["marks"] = backend._num(a.text_input("Marks", paper.fmt_marks(q.get("marks")), key=f"m_{qid}"))
                types = paper.SECTION_ORDER
                q["question_type"] = b.selectbox("Type", types, index=types.index(paper.classify_question(q)), key=f"ty_{qid}")
            c1, c2, c3, c4 = st.columns([1, 1, 2, 1])
            if c1.button("↑", key=f"u_{qid}") and i > 0:
                wq[i - 1], wq[i] = wq[i], wq[i - 1]
                st.rerun()
            if c2.button("↓", key=f"d_{qid}") and i < len(wq) - 1:
                wq[i + 1], wq[i] = wq[i], wq[i + 1]
                st.rerun()
            ok = c3.checkbox("Confirm delete", key=f"cd_{qid}")
            if c4.button("Delete", key=f"del_{qid}", disabled=not ok):
                wq.pop(i)
                st.rerun()


def submit_edit(job: str, edits: dict, then: str | None = None) -> None:
    if run_with_progress("Rebuilding arrangement", backend.resume_job, job, "edit", edits):
        if then:
            goto(then)
        st.rerun()


def page_arrangement() -> None:
    st.markdown('<div class="page-title">Arrange</div>', unsafe_allow_html=True)
    stt = STT
    if not stt or stt["status"] != "awaiting_approval":
        st.info("Nothing to review yet. Upload and scan a paper first.")
        return
    v = stt["values"]
    if no_paper(v):
        return
    ap = v["arranged_paper"]
    cfg = ap["config"]
    wq, wv = working_copy(v)
    issues_banner(ap)
    sections_overview(ap)
    with st.expander("Paper settings"):
        a, b = st.columns(2)
        c = {"school_name": a.text_input("School", cfg.get("school_name", "")),
             "exam_name": b.text_input("Exam", cfg.get("exam_name", "")),
             "class": a.text_input("Class", cfg.get("class", "")),
             "subject": b.text_input("Subject", cfg.get("subject", "")),
             "duration": a.text_input("Duration", cfg.get("duration", "")),
             "maximum_marks": backend._num(b.text_input("Maximum marks", paper.fmt_marks(cfg.get("maximum_marks")))),
             "question_order": a.selectbox("Question order", ["by_type", "original"],
                                           index=["by_type", "original"].index(cfg.get("question_order", "by_type")),
                                           format_func={"by_type": "Group by type", "original": "Original order"}.get),
             "section": b.text_input("Section (A / B / C)", cfg.get("section", "")),
             "layout": a.selectbox("PDF design", ["school", "flat"], index=["school", "flat"].index(cfg.get("layout", "school")),
                                   format_func={"school": "School design", "flat": "Plain"}.get),
             "general_instructions": st.text_area("General instructions", cfg.get("general_instructions", "")),
             "address_lines": st.text_area("Address lines under school name", cfg.get("address_lines", ""))}
        titles = {}
        for t in paper.SECTION_ORDER[:-1]:
            titles[t] = st.text_input(f"Section title: {t}", cfg.get("section_titles", {}).get(t, ""), key=f"st_{t}")
        c["section_titles"] = {k: x for k, x in titles.items() if x}
        st.markdown("**Sections: internal choice and instruction**")
        attempt, instr = {}, {}
        for sec in ap["sections"]:
            t = sec["type"]
            n = st.number_input(f"{sec['letter']} · attempt any (0 = all)", 0, 30, int(sec.get("attempt") or 0), key=f"at_{t}")
            if n:
                attempt[t] = int(n)
            ins = st.text_input(f"{sec['letter']} · instruction (empty = automatic)",
                                (cfg.get("section_instructions") or {}).get(t, ""), key=f"in_{t}",
                                placeholder=sec.get("instruction", ""))
            if ins.strip():
                instr[t] = ins.strip()
        c["section_attempt"], c["section_instructions"] = attempt, instr
        c.update(SIDE)
    st.markdown("#### Questions: order, marks, type")
    question_editor(wq, False, ap)
    if st.button("Save and continue to approval ➜", type="primary", width="stretch"):
        submit_edit(current_job(), {"questions": wq, "visuals": wv, "paper_config": c}, then="Approve")
    if st.button("💾 Save only", width="stretch"):
        submit_edit(current_job(), {"questions": wq, "visuals": wv, "paper_config": c})


def diagram_editor(v: dict, wv: dict) -> None:
    job = current_job()
    if not v.get("visual_assets"):
        st.caption("No diagrams found in this paper.")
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
    st.markdown('<div class="page-title">Approve</div>', unsafe_allow_html=True)
    stt = STT
    if not stt or stt["status"] != "awaiting_approval":
        st.info("Nothing to review yet. Upload and scan a paper first.")
        return
    v, job = stt["values"], current_job()
    if no_paper(v):
        return
    ap = v["arranged_paper"]
    wq, wv = working_copy(v)
    issues_banner(ap)
    show_pdf(v.get("preview_pdf_path"))
    st.caption("Red text in this preview shows what to check. The final PDF will not have red marks.")
    t1, t2 = st.tabs(["✏️ Edit text", "🖼 Diagrams"])
    with t1:
        question_editor(wq, True, ap)
    with t2:
        diagram_editor(v, wv)
    st.divider()
    pending = sum(1 for q in wq if q.get("needs_review"))
    ack = True
    if pending:
        ack = st.checkbox(f"I reviewed the {pending} uncertain question(s) and accept the paper as it is.")
    changed = details_changed(ap["config"])
    if changed:
        st.info("Teacher details changed. Tap Save edits to refresh the preview (Approve also applies them).")
    if st.button("✅ Approve and generate PDF", type="primary", width="stretch", disabled=not ack):
        ok = True
        if changed:
            ok = bool(run_with_progress("Applying details", backend.resume_job, job, "edit",
                                        {"questions": wq, "visuals": wv, "paper_config": dict(SIDE)}))
        if ok and run_with_progress("Making your PDF", backend.resume_job, job, "approve", {"questions": wq, "visuals": wv}):
            goto("PDF")
    if st.button("💾 Save edits and rebuild preview", width="stretch"):
        submit_edit(job, {"questions": wq, "visuals": wv, "paper_config": dict(SIDE)})
    note = st.text_input("Rescan instructions", key="rescan_note")
    if st.button("↩ Reject and rescan", width="stretch"):
        if run_with_progress("Rescanning", backend.resume_job, job, "reject", None, scan_instructions=note):
            st.session_state.pop("wc_key", None)
            goto("Extracted")


def page_output() -> None:
    st.markdown('<div class="page-title">PDF</div>', unsafe_allow_html=True)
    stt = STT
    if not stt or stt["status"] != "completed":
        st.info("The final PDF appears here after approval.")
        return
    v = stt["values"]
    path = v["final_pdf_path"]
    st.download_button("⬇ Download PDF", Path(path).read_bytes(), file_name=Path(path).name,
                       mime="application/pdf", type="primary", width="stretch")
    rep = v.get("pdf_report", {})
    for n in rep.get("notes", []):
        st.info(n)
    for i in rep.get("issues", []):
        st.warning(i)
    show_pdf(path)
    ap = v["arranged_paper"]
    with st.expander("Document metadata"):
        st.json({"job_id": v["job_id"], "subject": v["subject"], "questions": ap["question_count"],
                 "total_marks": ap["total_marks"], "pages": rep.get("pages"), "config": ap["config"]}, expanded=False)


PRO_PAGES = {"Home": page_dashboard, "New Scan": page_upload, "Extracted": page_extraction,
             "Arrange": page_arrangement, "Approve": page_approval, "PDF": page_output}


def page_pro() -> None:
    if "goto" in st.session_state:
        st.session_state["nav"] = st.session_state.pop("goto")
    elif "nav" not in st.session_state:
        st.session_state["nav"] = ("PDF" if STT and STT["status"] == "completed" else
                                   "Approve" if STT and STT["status"] == "awaiting_approval" else "Home")
    sel = st.segmented_control("Menu", PAGES, key="nav", label_visibility="collapsed")
    page = sel or st.session_state.get("last_page", "Home")
    st.session_state["last_page"] = page
    PRO_PAGES[page]()


# ----------------------------------------------------------------------------- router
init_details()
SIDE = side_vals()
if "mode" not in st.session_state:
    st.session_state["mode"] = st.query_params.get("mode")
MODE = st.session_state.get("mode")
STT = load_status() if MODE else None

st.markdown(header_html(), unsafe_allow_html=True)

if MODE not in ("simple", "pro"):
    landing()
else:
    if st.button("← Change mode", key="chg_mode"):
        set_mode(None)
    st.markdown(stepper_html(*stage_of(STT)), unsafe_allow_html=True)
    page_simple() if MODE == "simple" else page_pro()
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
