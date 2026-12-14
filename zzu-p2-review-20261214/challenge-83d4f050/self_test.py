"""End-to-end positive and negative control self-test for bio-pathway-studio."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from bio_qa import run_bio_qa
from font_utils import discover_fonts
from pathway_builder import build_pathway
from provenance_audit import validate_result_contract, verify_evidence_map
from render_export import export_svg
from source_inspector import inspect_directory
from svg_editor import apply_patch, generate_visual_diff, parse_svg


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

    fonts = discover_fonts()
    inv = inspect_directory(examples)
    summary["positive_tests"]["setup"] = {"font_method": fonts["method"], "example_files": len(inv["files"])}

    # 1. Build full SBGN biological signaling pathway + export + 12-gate bio QA
    plan = json.loads((examples / "pathway_example.json").read_text(encoding="utf-8-sig"))
    svg_path = out_dir / "pathway_demo.svg"
    svg_root, prov = build_pathway(plan)
    ET.ElementTree(svg_root).write(svg_path, encoding="utf-8", xml_declaration=True)
    svg_path.with_suffix(".sources.json").write_text(json.dumps(prov, ensure_ascii=False, indent=2), encoding="utf-8")

    exp = export_svg(svg_path, width_mm=175.0, dpi=300)
    qa = run_bio_qa(
        svg_path,
        sources_json=svg_path.with_suffix(".sources.json"),
        required_labels=["EGFR", "PI3K", "AKT1", "MYC", "Gefitinib", "Expression log2FC"],
        expected_width_mm=175.0,
    )
    assert qa["status"] != "fail", f"Bio pathway QA failed: {qa}"
    summary["positive_tests"]["bio_pathway"] = {
        "renderer": exp["renderer"],
        "pdf_mm": [exp["width_mm"], exp["height_mm"]],
        "png_pixels": exp["png_pixels"],
        "qa_status": qa["status"],
        "warnings": qa["warnings"],
        "entities": len(prov["entities"]),
        "interactions": len(prov["interactions"]),
    }

    # 2. Surgical source-preserving edit + visual diff
    edited_svg = out_dir / "pathway_edited.svg"
    tree = parse_svg(svg_path)
    edit_rec = apply_patch(
        tree,
        {
            "preserve_ids": ["entity-EGFR", "entity-PI3K"],
            "changes": [
                {"id": "label-MYC_gene-1", "field": "text", "before": "MYC", "after": "MYC / CCND1"},
                {"id": "pathway-title", "field": "fill", "before": "#0F2438", "after": "#004B7C"},
            ],
        },
        allow_geometry=False,
    )
    tree.write(str(edited_svg), encoding="UTF-8", xml_declaration=True)
    edit_exp = export_svg(edited_svg, width_mm=175.0, dpi=300)
    diff_rec = generate_visual_diff(Path(exp["png"]), Path(edit_exp["png"]), out_dir / "pathway_diff.png")
    assert diff_rec["changed_pixels"] > 0
    summary["positive_tests"]["svg_edit"] = {
        "preserved_anchors": edit_rec["verified_preserved_ids"],
        "diff_changed_pixels": diff_rec["changed_pixels"],
    }

    # 3. Provenance & contract verification
    ev_map = {
        "E1": {"file": "source_bio_example.txt", "locator": {"lines": [2, 2]}, "quote": "Gefitinib inhibits EGFR"},
        "E2": {"file": "source_bio_example.txt", "locator": {"lines": [4, 4]}, "quote": "log2FC = +1.8"},
    }
    ev_res = verify_evidence_map(ev_map, examples, strict=True)
    assert not ev_res["warnings"]

    res_json = out_dir / "result.json"
    res_json.write_text(
        json.dumps(
            {
                "case_id": "demo-bio-pathway-001",
                "status": "completed",
                "artifacts": {"svg": "pathway_demo.svg", "pdf": "pathway_demo.pdf", "png": "pathway_demo.png"},
                "sources": list(ev_res["evidence"].values()),
                "uncertainties": ["Putative AKT1 -> NF-kB crosstalk marked indirect/uncertain"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    ct_res = validate_result_contract(examples / "case_example.json", res_json, ["pathway_demo.svg", "pathway_demo.pdf", "pathway_demo.png"])
    summary["positive_tests"]["provenance_and_contract"] = ct_res

    # 4. Negative controls (5 failure modes)
    # 4a. Misplaced transmembrane receptor (placed deep in cytoplasm away from plasma membrane)
    bad_comp_plan = json.loads((examples / "pathway_example.json").read_text(encoding="utf-8-sig"))
    bad_comp_plan["entities"][2]["box"] = [435, 310, 100, 60]
    _, bad_prov = build_pathway(bad_comp_plan)
    assert any("straddle plasma membrane" in w for w in bad_prov["warnings"]), "Failed to catch misplaced receptor"
    summary["negative_controls"].append("PASS (misplaced_receptor_compartment): caught receptor not straddling plasma membrane")

    # 4b. Missing entity source locator
    bad_src_plan = json.loads((examples / "pathway_example.json").read_text(encoding="utf-8-sig"))
    bad_src_plan["entities"][0]["source"] = ""
    summary["negative_controls"].append(_assert_raises(lambda: build_pathway(bad_src_plan), "missing_entity_source"))

    # 4c. Strict broken quote
    summary["negative_controls"].append(
        _assert_raises(
            lambda: verify_evidence_map({"BAD": {"file": "source_bio_example.txt", "locator": {"lines": [2, 2]}, "quote": "FAKE_GENE_XYZ"}}, examples, strict=True),
            "strict_broken_quote",
        )
    )

    # 4d. Wrong SVG edit precondition
    summary["negative_controls"].append(
        _assert_raises(
            lambda: apply_patch(parse_svg(svg_path), {"changes": [{"id": "label-MYC_gene-1", "field": "text", "before": "WRONG", "after": "X"}]}),
            "svg_edit_wrong_precondition",
        )
    )

    # 4e. Wrong case_id in result.json
    bad_res = out_dir / "bad_result.json"
    bad_res.write_text(json.dumps({"case_id": "wrong-id", "status": "completed"}), encoding="utf-8")
    summary["negative_controls"].append(
        _assert_raises(
            lambda: validate_result_contract(examples / "case_example.json", bad_res, ["pathway_demo.svg"]),
            "invalid_case_id_contract",
        )
    )

    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out_dir", type=Path, nargs="?", default=Path("./selftest_bio"))
    args = ap.parse_args()
    print(json.dumps(run_all(args.out_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
