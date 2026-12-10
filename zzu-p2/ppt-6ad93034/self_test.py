"""End-to-end positive and negative control self-test for academic-ppt-gen-edit-studio."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Inches, Pt

from deck_adapter import build_deck
from deck_diff import diff_decks, make_slide_diff_png
from ppt_qa import audit_deck
from ppt_render import render_deck
from provenance_audit import validate_result_contract


def _assert_raises(fn, label: str) -> str:
    try:
        fn()
    except Exception as exc:
        return f"PASS ({label}): caught {type(exc).__name__}: {exc}"
    raise AssertionError(f"Negative control did not raise: {label}")


def run_all(out_dir: Path) -> dict:
    root = Path(__file__).resolve().parent
    examples = root / "examples"
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict = {"positive_tests": {}, "negative_controls": []}

    # Build synthetic 16:9 template and real data figure inside out_dir
    tpl = out_dir / "template_16x9.pptx"
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    prs.save(tpl)

    fig_png = out_dir / "real_benchmark.png"
    im = Image.new("RGB", (720, 420), (252, 253, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([8, 8, 712, 412], outline=(190, 205, 220), width=2)
    d.text((24, 18), "Accuracy (%) from source_data_example.csv", fill=(20, 35, 50))
    d.rectangle([120, 120, 260, 360], fill=(120, 145, 170))
    d.text((135, 368), "Baseline: 81.4%", fill=(20, 35, 50))
    d.rectangle([400, 80, 540, 360], fill=(0, 114, 178))
    d.text((415, 368), "Proposed: 92.8%", fill=(20, 35, 50))
    im.save(fig_png)

    # 1. Generate v1 4-slide academic deck
    v1_plan = {
        "case_id": "demo-ppt-gen-edit-001",
        "title": "Low-Latency Edge Inference (Synthetic Demo)",
        "base": tpl.name,
        "slide_count": 4,
        "footer_text": "Synthetic Academic Talk · Versioned Iteration Demo",
        "slide_numbers": True,
        "skip_cover_footer": True,
        "speaker_sheet": True,
        "pages": [
            {"role": "title", "layout": [0, 0], "claim": "Cover slide", "sources": ["source_data_example.csv:L1-L3"], "seconds": 30, "fields": [{"idx": 0, "paragraphs": ["Low-Latency Edge Inference"]}, {"idx": 1, "paragraphs": ["v1 Draft — Academic Generation & Editing Demo"]}], "notes": "Open with problem context."},
            {"role": "method", "layout": [0, 1], "claim": "Method summary preserving exact 92.8% and 19.5 ms metrics", "sources": ["source_data_example.csv:L2-L3"], "seconds": 60, "fields": [{"idx": 0, "paragraphs": ["Core Approach & Gains"]}, {"idx": 1, "paragraphs": ["Structured pruning lowers latency from 42.0 ms to 19.5 ms", "Accuracy rises from 81.4% to 92.8% on edge benchmark"]}], "notes": "Explain pruning schedule and calibration."},
            {"role": "results", "layout": [0, 5], "claim": "Real figure & table from CSV", "sources": ["source_data_example.csv:L1-L3"], "seconds": 90, "fields": [{"idx": 0, "paragraphs": ["Quantitative Results"]}, {"box_ratio": [0.06, 0.22, 0.48, 0.62], "image": fig_png.name}, {"box_ratio": [0.58, 0.28, 0.36, 0.36], "table": [["Model", "Accuracy", "Latency (ms)"], ["Baseline", "81.4%", "42.0"], ["Proposed", "92.8%", "19.5"]]}], "notes": "Walk through both latency and accuracy gains."},
            {"role": "conclusion", "layout": [0, 1], "claim": "Summary and scope", "sources": ["source_data_example.csv:L3"], "seconds": 40, "fields": [{"idx": 0, "paragraphs": ["Takeaways & Limitations"]}, {"idx": 1, "paragraphs": ["2.15x faster inference (19.5 ms) with 92.8% accuracy", "Limitation: evaluated on single edge GPU architecture"]}], "notes": "Conclude honestly with hardware scope."},
        ],
    }
    v1_pptx = out_dir / "deck_v1.pptx"
    build_deck(v1_plan, out_dir, v1_pptx)

    # 2. v2 Surgical Audience-Compression Edit on Slide 2 ONLY (preserving all exact numbers!)
    s2_shape = next(s for s in Presentation(v1_pptx).slides[1].shapes if s.has_text_frame and "Structured pruning" in s.text)
    v2_plan = {
        "case_id": "demo-ppt-gen-edit-001",
        "base": v1_pptx.name,
        "pages": [
            {
                "page": 2,
                "claim": "Reviewer-concise wording on Slide 2 preserving exact numbers",
                "sources": ["source_data_example.csv:L2-L3"],
                "edits": [{"shape_id": s2_shape.shape_id, "before": "Structured pruning lowers latency from 42.0 ms to 19.5 ms", "after": "Pruning cuts latency: 42.0 ms → 19.5 ms"}],
            }
        ],
    }
    v2_pptx = out_dir / "deck_v2.pptx"
    build_deck(v2_plan, out_dir, v2_pptx)

    rev = diff_decks(v1_pptx, v2_pptx, allowed_pages=[2], allow_numeric_change=False)
    assert rev["status"] == "pass" and rev["unchanged_pages"] == [1, 3, 4], f"Unexpected revision diff: {rev}"

    r1 = render_deck(v1_pptx, out_dir / "render_v1", dpi=130)
    r2 = render_deck(v2_pptx, out_dir / "render_v2", dpi=130)
    qa = audit_deck(v2_pptx, template_path=tpl, pdf_path=Path(r2["pdf"]) if r2.get("pdf") else None, png_dir=out_dir / "render_v2", expected_slides=4)
    assert qa["status"] == "pass", f"v2 QA failed: {qa}"
    diff_px = 0
    if r1.get("slide_pngs") and r2.get("slide_pngs"):
        diff_px = make_slide_diff_png(Path(r1["slide_pngs"][1]), Path(r2["slide_pngs"][1]), out_dir / "slide2_diff.png")["changed_pixels"]

    summary["positive_tests"]["gen_and_versioned_edit"] = {
        "revision_status": rev["status"],
        "unchanged_pages": rev["unchanged_pages"],
        "render_status": r2["preview_status"],
        "qa_status": qa["status"],
        "slide2_diff_px": diff_px,
    }

    # 3. Contract verification
    res_json = out_dir / "result.json"
    res_json.write_text(json.dumps({"case_id": "demo-ppt-gen-edit-001", "status": "completed", "slide_count": 4, "artifacts": {"pptx": v2_pptx.name}, "sources": ["source_data_example.csv"], "uncertainties": []}, indent=2), encoding="utf-8")
    summary["positive_tests"]["contract"] = validate_result_contract(examples / "case_example.json", res_json, [v2_pptx.name])

    # 4. Five Negative Controls
    # 4a. Unauthorized slide modified (allow only page 1 while page 2 changed)
    bad_scope = diff_decks(v1_pptx, v2_pptx, allowed_pages=[1])
    assert bad_scope["status"] == "fail"
    summary["negative_controls"].append("PASS (unauthorized_slide_edit): caught change on slide 2 when only slide 1 allowed")

    # 4b. Unintended numeric tampering detected
    v3_pptx = out_dir / "deck_bad_num.pptx"
    build_deck({"case_id": "demo-ppt-gen-edit-001", "base": v1_pptx.name, "pages": [{"page": 2, "claim": "bad", "sources": ["s"], "edits": [{"shape_id": s2_shape.shape_id, "before": "19.5 ms", "after": "15.0 ms"}]}]}, out_dir, v3_pptx)
    num_diff = diff_decks(v1_pptx, v3_pptx, allowed_pages=[2], allow_numeric_change=False)
    assert num_diff["numeric_warnings"]
    summary["negative_controls"].append("PASS (numeric_drift_guard): caught unintended numeric change 19.5 -> 15.0")

    # 4c. Stretched image
    bad_st = out_dir / "bad_st.pptx"
    bs = Presentation(tpl)
    bs.slides.add_slide(bs.slide_layouts[5]).shapes.add_picture(str(fig_png), Inches(1), Inches(1), width=Inches(9.0), height=Inches(1.5))
    bs.save(bad_st)
    assert audit_deck(bad_st, template_path=tpl)["status"] == "fail"
    summary["negative_controls"].append("PASS (stretched_image): caught >3% image distortion")

    # 4d. Crushed font <9pt
    bad_fn = out_dir / "bad_fn.pptx"
    bf = Presentation(tpl)
    tb = bf.slides.add_slide(bf.slide_layouts[5]).shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(2))
    r = tb.text_frame.paragraphs[0].add_run()
    r.text = "Too tiny text"
    r.font.size = Pt(7.5)
    bf.save(bad_fn)
    assert audit_deck(bad_fn, template_path=tpl)["status"] == "fail"
    summary["negative_controls"].append("PASS (unreadable_font_floor): caught 7.5pt text")

    # 4e. Wrong case_id
    bad_res = out_dir / "bad_res.json"
    bad_res.write_text(json.dumps({"case_id": "wrong", "status": "completed"}), encoding="utf-8")
    summary["negative_controls"].append(_assert_raises(lambda: validate_result_contract(examples / "case_example.json", bad_res, [v2_pptx.name]), "invalid_case_id"))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out_dir", type=Path, nargs="?", default=Path("./selftest_gen_edit"))
    args = ap.parse_args()
    print(json.dumps(run_all(args.out_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
