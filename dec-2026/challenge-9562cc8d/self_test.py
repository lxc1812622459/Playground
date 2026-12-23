"""End-to-end self-test for challenge-9562cc8d v3:
1. Synthetic SQLite DB with missingness, exact duplicate, IQR outlier, and multi-scale columns.
2. data_profiler.py -> data_profile.json, cleaning_log.json, chart_selection.md.
3. Multi-panel publication figure exercising box_strip, scatter (OLS+95%CI), hist_kde, pca_biplot, zscore_heatmap, corr_heatmap.
4. viz_deliver.py QA: grayscale, 2x2 accessibility_sheet (Deuteranopia/Protanopia), single_col_89mm preview, PDF font-pt audit, render_review, source consistency check.
5. Direct execution of shipped examples/sample_materials.csv + examples/viz_config_example.json.
6. Contract positive and negative controls via preflight.py.
"""
from __future__ import annotations

import json
import math
import sqlite3
import subprocess
import sys
from pathlib import Path

from data_profiler import build_cleaning_log, inspect_directory, render_chart_selection_md
from preflight import validate_result_contract
from sci_plotter import build_visualization
from viz_deliver import audit_figure


def _build_synthetic_sqlite(db_path: Path) -> None:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("CREATE TABLE experiments (sample_id INTEGER, treatment TEXT, dose_mg REAL, strength_mpa REAL, porosity_pct REAL, density_gcm3 REAL, trace_ppm REAL)")
    rows = []
    sid = 1
    for gi, (grp, base_s, base_p, base_t) in enumerate([
        ("Control", 32.0, 14.0, 12.0),
        ("LowDose", 45.5, 11.2, 155.0),
        ("HighDose", 61.0, 8.1, 610.0),
    ]):
        for k in range(18):
            dose = gi * 10.0 + (k % 5) * 0.8
            strength = round(base_s + 0.55 * dose + math.sin(k) * 2.3, 2)
            porosity = round(base_p - 0.11 * dose + math.cos(k) * 0.85, 2)
            density = round(2.1 + 0.015 * strength - 0.02 * porosity, 3)
            trace = round(base_t + 4.5 * dose + math.sin(k * 1.7) * (base_t * 0.08), 2)
            rows.append((sid, grp, dose, strength, porosity, density, trace))
            sid += 1
    # Inject 1 missing value, 1 exact duplicate row, and 1 extreme IQR outlier
    rows.append((sid, "HighDose", 25.0, None, 7.5, 2.5, 650.0))
    rows.append(rows[0])
    rows.append((sid + 1, "Control", 1.0, 199.5, 15.0, 2.0, 15.0))
    cur.executemany("INSERT INTO experiments VALUES (?,?,?,?,?,?,?)", rows)
    conn.commit()
    conn.close()


def main() -> None:
    skill_dir = Path(__file__).resolve().parent
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("./selftest_viz")
    inp = root / "input"
    out = root / "output"
    work = root / "work"
    ex_out = root / "example_output"
    for d in (inp, out, work, ex_out):
        d.mkdir(parents=True, exist_ok=True)

    db_path = inp / "materials.sqlite"
    _build_synthetic_sqlite(db_path)

    # 1. Profile SQLite + cleaning_log + chart_selection
    prof = inspect_directory(inp, export_dir=work / "tables")
    db_item = next(f for f in prof["files"] if f.get("type") == "sqlite")
    tbl_prof = db_item["tables"][0]
    assert tbl_prof["row_count"] == 57, tbl_prof["row_count"]
    assert tbl_prof["exact_duplicate_rows"] == 1
    assert tbl_prof["multi_order_scale_disparity"] is True
    s_col = next(c for c in tbl_prof["columns"] if c["name"] == "strength_mpa")
    assert s_col["missing"] == 1 and s_col["iqr_outliers"] >= 1

    clean_log = build_cleaning_log(prof)
    (out / "cleaning_log.json").write_text(json.dumps(clean_log, indent=2), encoding="utf-8")
    sel_md = render_chart_selection_md(prof)
    assert "Explicitly Rejected Chart Types" in sel_md and "pca_biplot" in sel_md and "zscore_heatmap" in sel_md
    (out / "chart_selection.md").write_text(sel_md, encoding="utf-8")

    # 2. Build 6-panel publication figure from SQLite exercising all core + new panel types
    cfg = {
        "title": "Synthetic Material Property Comprehensive Analysis",
        "preset": "nature_double",
        "cols": 2,
        "width_mm": 183,
        "height_mm": 186,
        "dpi": 300,
        "stem": "materials_fig",
        "panels": [
            {"type": "box_strip", "sqlite_table": "experiments", "x": "treatment", "y": "strength_mpa", "order": ["Control", "LowDose", "HighDose"], "title": "Strength by Group", "xlabel": "Group", "ylabel": "Strength (MPa)"},
            {"type": "scatter", "sqlite_table": "experiments", "x": "porosity_pct", "y": "strength_mpa", "hue": "treatment", "title": "Strength vs Porosity", "xlabel": "Porosity (%)", "ylabel": "Strength (MPa)"},
            {"type": "hist_kde", "sqlite_table": "experiments", "x": "strength_mpa", "title": "Strength Distribution", "xlabel": "Strength (MPa)"},
            {"type": "pca_biplot", "sqlite_table": "experiments", "hue": "treatment", "columns": ["dose_mg", "strength_mpa", "porosity_pct", "density_gcm3", "trace_ppm"], "top_loadings": 4, "title": "Standardized PCA"},
            {"type": "zscore_heatmap", "sqlite_table": "experiments", "group": "treatment", "order": ["Control", "LowDose", "HighDose"], "columns": ["dose_mg", "strength_mpa", "porosity_pct", "density_gcm3", "trace_ppm"], "title": "Z-score Group Profile"},
            {"type": "corr_heatmap", "sqlite_table": "experiments", "method": "spearman", "columns": ["dose_mg", "strength_mpa", "porosity_pct", "density_gcm3", "trace_ppm"], "title": "Spearman Correlation"},
        ],
    }
    cfg_path = work / "viz_config.json"
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    rep = build_visualization(db_path, cfg_path, out)
    stats_payload = json.loads((out / "stats_summary.json").read_text(encoding="utf-8-sig"))
    qa = audit_figure(
        out / "materials_fig.svg",
        out / "materials_fig.pdf",
        out / "materials_fig.png",
        expected_width_mm=183.0,
        min_dpi=300,
        required_labels=["Strength (MPa)", "Porosity (%)"],
        stats_payload=stats_payload,
        caption_path=out / "caption.md",
    )
    assert qa["status"] in {"pass", "pass_with_warnings"}, qa
    assert not qa["errors"], qa["errors"]
    assert Path(qa["checks"]["grayscale_preview"]).is_file()
    assert Path(qa["checks"]["accessibility_sheet"]).is_file()
    assert Path(qa["checks"]["single_col_89mm_preview"]).is_file()
    assert qa["checks"]["source_consistency"]["status"] == "pass", qa["checks"]["source_consistency"]
    assert (out / "caption.md").is_file() and (out / "reproduce_plot.py").is_file()

    # 3. Verify reproduce_plot.py runs independently
    repro_dir = work / "repro_run"
    repro_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, "-B", str(out / "reproduce_plot.py"), str(db_path), str(repro_dir)],
        capture_output=True, text=True, check=False,
        env={**__import__("os").environ, "PYTHONPATH": str(skill_dir)},
    )
    assert proc.returncode == 0, f"reproduce_plot.py failed: {proc.stderr}"
    assert (repro_dir / "materials_fig.svg").is_file()

    # 4. Verify shipped examples/ run cleanly out of the box
    ex_csv = skill_dir / "examples" / "sample_materials.csv"
    ex_cfg = skill_dir / "examples" / "viz_config_example.json"
    ex_rep = build_visualization(ex_csv, ex_cfg, ex_out)
    ex_stats = json.loads((ex_out / "stats_summary.json").read_text(encoding="utf-8-sig"))
    ex_qa = audit_figure(
        ex_out / ex_rep["outputs"]["svg"],
        ex_out / ex_rep["outputs"]["pdf"],
        ex_out / ex_rep["outputs"]["png"],
        expected_width_mm=183.0,
        min_dpi=300,
        stats_payload=ex_stats,
        caption_path=ex_out / "caption.md",
    )
    assert not ex_qa["errors"], ex_qa["errors"]

    # 5. Contract positive & negative control
    case_path = inp / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "viz-demo-001",
        "output_contract": {"type": "object", "required": ["case_id", "status", "artifacts", "uncertainties"], "properties": {"case_id": {"type": "string"}, "status": {"type": "string"}, "artifacts": {"type": "object"}, "uncertainties": {"type": "array"}}},
    }), encoding="utf-8")
    res_path = out / "result.json"
    res_path.write_text(json.dumps({
        "case_id": "viz-demo-001",
        "status": "completed",
        "artifacts": {
            "svg": "materials_fig.svg",
            "pdf": "materials_fig.pdf",
            "png": "materials_fig.png",
            "caption": "caption.md",
            "stats_summary": "stats_summary.json",
            "cleaning_log": "cleaning_log.json",
            "chart_selection": "chart_selection.md",
            "reproduce_script": "reproduce_plot.py",
        },
        "uncertainties": ["1 row had missing strength_mpa and was excluded pairwise; 1 exact duplicate and 1 IQR outlier were flagged in cleaning_log.json."],
    }), encoding="utf-8")
    pref = validate_result_contract(case_path, res_path)
    assert pref["status"] in {"valid", "review"}, pref

    bad_res = out / "bad_result.json"
    bad_res.write_text(json.dumps({"case_id": "WRONG", "status": "completed", "artifacts": {}, "uncertainties": []}), encoding="utf-8")
    caught = False
    try:
        validate_result_contract(case_path, bad_res)
    except ValueError:
        caught = True
    assert caught, "Negative control failed to catch case_id mismatch"
    bad_res.unlink()

    print(json.dumps({
        "status": "PASS",
        "sqlite_qa_status": qa["status"],
        "sqlite_pdf_size_mm": qa["checks"].get("pdf_size_mm"),
        "sqlite_pdf_font_pt": qa["checks"].get("pdf_font_pt"),
        "sqlite_effective_dpi": qa["checks"].get("effective_dpi"),
        "sqlite_render_review": qa["checks"].get("render_review", {}).get("status"),
        "sqlite_source_consistency": qa["checks"].get("source_consistency", {}).get("status"),
        "example_qa_status": ex_qa["status"],
        "example_render_review": ex_qa["checks"].get("render_review", {}).get("status"),
    }, indent=2))


if __name__ == "__main__":
    main()
