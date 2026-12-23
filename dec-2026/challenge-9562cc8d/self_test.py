"""End-to-end self-test for challenge-9562cc8d (SQLite + CSV profiling, multi-panel scatter/box_strip/corr_heatmap, grayscale check, PDF review, and negative controls)."""
from __future__ import annotations

import json
import math
import sqlite3
import sys
from pathlib import Path

from data_profiler import inspect_directory
from preflight import validate_result_contract
from viz_deliver import audit_figure
from sci_plotter import build_visualization


def _build_synthetic_sqlite(db_path: Path) -> None:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("CREATE TABLE experiments (sample_id INTEGER, treatment TEXT, dose_mg REAL, strength_mpa REAL, porosity_pct REAL, density_gcm3 REAL)")
    rows = []
    sid = 1
    for gi, (grp, base_s, base_p) in enumerate([("Control", 32.0, 14.0), ("LowDose", 44.5, 11.2), ("HighDose", 58.0, 8.1)]):
        for k in range(18):
            dose = gi * 10.0 + (k % 5) * 0.8
            strength = round(base_s + 0.6 * dose + math.sin(k) * 2.4, 2)
            porosity = round(base_p - 0.12 * dose + math.cos(k) * 0.9, 2)
            density = round(2.1 + 0.015 * strength - 0.02 * porosity, 3)
            rows.append((sid, grp, dose, strength, porosity, density))
            sid += 1
    # Inject 1 missing value, 1 duplicate row, and 1 outlier
    rows.append((sid, "HighDose", 25.0, None, 7.5, 2.5))
    rows.append(rows[0])
    rows.append((sid + 1, "Control", 1.0, 199.5, 15.0, 2.0))
    cur.executemany("INSERT INTO experiments VALUES (?,?,?,?,?,?)", rows)
    conn.commit()
    conn.close()


def main() -> None:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("./selftest_viz")
    inp = root / "input"
    out = root / "output"
    work = root / "work"
    for d in (inp, out, work):
        d.mkdir(parents=True, exist_ok=True)

    db_path = inp / "materials.sqlite"
    _build_synthetic_sqlite(db_path)

    # 1. Profile SQLite + export CSV
    prof = inspect_directory(inp, export_dir=work / "tables")
    tbl_prof = prof["files"][0]["tables"][0]
    assert tbl_prof["row_count"] == 57, tbl_prof["row_count"]
    assert tbl_prof["exact_duplicate_rows"] == 1
    s_col = next(c for c in tbl_prof["columns"] if c["name"] == "strength_mpa")
    assert s_col["missing"] == 1 and s_col["iqr_outliers"] >= 1

    # 2. Build 3-panel publication visualization directly from SQLite
    cfg = {
        "title": "Synthetic Material Property Analysis",
        "preset": "nature_double",
        "cols": 3,
        "width_mm": 183,
        "height_mm": 74,
        "dpi": 300,
        "stem": "materials_fig",
        "panels": [
            {"type": "box_strip", "sqlite_table": "experiments", "x": "treatment", "y": "strength_mpa", "title": "Strength by Group", "xlabel": "Group", "ylabel": "Strength (MPa)"},
            {"type": "scatter", "sqlite_table": "experiments", "x": "porosity_pct", "y": "strength_mpa", "hue": "treatment", "title": "Strength vs Porosity", "xlabel": "Porosity (%)", "ylabel": "Strength (MPa)"},
            {"type": "corr_heatmap", "sqlite_table": "experiments", "columns": ["dose_mg", "strength_mpa", "porosity_pct", "density_gcm3"], "title": "Correlation Matrix"},
        ],
    }
    cfg_path = work / "viz_config.json"
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    rep = build_visualization(db_path, cfg_path, out)
    qa = audit_figure(out / "materials_fig.svg", out / "materials_fig.pdf", out / "materials_fig.png", expected_width_mm=183.0, min_dpi=300, required_labels=["Strength (MPa)", "Porosity (%)"])
    assert qa["status"] in {"pass", "pass_with_warnings"}, qa
    assert not qa["errors"], qa["errors"]
    assert Path(qa["checks"]["grayscale_preview"]).is_file()
    assert (out / "caption.md").is_file()

    # 3. Contract positive & negative control
    case_path = inp / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "viz-demo-001",
        "output_contract": {"type": "object", "required": ["case_id", "status", "artifacts", "uncertainties"], "properties": {"case_id": {"type": "string"}, "status": {"type": "string"}, "artifacts": {"type": "object"}, "uncertainties": {"type": "array"}}},
    }), encoding="utf-8")
    res_path = out / "result.json"
    res_path.write_text(json.dumps({
        "case_id": "viz-demo-001",
        "status": "completed",
        "artifacts": {"svg": "materials_fig.svg", "pdf": "materials_fig.pdf", "png": "materials_fig.png", "caption": "caption.md"},
        "uncertainties": ["1 row had missing strength_mpa and was excluded from Panel a/b."],
    }), encoding="utf-8")
    pref = validate_result_contract(case_path, res_path)
    assert pref["status"] in {"valid", "review"}, pref

    # Negative control: wrong case_id must raise ValueError
    bad_res = out / "bad_result.json"
    bad_res.write_text(json.dumps({"case_id": "WRONG", "status": "completed", "artifacts": {}, "uncertainties": []}), encoding="utf-8")
    caught = False
    try:
        validate_result_contract(case_path, bad_res)
    except ValueError:
        caught = True
    assert caught, "Negative control failed to catch case_id mismatch"
    bad_res.unlink()

    print(json.dumps({"status": "PASS", "qa_status": qa["status"], "pdf_size_mm": qa["checks"].get("pdf_size_mm"), "effective_dpi": qa["checks"].get("effective_dpi"), "render_review": qa["checks"].get("render_review", {}).get("status")}, indent=2))


if __name__ == "__main__":
    main()
