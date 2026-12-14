"""End-to-end positive, deterministic-reproducibility, and negative control self-test for graphical-abstract-studio."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from ga_builder import build_graphical_abstract
from provenance_audit import validate_result_contract, verify_evidence_map
from render_export import export_svg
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

    plan = json.loads((examples / "ga_example.json").read_text(encoding="utf-8-sig"))
    svg1 = out_dir / "ga_demo.svg"
    svg2 = out_dir / "ga_demo_repeat.svg"
    r1, prov1 = build_graphical_abstract(plan)
    r2, _ = build_graphical_abstract(plan)
    ET.ElementTree(r1).write(svg1, encoding="utf-8", xml_declaration=True)
    ET.ElementTree(r2).write(svg2, encoding="utf-8", xml_declaration=True)

    # Deterministic reproducibility check (byte-identical SVG across repeated runs!)
    h1 = hashlib.sha256(svg1.read_bytes()).hexdigest()
    h2 = hashlib.sha256(svg2.read_bytes()).hexdigest()
    assert h1 == h2, "Graphical abstract output is not deterministic across repeated runs"

    exp = export_svg(svg1, width_mm=175.0, dpi=300)
    qa = run_qa(svg1, required_labels=["94.2%", "3.4×", "Z-Scheme Engineering"], expected_width_mm=175.0, expected_dpi=300)
    assert qa["status"] == "pass", f"GA visual QA failed: {qa}"
    summary["positive_tests"]["graphical_abstract"] = {
        "deterministic_sha256_match": True,
        "renderer": exp["renderer"],
        "pdf_mm": [exp["width_mm"], exp["height_mm"]],
        "png_pixels": exp["png_pixels"],
        "qa_status": qa["status"],
        "stages": len(prov1["stages"]),
        "kpis": len(prov1["kpis"]),
    }

    # Surgical edit + diff
    edited = out_dir / "ga_edited.svg"
    tree = parse_svg(svg1)
    apply_patch(
        tree,
        {
            "preserve_ids": ["stage-problem", "ga-minichart-removal"],
            "changes": [{"id": "kpi-val-results-1", "field": "text", "before": "94.2%", "after": "94.2% (±0.8%)"}],
        },
        allow_geometry=False,
    )
    tree.write(str(edited), encoding="UTF-8", xml_declaration=True)
    ed_exp = export_svg(edited, width_mm=175.0, dpi=200)
    orig_exp = export_svg(svg1, pdf_path=out_dir / "orig_cmp.pdf", png_path=out_dir / "orig_cmp.png", width_mm=175.0, dpi=200)
    diff_rec = generate_visual_diff(Path(orig_exp["png"]), Path(ed_exp["png"]), out_dir / "ga_diff.png")
    assert diff_rec["changed_pixels"] > 0
    summary["positive_tests"]["svg_edit"] = {"diff_changed_pixels": diff_rec["changed_pixels"]}

    # Provenance & contract
    ev = verify_evidence_map({"E1": {"file": "source_ga_example.txt", "locator": {"lines": [4, 4]}, "quote": "94.2% removal in 60 min"}}, examples, strict=True)
    res_json = out_dir / "result.json"
    res_json.write_text(
        json.dumps(
            {
                "case_id": "demo-ga-001",
                "status": "completed",
                "artifacts": {"svg": "ga_demo.svg", "pdf": "ga_demo.pdf", "png": "ga_demo.png"},
                "sources": list(ev["evidence"].values()),
                "uncertainties": [],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    summary["positive_tests"]["contract"] = validate_result_contract(examples / "case_example.json", res_json, ["ga_demo.svg", "ga_demo.pdf", "ga_demo.png"])

    # 5 Negative Controls
    bad_stage = json.loads((examples / "ga_example.json").read_text(encoding="utf-8-sig"))
    bad_stage["stages"][0]["source"] = ""
    summary["negative_controls"].append(_assert_raises(lambda: build_graphical_abstract(bad_stage), "missing_stage_source"))

    bad_kpi = json.loads((examples / "ga_example.json").read_text(encoding="utf-8-sig"))
    bad_kpi["stages"][2]["kpis"][0]["source"] = ""
    summary["negative_controls"].append(_assert_raises(lambda: build_graphical_abstract(bad_kpi), "missing_kpi_source"))

    summary["negative_controls"].append(_assert_raises(lambda: verify_evidence_map({"B": {"file": "source_ga_example.txt", "locator": {"lines": [4, 4]}, "quote": "FAKE_999"}}, examples, strict=True), "strict_broken_quote"))
    summary["negative_controls"].append(_assert_raises(lambda: apply_patch(parse_svg(svg1), {"changes": [{"id": "kpi-val-results-1", "field": "text", "before": "WRONG", "after": "X"}]}), "svg_edit_wrong_precondition"))

    bad_res = out_dir / "bad_res.json"
    bad_res.write_text(json.dumps({"case_id": "wrong", "status": "completed"}), encoding="utf-8")
    summary["negative_controls"].append(_assert_raises(lambda: validate_result_contract(examples / "case_example.json", bad_res, ["ga_demo.svg"]), "invalid_case_id"))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out_dir", type=Path, nargs="?", default=Path("./selftest_ga"))
    args = ap.parse_args()
    print(json.dumps(run_all(args.out_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
