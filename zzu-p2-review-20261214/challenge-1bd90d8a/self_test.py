"""End-to-end positive and negative control self-test for source-value-chart-studio."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from chart_engine import build_chart
from chart_qa import verify_chart
from provenance_audit import validate_result_contract
from render_export import export_svg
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

    # 1. Multi-panel Nature-style figure (grouped bar + CJK + bracket, boxplot + points, annotated heatmap)
    prov = build_chart(examples / "bar_data.csv", examples / "multipanel_config.json", out_dir)
    svg_path = out_dir / "multipanel_demo.svg"
    qa = verify_chart(
        out_dir / "multipanel_demo-sources.json",
        examples,
        svg_path,
        required_labels=["Wildtype", "Knockout", "log2FC", "EGFR"],
        expected_width_mm=183.0,
        expected_dpi=300,
    )
    assert qa["status"] == "pass", f"Multi-panel chart QA failed: {qa}"
    summary["positive_tests"]["multipanel_chart"] = {
        "panels": len(prov["panels"]),
        "verified_marks": qa["verified_marks"],
        "editable_text_nodes": qa["editable_text_nodes"],
        "pdf_mm": qa["pdf_mm"],
        "png_pixels": qa["png_pixels"],
        "qa_status": qa["status"],
    }

    # 2. Surgical SVG style edit + untouched anchor check + Before/After/Diff strip
    # Pick a deterministic bar element id from panel a
    tree = parse_svg(svg_path)
    edited_svg = out_dir / "multipanel_edited.svg"
    # Verify a-row-2 exists and edit opacity on a-row-6 while preserving a-row-2
    apply_patch(
        tree,
        {
            "preserve_ids": ["a-row-2"],
            "changes": [{"id": "a-row-6", "field": "opacity", "before": None, "after": "0.65"}],
        },
        allow_geometry=False,
    )
    tree.write(str(edited_svg), encoding="UTF-8", xml_declaration=True)
    edit_exp = export_svg(edited_svg, width_mm=183.0, dpi=200)
    orig_exp = export_svg(svg_path, pdf_path=out_dir / "orig_cmp.pdf", png_path=out_dir / "orig_cmp.png", width_mm=183.0, dpi=200)
    diff_rec = generate_visual_diff(Path(orig_exp["png"]), Path(edit_exp["png"]), out_dir / "chart_diff.png")
    assert diff_rec["changed_pixels"] > 0
    summary["positive_tests"]["surgical_svg_edit"] = {"diff_changed_pixels": diff_rec["changed_pixels"], "preserved": ["a-row-2"]}

    # 3. Contract verification
    res_json = out_dir / "result.json"
    res_json.write_text(
        json.dumps(
            {
                "case_id": "demo-source-chart-001",
                "status": "completed",
                "artifacts": {"svg": "multipanel_demo.svg", "pdf": "multipanel_demo.pdf", "png": "multipanel_demo.png"},
                "sources": [{"dataset": p["dataset"], "sha256": p["sha256"]} for p in prov["panels"]],
                "uncertainties": [],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    summary["positive_tests"]["contract"] = validate_result_contract(
        examples / "case_example.json",
        res_json,
        ["multipanel_demo.svg", "multipanel_demo.pdf", "multipanel_demo.png"],
    )

    # 4. Five Negative Controls
    # 4a. Missing error_definition when plotting error bars
    bad_err_cfg = out_dir / "bad_err.json"
    bad_err_cfg.write_text(json.dumps({"kind": "bar", "x": "Group", "y": "Mean", "series": "Series", "error": "SD", "xlabel": "X", "ylabel": "Y"}), encoding="utf-8")
    summary["negative_controls"].append(_assert_raises(lambda: build_chart(examples / "bar_data.csv", bad_err_cfg, out_dir / "neg1"), "missing_error_definition"))

    # 4b. Truncated zero baseline on bar chart
    bad_ylim_cfg = out_dir / "bad_ylim.json"
    bad_ylim_cfg.write_text(json.dumps({"kind": "bar", "x": "Group", "y": "Mean", "series": "Series", "ylim": [20, 110], "xlabel": "X", "ylabel": "Y"}), encoding="utf-8")
    summary["negative_controls"].append(_assert_raises(lambda: build_chart(examples / "bar_data.csv", bad_ylim_cfg, out_dir / "neg2"), "truncated_bar_baseline"))

    # 4c. Uncached Excel formula cell must be refused (never plotted as 0)
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(["Group", "Mean"])
    ws.append(["Ctrl", "=AVERAGE(10,20)"])
    xlsx_path = out_dir / "uncached_formula.xlsx"
    wb.save(xlsx_path)
    xlsx_cfg = out_dir / "xlsx_cfg.json"
    xlsx_cfg.write_text(json.dumps({"kind": "bar", "sheet": "Data", "x": "Group", "y": "Mean", "xlabel": "G", "ylabel": "M"}), encoding="utf-8")
    summary["negative_controls"].append(_assert_raises(lambda: build_chart(xlsx_path, xlsx_cfg, out_dir / "neg3"), "uncached_excel_formula"))

    # 4d. Tampered y value in provenance JSON caught by chart_qa
    tampered = json.loads((out_dir / "multipanel_demo-sources.json").read_text(encoding="utf-8"))
    tampered["marks"][0]["y"] = 9999.0
    tamp_path = out_dir / "tampered-sources.json"
    tamp_path.write_text(json.dumps(tampered), encoding="utf-8")
    qa_tamp = verify_chart(tamp_path, examples, svg_path)
    assert qa_tamp["status"] == "fail" and any("Plotted y mismatch" in e for e in qa_tamp["errors"])
    summary["negative_controls"].append("PASS (tampered_data_value): caught plotted y mismatch against raw CSV")

    # 4e. Wrong case_id in result.json
    bad_res = out_dir / "bad_res.json"
    bad_res.write_text(json.dumps({"case_id": "wrong-id", "status": "completed"}), encoding="utf-8")
    summary["negative_controls"].append(_assert_raises(lambda: validate_result_contract(examples / "case_example.json", bad_res, ["multipanel_demo.svg"]), "invalid_case_id"))

    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out_dir", type=Path, nargs="?", default=Path("./selftest_chart"))
    args = ap.parse_args()
    print(json.dumps(run_all(args.out_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
