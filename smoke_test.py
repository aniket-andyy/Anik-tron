"""Offline end-to-end test of the LangGraph workflow with a FAKE vision model.

No API key needed. It exercises: upload -> preprocessing -> parallel extraction -> merge -> validation
-> arrangement -> preview -> interrupt -> edit loop -> reject/rescan loop -> approve -> final PDF.
Run:  python smoke_test.py
(The fake model only tests the plumbing; it says nothing about real extraction accuracy.)
"""
import json, os, tempfile
from pathlib import Path

os.environ["ANIKTRON_CHECKPOINT_DB"] = str(Path(tempfile.mkdtemp()) / "t.sqlite")
from PIL import Image, ImageDraw
import main as m

TEXT = {"document_metadata": {"school_name": "Sample School", "exam_name": "Unit Test", "class": "8",
                              "subject": "Mathematics", "maximum_marks": "10", "duration": "1 hour"},
        "questions": [
            {"original_number": "1", "question_type": "mcq", "text": "The value of 2 + 3 × 4 is", "marks": 1,
             "options": ["(a) 20", "(b) 14", "(c) 24", "(d) 9"], "bounding_box": [50, 50, 150, 900], "confidence": 0.95},
            {"original_number": "2", "question_type": "short", "text": "Find the area of the triangle shown.", "marks": 3,
             "bounding_box": [200, 50, 300, 900], "confidence": 0.9, "has_visual": True},
            {"original_number": "3", "question_type": "long", "text": "Prove that the sum of angles of a triangle is 180°.",
             "marks": 6, "bounding_box": [600, 50, 700, 900], "confidence": 0.5, "needs_review": True,
             "uncertainty_notes": "Word 'Prove' unclear"}]}
VIS = {"visuals": [{"type": "geometry", "bounding_box": [310, 100, 560, 500], "description": "Triangle ABC, base 6 cm, height 4 cm",
                    "labels": ["A", "B", "C"], "measurements": ["6 cm", "4 cm"], "related_question": "2"}]}
calls = {"n": 0}

def fake_vision(prompt, images=None):
    calls["n"] += 1
    if "which school subject" in prompt.lower() or "Allowed ids" in prompt:
        return json.dumps({"subject": "mathematics", "confidence": 0.9})
    return json.dumps(VIS if '"visuals"' in prompt.split("OUTPUT FORMAT")[1][:40] else TEXT)

m.call_vision = fake_vision
tmp = Path(tempfile.mkdtemp())
img = Image.new("RGB", (1000, 1400), "white")
d = ImageDraw.Draw(img); d.text((50, 60), "1. The value of 2 + 3 x 4 is", fill="black")
d.polygon([(100, 500), (500, 500), (300, 330)], outline="black")
img.save(tmp / "page1.jpg")

job = m.new_job_id()
recs = m.save_uploads(job, [("page1.jpg", (tmp / "page1.jpg").read_bytes())])
steps = []
st = m.start_job(job, recs, "auto", {"maximum_marks": 10}, name="smoke", on_step=steps.append)
assert st["status"] == "awaiting_approval", st["status"]
assert {"extraction_node", "visual_extraction_node"} <= set(steps), steps
v = st["values"]
assert v["subject"] == "mathematics" and len(v["extracted_questions"]) == 3
assert v["extracted_questions"][1]["visual_references"] == ["V1-1"]
print("1 extraction OK; warnings:", v["arranged_paper"]["warnings"])

# edit loop: change text + marks, must NOT re-run extraction
n_before = calls["n"]
qs = v["extracted_questions"]; qs[0]["text"] = "The value of 2 + 3 × 4 is:"; qs[2]["needs_review"] = False
st = m.resume_job(job, "edit", {"questions": qs, "paper_config": {"school_name": "Edited School"}})
assert calls["n"] == n_before, "edit must not call the vision model"
assert st["values"]["arranged_paper"]["config"]["school_name"] == "Edited School"
print("2 edit loop OK (no OCR re-run)")

# reject loop: restarts from preprocessing
st = m.resume_job(job, "reject", None, scan_instructions="Page is slightly rotated")
assert st["status"] == "awaiting_approval" and st["values"]["extraction_version"] == 2 and calls["n"] > n_before
print("3 reject/rescan loop OK, version", st["values"]["extraction_version"])

# approve -> PDF (only once)
st = m.resume_job(job, "approve", {})
assert st["status"] == "completed", st["status"]
pdf = Path(st["values"]["final_pdf_path"]); assert pdf.exists() and pdf.read_bytes()[:4] == b"%PDF"
print("4 approve OK ->", pdf.name, st["values"]["pdf_report"])
