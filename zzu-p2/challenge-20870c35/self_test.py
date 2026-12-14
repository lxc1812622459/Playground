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
    # Size the synthetic template itself for widescreen before using it.
    for index in (0,1,5):
        for ph in prs.slide_layouts[index].placeholders:
            if ph.placeholder_format.idx in (0,1):
                top,height=ph.top,ph.height
                ph.left=Inches(.62)
                ph.top=top
                ph.height=height
                ph.width=Inches(12.09)
    prs.save(tpl)

    src_txt = out_dir / "source_talk_example.txt"
    src_txt.write_text((examples / "source_talk_example.txt").read_text(encoding="utf-8"), encoding="utf-8")

    plan = {
        "case_id": "demo-talk-org-001",
        "title": "Capacity retention in lithium-metal cells",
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
            "E2": {"file": src_txt.name, "locator": {"lines": [3, 3]}, "quote": "LiFSI + LiDFOB, 1.2 M) forms an inorganic-rich LiF/B-O SEI layer verified by XPS"},
            "E3": {"file": src_txt.name, "locator": {"lines": [4, 4]}, "quote": "91.4% capacity after 300 cycles at 1C (n=4 cells, p < 0.001 vs 64.2% carbonate control"},
            "E4": {"file": src_txt.name, "locator": {"lines": [5, 5]}, "quote": "Nyquist spectra across -20 C to 60 C (Fig. S3) and 12-step solvent purification protocol."},
            "E5": {"file": src_txt.name, "locator": {"lines": [6, 6]}, "quote": "High-temperature storage (>60 C) gas evolution requires long-term pouch-cell testing"},
        },
        "selection_log": [
            {"decision": "kept", "item": "Dual-salt SEI composition & 300-cycle 91.4% vs 64.2% control", "rationale": "Directly answers committee rigor on mechanism and controlled cycling evidence", "source": "E2, E3"},
            {"decision": "deferred_to_backup", "item": "Full temperature Nyquist impedance spectra (Fig. S3)", "rationale": "Preserves 5-min pacing while ready for electrochemistry Q&A", "source": "E4"},
            {"decision": "omitted", "item": "12-step routine solvent purification protocol", "rationale": "Standard lab procedure; out of scope for 5-min defense", "source": "E4"},
        ],
        "qa_bank": [
            {"category": "mechanism", "question": "How do you confirm LiF/B-O SEI formation?", "answer": "The authors report XPS evidence (Fig. 1).", "slide_ref": "Slide 2", "source": "E2"},
            {"category": "data_stats", "question": "How many independent cells were cycled?", "answer": "The report gives n=4 cells and p < 0.001 against the carbonate control.", "slide_ref": "Slide 3", "source": "E3"},
            {"category": "baseline_control", "question": "What was the baseline control retention?", "answer": "The carbonate control retained 64.2% at 300 cycles.", "slide_ref": "Slide 3", "source": "E1, E3"},
            {"category": "limitations", "question": "What happens during high-temperature storage?", "answer": "Gas evolution above 60 C requires dedicated pouch-cell validation.", "slide_ref": "Slide 4", "source": "E5"},
        ],
        "pages": [{'role': 'title',
          'layout': [0, 0],
          'claim': 'Full cells retained 91.4% capacity after 300 cycles',
          'evidence_strength': 'context',
          'sources': ['E1', 'E3'],
          'seconds': 30,
          'fields': [{'idx': 0,
                      'paragraphs': ['Dual-Salt Electrolyte for Li-Metal Batteries'],
                      'font_size_pt': 38,
                      'color': '#14354F'},
                     {'idx': 1,
                      'paragraphs': ['5-Min Committee Defense · Synthetic Demo'],
                      'font_size_pt': 20,
                      'color': '#305B73'}],
          'notes': 'I will compare reported capacity retention and identify the storage tests still needed.'},
         {'role': 'method',
          'layout': [0, 1],
          'claim': '1.2 M LiFSI + LiDFOB builds an inorganic LiF/B-O SEI layer (Fig. 1)',
          'evidence_strength': 'supporting',
          'sources': ['E1', 'E2'],
          'seconds': 80,
          'fields': [{'idx': 0, 'paragraphs': ['Why compare the two electrolytes?'], 'font_size_pt': 30, 'color': '#14354F'}],
          'notes': 'The source links dendritic growth to capacity loss. XPS addresses the composition of the surface layer. '
                   'Cycling tests address the separate question of capacity retention.',
          'evidence_rows': [{'source': 'E1',
                             'label': 'Capacity loss',
                             'text': 'The authors report capacity falling below 70% within 80 cycles.',
                             'literals': ['70%', '80 cycles']},
                            {'source': 'E2',
                             'label': 'Dual salts',
                             'text': 'The formulation combines LiFSI + LiDFOB at 1.2 M.',
                             'literals': ['1.2 M']},
                            {'source': 'E2',
                             'label': 'XPS',
                             'text': 'The authors used XPS to identify an inorganic-rich LiF/B-O surface layer.',
                             'literals': []}]},
         {'role': 'results',
          'layout': [0, 5],
          'claim': 'Full cells retain 91.4% at 300 cycles vs 64.2% control (n=4, p<0.001)',
          'evidence_strength': 'direct_empirical',
          'sources': ['E2', 'E3'],
          'changes_from_data':[dict(kind="percentage_points",before=dict(source="E3",literal="64.2%"),after=dict(source="E3",literal="91.4%"))],
          'seconds': 110,
          'fields': [{'idx': 0,
                      'paragraphs': ['Capacity retention rose by 27.2 percentage points'],
                      'font_size_pt': 30,
                      'color': '#14354F'},
                     {'box_ratio': [0.06, 0.24, 0.88, 0.36],
                      'table': [['Electrolyte', '300-Cycle Retention (1C)', 'Replicates', 'Significance'],
                                ['Carbonate Control', '64.2%', 'Not specified', 'Baseline'],
                                ['1.2 M LiFSI + LiDFOB', '91.4%', 'n = 4', 'p < 0.001']],
                      'font_size_pt': 16,
                      'column_ratios': [0.33, 0.3, 0.17, 0.2]},
                     {'box_ratio': [0.06, 0.65, 0.88, 0.2],
                      'paragraphs': ['At 300 cycles and 1C, the difference was 91.4% − 64.2% = 27.2 percentage points.'],
                      'font_size_pt': 19}],
          'notes': 'The report gives n=4 cells without a separate control count. Both retention values refer to 300 cycles at '
                   '1C. The difference is expressed in percentage points.'},
         {'role': 'conclusion',
          'layout': [0, 1],
          'claim': 'Proven 300-cycle stability; >60 C gas evolution remains open',
          'evidence_strength': 'limitation',
          'sources': ['E3', 'E5', 'E4'],
          'seconds': 60,
          'fields': [{'idx': 0,
                      'paragraphs': ['What remains open after the cycling test?'],
                      'font_size_pt': 30,
                      'color': '#14354F'}],
          'notes': 'Cycling and storage answer different questions. The authors still call for long-term pouch-cell tests '
                   'above 60 C.',
          'evidence_rows': [{'source': 'E3',
                             'label': '91.4%',
                             'text': 'Capacity retention after 300 cycles at 1C supports the cycling result.',
                             'literals': ['91.4%', '300 cycles']},
                            {'source': 'E5',
                             'label': '>60 C',
                             'text': 'High-temperature storage still requires long-term gas evolution testing.',
                             'literals': ['>60 C']},
                            {'source': 'E4',
                             'label': 'Impedance',
                             'text': 'The supplementary measurements cover -20 C to 60 C.',
                             'literals': ['-20 C', '60 C']}]},
         {'role': 'backup',
          'layout': [0, 1],
          'claim': 'Backup: Wide-temperature Nyquist impedance (-20 C to 60 C, Fig. S3)',
          'evidence_strength': 'supporting',
          'sources': ['E4'],
          'seconds': 0,
          'fields': [{'idx': 0, 'paragraphs': ['Backup material for the committee'], 'font_size_pt': 30, 'color': '#14354F'}],
          'notes': 'Backup reference if committee asks about low- or high-temperature interfacial resistance.',
          'evidence_rows': [{'source': 'E4',
                             'label': 'Fig. S3',
                             'text': 'The source identifies Nyquist spectra from -20 C to 60 C but supplies no plotted values.',
                             'literals': ['-20 C', '60 C']},
                            {'source': 'E4',
                             'label': 'Purification',
                             'text': 'The summary mentions a 12-step solvent purification protocol.',
                             'literals': ['12-step']}]}],
    }

    t_audit = audit_talk_plan(plan)
    assert t_audit["status"] == "pass", f"Talk planner audit failed: {t_audit}"
    exported_docs = export_talk_artifacts(plan, t_audit, out_dir)

    (out_dir/"example-plan.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf8")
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
