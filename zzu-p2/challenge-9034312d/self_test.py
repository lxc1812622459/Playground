"""End-to-end positive and negative control self-test for apparatus-roadmap-studio."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

from diagram_builder import build_diagram
from font_utils import discover_fonts, recommended_font_stack
from provenance_audit import validate_result_contract, verify_evidence_map
from render_export import export_svg
from source_inspector import inspect_directory
from svg_editor import apply_patch, generate_visual_diff, inspect_svg_file, parse_svg
from visual_qa import run_qa


def assert_raises(fn, label: str) -> str:
    try:
        fn()
    except Exception as exc:
        return f"PASS ({label}): caught {type(exc).__name__}: {exc}"
    raise AssertionError(f"Negative control failed to raise: {label}")


def run_all(out_dir: Path) -> dict:
    root = Path(__file__).resolve().parent
    examples = root / "examples"
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict = {"positive_tests": {}, "negative_controls": []}

    # 0. Font discovery & source inspector
    fonts = discover_fonts()
    summary["positive_tests"]["font_discovery"] = {
        "method": fonts["method"],
        "latin": fonts["latin"][:3],
        "cjk": fonts["cjk"][:3],
        "stack_cjk": recommended_font_stack(needs_cjk=True),
    }
    inv = inspect_directory(examples)
    assert len(inv["files"]) >= 4, "Source inspector missed example files"
    summary["positive_tests"]["source_inspector"] = {"files_found": len(inv["files"])}

    # 1. Apparatus creation + export + 10-gate visual QA
    app_plan = json.loads((examples / "apparatus_example.json").read_text(encoding="utf-8-sig"))
    app_svg = out_dir / "apparatus_demo.svg"
    svg_root, app_prov = build_diagram(app_plan)
    ET.ElementTree(svg_root).write(app_svg, encoding="utf-8", xml_declaration=True)
    app_exp = export_svg(app_svg, width_mm=170.0, dpi=300)
    app_qa = run_qa(
        app_svg,
        required_labels=["Feed Tank", "Fixed-Bed Reactor", "350 °C", "Recycle gas"],
        expected_width_mm=170.0,
        expected_dpi=300,
    )
    assert app_qa["status"] != "fail", f"Apparatus QA failed: {app_qa}"
    summary["positive_tests"]["apparatus"] = {
        "renderer": app_exp["renderer"],
        "pdf_mm": [app_exp["width_mm"], app_exp["height_mm"]],
        "png_pixels": app_exp["png_pixels"],
        "qa_status": app_qa["status"],
        "warnings": app_qa["warnings"],
        "elements": len(app_prov["components"]),
        "connections": len(app_prov["connections"]),
    }

    # 2. CJK Technical Roadmap auto-layout + export + 10-gate visual QA
    rm_plan = json.loads((examples / "roadmap_example.json").read_text(encoding="utf-8-sig"))
    rm_svg = out_dir / "roadmap_demo.svg"
    rm_root, rm_prov = build_diagram(rm_plan)
    ET.ElementTree(rm_root).write(rm_svg, encoding="utf-8", xml_declaration=True)
    rm_exp = export_svg(rm_svg, width_mm=180.0, dpi=220)
    rm_qa = run_qa(rm_svg, expected_width_mm=180.0, expected_dpi=220)
    assert rm_qa["status"] != "fail", f"Roadmap QA failed: {rm_qa}"
    summary["positive_tests"]["roadmap"] = {
        "renderer": rm_exp["renderer"],
        "png_pixels": rm_exp["png_pixels"],
        "qa_status": rm_qa["status"],
        "warnings": rm_qa["warnings"],
        "phases": len(rm_prov["zones"]),
        "steps": len(rm_prov["components"]),
    }

    # 3. Surgical source-preserving SVG edit + tspan/CSS test + visual diff
    edit_spec = json.loads((examples / "edit_example.json").read_text(encoding="utf-8-sig"))
    edited_svg = out_dir / "apparatus_edited.svg"
    tree = parse_svg(app_svg)
    edit_rec = apply_patch(tree, edit_spec, allow_geometry=False)
    tree.write(str(edited_svg), encoding="UTF-8", xml_declaration=True)
    edit_exp = export_svg(edited_svg, width_mm=170.0, dpi=300)
    diff_rec = generate_visual_diff(Path(app_exp["png"]), Path(edit_exp["png"]), out_dir / "apparatus_diff.png")
    assert diff_rec["changed_pixels"] > 0, "Visual diff detected zero pixel changes"
    assert inspect_svg_file(edited_svg)["element_count"] > 0

    # Also test nested <tspan> + quoted CSS style patching
    tspan_src = out_dir / "tspan_src.svg"
    tspan_src.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="120" viewBox="0 0 400 120">'
        '<g id="keep-box"><rect x="10" y="10" width="80" height="40" fill="#eee"/></g>'
        '<text id="t1" x="120" y="40" style="font-family: \'DejaVu Sans\', sans-serif; fill: #112233; font-size: 14px">'
        '<tspan x="120" dy="0">Old Line 1</tspan><tspan x="120" dy="18">Old Line 2</tspan></text></svg>',
        encoding="utf-8",
    )
    t_tree = parse_svg(tspan_src)
    apply_patch(
        t_tree,
        {
            "preserve_ids": ["keep-box"],
            "changes": [
                {"id": "t1", "field": "text", "before": "Old Line 1Old Line 2", "after": "New Line 1\nNew Line 2"},
                {"id": "t1", "field": "style:fill", "before": "#112233", "after": "#0072B2"},
            ],
        },
        allow_geometry=False,
    )
    summary["positive_tests"]["svg_edit"] = {
        "preserved_anchors": edit_rec["verified_preserved_ids"],
        "diff_changed_pixels": diff_rec["changed_pixels"],
        "tspan_and_quoted_css": "PASS",
    }

    # 4. Evidence & output_contract verification
    ev_map = {
        "E1": {"file": "source_example.txt", "locator": {"lines": [2, 3]}, "quote": "350 °C and 0.5 MPa"},
        "E2": {"file": "source_example.txt", "locator": {"lines": [6, 6]}, "quote": "recycling unreacted gas"},
    }
    ev_res = verify_evidence_map(ev_map, examples, strict=True)
    assert not ev_res["warnings"]

    res_json = out_dir / "result.json"
    res_json.write_text(
        json.dumps(
            {
                "case_id": "demo-apparatus-001",
                "status": "completed",
                "artifacts": {
                    "svg": "apparatus_demo.svg",
                    "pdf": "apparatus_demo.pdf",
                    "png": "apparatus_demo.png",
                },
                "sources": list(ev_res["evidence"].values()),
                "uncertainties": [],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    ct_res = validate_result_contract(
        examples / "case_example.json",
        res_json,
        ["apparatus_demo.svg", "apparatus_demo.pdf", "apparatus_demo.png"],
    )
    summary["positive_tests"]["provenance_and_contract"] = ct_res

    # 5. Negative controls (5 distinct failure modes must be caught!)
    bad_port_plan = json.loads((examples / "apparatus_example.json").read_text(encoding="utf-8-sig"))
    bad_port_plan["connections"][0]["from"] = "P1.in"  # 'in'-only port used as origin
    summary["negative_controls"].append(
        assert_raises(lambda: build_diagram(bad_port_plan), "reversed_port_direction")
    )

    bad_ev = {"E_BAD": {"file": "source_example.txt", "locator": {"lines": [2, 3]}, "quote": "NON_EXISTENT_VALUE_999"}}
    summary["negative_controls"].append(
        assert_raises(lambda: verify_evidence_map(bad_ev, examples, strict=True), "strict_missing_quote")
    )

    summary["negative_controls"].append(
        assert_raises(
            lambda: apply_patch(
                parse_svg(app_svg),
                {"changes": [{"id": "label-R1-1", "field": "text", "before": "WRONG OLD TEXT", "after": "X"}]},
            ),
            "svg_edit_wrong_precondition",
        )
    )

    bad_res = out_dir / "bad_result.json"
    bad_res.write_text(json.dumps({"case_id": "wrong-id", "status": "completed"}), encoding="utf-8")
    summary["negative_controls"].append(
        assert_raises(
            lambda: validate_result_contract(examples / "case_example.json", bad_res, ["apparatus_demo.svg"]),
            "invalid_case_id_and_contract",
        )
    )

    bad_qa = run_qa(app_svg, required_labels=["MISSING_REQUIRED_LABEL_XYZ"])
    assert bad_qa["status"] == "fail" and bad_qa["errors"], "QA failed to catch missing required label"
    summary["negative_controls"].append("PASS (qa_missing_label): caught missing required label")

    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out_dir", type=Path, nargs="?", default=Path("./selftest_out"))
    args = ap.parse_args()
    result = run_all(args.out_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
