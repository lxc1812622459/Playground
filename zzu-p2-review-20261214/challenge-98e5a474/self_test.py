"""End-to-end positive and negative control self-test for scientific-schematic-studio."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from provenance_audit import validate_result_contract, verify_evidence_map
from render_export import export_svg
from schematic_builder import build_schematic
from svg_editor import apply_patch, generate_visual_diff, parse_svg
from visual_qa import run_qa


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

    # 1. Multi-panel cross-section + inset zoom + calibrated scale bar schematic
    plan = json.loads((examples / "schematic_example.json").read_text(encoding="utf-8-sig"))
    svg_path = out_dir / "schematic_demo.svg"
    svg_root, prov = build_schematic(plan)
    ET.ElementTree(svg_root).write(svg_path, encoding="utf-8", xml_declaration=True)
    exp = export_svg(svg_path, width_mm=175.0, dpi=300)
    qa = run_qa(
        svg_path,
        required_labels=["Perovskite Absorber", "200 nm", "Interfacial Passivation"],
        expected_width_mm=175.0,
        expected_dpi=300,
    )
    assert qa["status"] != "fail", f"Schematic QA failed: {qa}"
    summary["positive_tests"]["schematic"] = {
        "renderer": exp["renderer"],
        "pdf_mm": [exp["width_mm"], exp["height_mm"]],
        "png_pixels": exp["png_pixels"],
        "qa_status": qa["status"],
        "warnings": qa["warnings"],
        "scale_bars": len(prov["scale_bars"]),
    }

    # 2. Surgical source-preserving edit + visual diff
    edited_svg = out_dir / "schematic_edited.svg"
    tree = parse_svg(svg_path)
    apply_patch(
        tree,
        {
            "preserve_ids": ["strata-ag", "node-hv"],
            "changes": [
                {"id": "label-pvk", "field": "text", "before": "Perovskite Absorber", "after": "FAPbI3 Perovskite Absorber"},
                {"id": "schematic-title", "field": "fill", "before": "#0F2438", "after": "#004B7C"},
            ],
        },
        allow_geometry=False,
    )
    tree.write(str(edited_svg), encoding="UTF-8", xml_declaration=True)
    edit_exp = export_svg(edited_svg, width_mm=175.0, dpi=220)
    orig_exp = export_svg(svg_path, pdf_path=out_dir / "orig_cmp.pdf", png_path=out_dir / "orig_cmp.png", width_mm=175.0, dpi=220)
    diff_rec = generate_visual_diff(Path(orig_exp["png"]), Path(edit_exp["png"]), out_dir / "schematic_diff.png")
    assert diff_rec["changed_pixels"] > 0
    summary["positive_tests"]["svg_edit"] = {"diff_changed_pixels": diff_rec["changed_pixels"]}

    # 3. Provenance & contract check
    ev = verify_evidence_map({"E1": {"file": "source_schematic_example.txt", "locator": {"lines": [2, 3]}, "quote": "Perovskite Absorber (450 nm)"}}, examples, strict=True)
    res_json = out_dir / "result.json"
    res_json.write_text(
        json.dumps(
            {
                "case_id": "demo-schematic-001",
                "status": "completed",
                "artifacts": {"svg": "schematic_demo.svg", "pdf": "schematic_demo.pdf", "png": "schematic_demo.png"},
                "sources": list(ev["evidence"].values()),
                "uncertainties": [],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    summary["positive_tests"]["contract"] = validate_result_contract(examples / "case_example.json", res_json, ["schematic_demo.svg", "schematic_demo.pdf", "schematic_demo.png"])

    # 4. Five Negative Controls
    bad_sb = json.loads((examples / "schematic_example.json").read_text(encoding="utf-8-sig"))
    bad_sb["scale_bars"][0]["calibration_note"] = ""
    summary["negative_controls"].append(_assert_raises(lambda: build_schematic(bad_sb), "uncalibrated_scale_bar"))

    bad_node = json.loads((examples / "schematic_example.json").read_text(encoding="utf-8-sig"))
    bad_node["nodes"][0]["source"] = ""
    summary["negative_controls"].append(_assert_raises(lambda: build_schematic(bad_node), "missing_node_source"))

    summary["negative_controls"].append(_assert_raises(lambda: verify_evidence_map({"B": {"file": "source_schematic_example.txt", "locator": {"lines": [2, 2]}, "quote": "FAKE_999"}}, examples, strict=True), "strict_broken_quote"))
    summary["negative_controls"].append(_assert_raises(lambda: apply_patch(parse_svg(svg_path), {"changes": [{"id": "label-pvk", "field": "text", "before": "WRONG", "after": "X"}]}), "svg_edit_wrong_precondition"))

    bad_res = out_dir / "bad_res.json"
    bad_res.write_text(json.dumps({"case_id": "wrong", "status": "completed"}), encoding="utf-8")
    summary["negative_controls"].append(_assert_raises(lambda: validate_result_contract(examples / "case_example.json", bad_res, ["schematic_demo.svg"]), "invalid_case_id"))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out_dir", type=Path, nargs="?", default=Path("./selftest_schematic"))
    args = ap.parse_args()
    print(json.dumps(run_all(args.out_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
