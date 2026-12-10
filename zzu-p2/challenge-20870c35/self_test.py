"""End-to-end positive and negative control self-test for academic-talk-organizer-studio."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches

from deck_adapter import build_deck
from ppt_qa import audit_deck
from ppt_render import render_deck
from provenance_audit import validate_result_contract, verify_evidence_map
from talk_planner import audit_talk_plan, export_talk_artifacts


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

    tpl = out_dir / "template_16x9.pptx"
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    prs.save(tpl)

    src_txt = out_dir / "source_talk_example.txt"
    src_txt.write_text((examples / "source_talk_example.txt").read_text(encoding="utf-8"), encoding="utf-8")

    plan = {
        "case_id": "demo-talk-org-001",
        "title": "Dual-Salt Electrolyte for Dendrite-Free Lithium-Metal Batteries",
        "goal": "5-minute thesis committee defense of core SEI mechanism and cycling stability",
        "audience": "committee",
        "max_seconds": 300,
        "base": tpl.name,
        "slide_count": 5,
        "footer_text": "Committee Defense Talk · 5-Min Calibrated Blueprint",
        "slide_numbers": True,
        "skip_cover_footer": True,
        "speaker_sheet": True,
        "evidence": {
            "E1": {"file": src_txt.name, "locator": {"lines": [2, 2]}, "quote": "below 70% within 80 cycles"},
            "E2": {"file": src_txt.name, "locator": {"lines": [3, 3]}, "quote": "LiFSI + LiDFOB, 1.2 M"},
            "E3": {"file": src_txt.name, "locator": {"lines": [4, 4]}, "quote": "91.4% capacity after 300 cycles"},
            "E4": {"file": src_txt.name, "locator": {"lines": [5, 5]}, "quote": "Nyquist spectra across -20 C to 60 C"},
            "E5": {"file": src_txt.name, "locator": {"lines": [6, 6]}, "quote": "gas evolution requires long-term pouch-cell testing"},
        },
        "selection_log": [
            {"decision": "kept", "item": "Dual-salt SEI composition & 300-cycle 91.4% vs 64.2% control", "rationale": "Directly answers committee rigor on mechanism and controlled cycling evidence", "source": "E2, E3"},
            {"decision": "deferred_to_backup", "item": "Full temperature Nyquist impedance spectra (Fig. S3)", "rationale": "Preserves 5-min pacing while ready for electrochemistry Q&A", "source": "E4"},
            {"decision": "omitted", "item": "12-step routine solvent purification protocol", "rationale": "Standard lab procedure; out of scope for 5-min defense", "source": "E4"},
        ],
        "qa_bank": [
            {"category": "mechanism", "question": "How do you confirm LiF/B-O SEI formation?", "answer": "Confirmed by XPS depth profiling (Fig. 1).", "slide_ref": "Slide 2", "source": "E2"},
            {"category": "data_stats", "question": "How many independent cells were cycled?", "answer": "n=4 independent full cells with p < 0.001 vs carbonate control.", "slide_ref": "Slide 3", "source": "E3"},
            {"category": "baseline_control", "question": "What was the baseline control retention?", "answer": "Carbonate control dropped to 64.2% at 300 cycles (below 70% by 80 cycles).", "slide_ref": "Slide 3", "source": "E1, E3"},
            {"category": "limitations", "question": "What happens during high-temperature storage?", "answer": "Gas evolution above 60 C requires dedicated pouch-cell validation.", "slide_ref": "Slide 4 & Backup Slide 5", "source": "E5"},
        ],
        "pages": [
            {"role": "title", "layout": [0, 0], "claim": "Dual-salt SEI enables 300-cycle dendrite-free Li-metal full cells", "evidence_strength": "context", "sources": ["E1", "E3"], "seconds": 30, "fields": [{"idx": 0, "paragraphs": ["Dual-Salt Electrolyte for Li-Metal Batteries"]}, {"idx": 1, "paragraphs": ["5-Min Committee Defense · Synthetic Demo"]}], "notes": "Good afternoon committee members. In five minutes I will present how a dual-salt SEI resolves rapid lithium dendrite failure."},
            {"role": "method", "layout": [0, 1], "claim": "1.2 M LiFSI + LiDFOB builds an inorganic LiF/B-O SEI layer (Fig. 1)", "evidence_strength": "supporting", "sources": ["E1", "E2"], "seconds": 80, "fields": [{"idx": 0, "paragraphs": ["Bottleneck & Dual-Salt SEI Strategy"]}, {"idx": 1, "paragraphs": ["Bottleneck: carbonate cells drop below 70% within 80 cycles", "Design: 1.2 M LiFSI + LiDFOB forms inorganic-rich LiF/B-O SEI", "Verification: XPS confirms uniform interfacial chemistry (Fig. 1)"]}], "notes": "Rather than spending time on generic battery history, notice the sharp failure point at 80 cycles. Adding LiDFOB alongside LiFSI tunes the solvation shell so an inorganic LiF and boron-oxygen rich interphase forms early."},
            {"role": "results", "layout": [0, 5], "claim": "Full cells retain 91.4% at 300 cycles vs 64.2% control (n=4, p<0.001)", "evidence_strength": "direct_empirical", "sources": ["E3"], "seconds": 110, "fields": [{"idx": 0, "paragraphs": ["Controlled Full-Cell Cycling Results (Fig. 2 & Table 1)"]}, {"box_ratio": [0.06, 0.24, 0.88, 0.36], "table": [["Electrolyte", "300-Cycle Retention (1C)", "Replicates", "Significance"], ["Carbonate Control", "64.2%", "n = 4", "Baseline"], ["1.2 M LiFSI + LiDFOB", "91.4%", "n = 4", "p < 0.001"]]}, {"box_ratio": [0.06, 0.65, 0.88, 0.20], "paragraphs": ["+27.2 percentage-point retention gain across 300 cycles at 1C rate"]}], "notes": "Here is our primary empirical evidence across four replicate full cells. Against the matched carbonate baseline at 64.2 percent, the dual-salt system holds 91.4 percent capacity at 300 cycles with p below 0.001."},
            {"role": "conclusion", "layout": [0, 1], "claim": "Proven 300-cycle stability; >60 C gas evolution remains open", "evidence_strength": "limitation", "sources": ["E3", "E5"], "seconds": 60, "fields": [{"idx": 0, "paragraphs": ["Conclusions & Honest Limitations"]}, {"idx": 1, "paragraphs": ["Contribution: inorganic LiF/B-O SEI delivers 91.4% 300-cycle retention", "Limitation: >60 C storage gassing requires pouch-cell validation", "Backup Slide 5 holds full -20 C to 60 C Nyquist impedance details"]}], "notes": "To summarize for the committee, the interfacial mechanism clearly extends cycling life, while elevated-temperature gassing in pouch cells is our explicit next validation step. Thank you."},
            {"role": "backup", "layout": [0, 1], "claim": "Backup: Wide-temperature Nyquist impedance (-20 C to 60 C, Fig. S3)", "evidence_strength": "supporting", "sources": ["E4"], "seconds": 0, "fields": [{"idx": 0, "paragraphs": ["Backup Slide: Temperature-Dependent Impedance (Fig. S3)"]}, {"idx": 1, "paragraphs": ["Deferred from main 5-min talk to protect pacing", "Covers -20 C to 60 C Nyquist spectra for Q&A electrochemistry follow-ups"]}], "notes": "Backup reference if committee asks about low- or high-temperature interfacial resistance."},
        ],
    }

    t_audit = audit_talk_plan(plan)
    assert t_audit["status"] == "pass", f"Talk planner audit failed: {t_audit}"
    exported_docs = export_talk_artifacts(plan, t_audit, out_dir)

    pptx_path = out_dir / "talk_deck.pptx"
    build_deck(plan, out_dir, pptx_path)
    rend = render_deck(pptx_path, out_dir / "render_talk", dpi=130)
    qa = audit_deck(pptx_path, template_path=tpl, pdf_path=Path(rend["pdf"]) if rend.get("pdf") else None, png_dir=out_dir / "render_talk", expected_slides=5)
    assert qa["status"] == "pass", f"Talk PPT QA failed: {qa}"

    summary["positive_tests"]["talk_organization"] = {
        "talk_audit_status": t_audit["status"],
        "main_plus_backup": [t_audit["main_slide_count"], t_audit["backup_slide_count"]],
        "planned_seconds": t_audit["planned_seconds"],
        "qa_categories": t_audit["qa_categories_covered"],
        "render_status": rend["preview_status"],
        "ppt_qa_status": qa["status"],
        "docs": list(exported_docs.keys()),
    }

    ev = verify_evidence_map(plan["evidence"], out_dir, strict=True)
    res_json = out_dir / "result.json"
    res_json.write_text(json.dumps({"case_id": "demo-talk-org-001", "status": "completed", "slide_count": 5, "artifacts": {"pptx": pptx_path.name}, "sources": list(ev["evidence"].values()), "uncertainties": ["High-temperature >60 C gassing requires pouch-cell validation"]}, indent=2), encoding="utf-8")
    summary["positive_tests"]["contract"] = validate_result_contract(examples / "case_example.json", res_json, [pptx_path.name])

    # 5 Negative Controls
    over_budget = json.loads(json.dumps(plan))
    over_budget["max_seconds"] = 120
    assert audit_talk_plan(over_budget)["status"] == "fail"
    summary["negative_controls"].append("PASS (time_budget_overrun): caught 280s exceeding 120s budget")

    heavy_bg = json.loads(json.dumps(plan))
    heavy_bg["pages"][0]["seconds"] = 150
    heavy_bg["max_seconds"] = 450
    assert any("Background/title takes" in w for w in audit_talk_plan(heavy_bg)["warnings"])
    summary["negative_controls"].append("PASS (audience_pacing_mismatch): caught excessive background ratio for committee audience")

    overlong_notes = json.loads(json.dumps(plan))
    overlong_notes["pages"][0]["notes"] = " ".join(["explanation"] * 220)
    assert any("significantly exceed allocated" in w for w in audit_talk_plan(overlong_notes)["warnings"])
    summary["negative_controls"].append("PASS (notes_speaking_rate_overrun): caught ~98s notes stuffed into 30s slide")

    no_src_qa = json.loads(json.dumps(plan))
    no_src_qa["qa_bank"][0]["source"] = ""
    assert audit_talk_plan(no_src_qa)["status"] == "fail"
    summary["negative_controls"].append("PASS (unsourced_qa_item): caught Q&A defense answer missing source locator")

    bad_res = out_dir / "bad_res.json"
    bad_res.write_text(json.dumps({"case_id": "wrong", "status": "completed"}), encoding="utf-8")
    summary["negative_controls"].append(_assert_raises(lambda: validate_result_contract(examples / "case_example.json", bad_res, [pptx_path.name]), "invalid_case_id"))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out_dir", type=Path, nargs="?", default=Path("./selftest_talk_org"))
    args = ap.parse_args()
    print(json.dumps(run_all(args.out_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
