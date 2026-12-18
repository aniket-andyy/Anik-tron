# ANIKTRON

Handwritten question-paper extraction and reconstruction: upload images, extract questions and diagrams with Gemini vision, review and edit, approve, get a print-ready A4 PDF. Workflow engine: LangGraph (persistent SQLite checkpoints, interrupt/resume). UI: Streamlit.

## Install
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # then put your GOOGLE_API_KEY in .env
streamlit run ui.py
```
Get a Gemini key at https://aistudio.google.com/apikey. `GROQ_API_KEY` is an optional fallback.

## Fonts (important for the PDF)
The PDF uses a TrueType font so Unicode and embedding work. Search order: `fonts/body-regular.ttf` + `fonts/body-bold.ttf`, then Times New Roman (Windows/macOS), Liberation Serif, DejaVu Serif. For Hindi/Sanskrit put a Devanagari font at `fonts/devanagari.ttf` (e.g. Noto Sans Devanagari, free). Without a TrueType font, ReportLab falls back to built-in Times and the app warns you.

## Files
- `ui.py` Streamlit interface (6 workspaces). `main.py` schemas, prompts, Gemini/Groq calls, LangGraph graph, job API. `paper.py` arrangement, ReportLab PDF, PDF checks.
- `prompts/*.json` common rules + 10 subject prompts. Edit them freely; no Python change needed.
- `uploads/ extracted/ assets/ output/ temp/` created on first run. Originals are never modified. Each rescan creates `extracted/<job>_vN.json` and `assets/<job>/vN/`.
- `smoke_test.py` offline workflow test with a fake model (no API key). `sample_extraction.json` shows the schema (hand-written sample, not real output).

## Workflow
upload → preprocessing → text and diagram extraction (parallel) → merge → validation → arrangement → preview → **human review (graph interrupt)** → approve → final PDF. Edit resumes at arrangement (no OCR re-run). Reject resumes at preprocessing with your rescan instructions. Zero-question results are retried up to 2 times, then sent to review. Page refresh keeps your place via the `?job=` URL parameter.

## Known limitations (read before relying on it)
- Not yet run against the real Gemini API in the environment where this was written; the offline smoke test uses a fake model. Extraction accuracy on real handwriting is untested: always review uncertain items.
- ReportLab does not shape complex scripts: Devanagari matras/conjuncts may be mispositioned in the PDF. Check Hindi/Sanskrit output visually.
- Math is kept as Unicode text (², √, ≤). No LaTeX rendering.
- Diagrams are always the original image crops (no vector redraw).
- Google Cloud Vision (optional in the spec) is not implemented. DOCX/TXT input gives text only (images inside DOCX are ignored).
- Diagram linking uses the model's question number, else position; heuristic links are flagged for review.
- PDF page preview and size/overflow checks need PyMuPDF (in requirements).
