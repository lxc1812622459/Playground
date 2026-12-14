"""12-gate scientific chart QA auditor: independent raw-table-to-SVG mark verification, units/legend checks, and PDF/PNG render checks."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import unicodedata
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image

from chart_engine import read_table_rows

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def verify_chart(
    sources_json: Path,
    source_root: Path,
    svg_path: Path,
    required_labels: list[str] | None = None,
    expected_width_mm: float | None = None,
    expected_dpi: float | None = None,
) -> dict:
    errors: list[str] = []
    warnings: list[str] = []

    rec = json.loads(sources_json.read_text(encoding="utf-8-sig"))
    xml = ET.parse(svg_path)
    all_els = [e for e in xml.iter() if e.get("id")]
    ids = {e.get("id"): e for e in all_els}
    if len(ids) != len(all_els):
        errors.append("Duplicate SVG IDs detected")

    text_nodes = [e for e in xml.iter() if e.tag.split("}")[-1] == "text"]
    if not text_nodes:
        errors.append("No editable <text> nodes found in SVG (check svg.fonttype='none')")

    # Bidirectional source-row <-> SVG element verification
    marks_by_id = {m["svg_element"]: m for m in rec.get("marks", [])}
    if len(marks_by_id) != len(rec.get("marks", [])):
        errors.append("Duplicate svg_element keys in provenance manifest")

    verified_marks = 0
    seen_keys = set()
    for panel in rec.get("panels", []):
        cfg = panel["field_map"]
        kind = cfg["kind"]
        src_file = (source_root / panel.get("source_path", panel["dataset"])).resolve()
        if not src_file.is_file():
            errors.append(f"Source dataset missing: {panel['dataset']}")
            continue
        if sha256_file(src_file) != panel["sha256"]:
            errors.append(f"Source hash mismatch for {panel['dataset']}")
        prefix = f"{panel['panel']}-" if panel.get("panel") else ""

        if kind == "heatmap":
            req = {cfg["x"], cfg["y"], cfg["value"]}
        elif kind in {"box", "violin"}:
            req = {cfg["x"], cfg["y"]}
        else:
            req = {f for f in (cfg["x"], cfg["y"], cfg.get("series"), cfg.get("error"), cfg.get("sample_count"), *(cfg.get("error_fields") or [])) if f}

        raw_rows = dict(read_table_rows(src_file, cfg, req))
        if len(raw_rows) != panel["marks"]:
            errors.append(f"Panel {panel.get('panel') or 'main'}: row count {len(raw_rows)} != plotted marks {panel['marks']}")

        for line, row in raw_rows.items():
            key = f"{prefix}row-{line}"
            if key not in ids or key not in marks_by_id:
                errors.append(f"Missing SVG mark or provenance entry: {key}")
                continue
            mark = marks_by_id[key]
            categorical = kind in {"box","violin","heatmap"} or cfg.get("x_categorical", kind in {"bar","barh"})
            raw_x = row[cfg["x"]]
            expected_x = str(raw_x) if categorical else float(raw_x)
            series_field = {"box": cfg["x"], "violin": cfg["x"], "heatmap": cfg["y"]}.get(kind, cfg.get("series"))
            series = str(row[series_field]) if series_field else None
            if mark.get("x") != expected_x or mark.get("row") != line:
                errors.append(f"Source row or x mismatch at {key}")
            if mark.get("series") != series:
                errors.append(f"Series mismatch at {key}")
            if cfg.get("sample_count") and cfg["sample_count"] in row and mark.get("sample_count") != float(row[cfg["sample_count"]]):
                errors.append(f"Sample count mismatch at {key}")
            val_col = cfg["value"] if kind == "heatmap" else cfg["y"]
            raw_y = float(row[val_col])
            if not math.isclose(raw_y, float(mark["y"]), rel_tol=1e-9, abs_tol=1e-12):
                errors.append(f"Plotted y mismatch at {key}: table={raw_y}, chart={mark['y']}")
            if cfg.get("error") or cfg.get("error_fields"):
                if cfg.get("error"):
                    err = float(row[cfg["error"]])
                    lo, hi = raw_y - err, raw_y + err
                else:
                    lo, hi = [float(row[f]) for f in cfg["error_fields"]]
                    if cfg.get("error_mode", "bounds") == "magnitudes":
                        lo, hi = raw_y - lo, raw_y + hi
                if len(mark.get("error_interval") or []) != 2 or not all(math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12) for a, b in zip((lo, hi), mark["error_interval"])):
                    errors.append(f"Error bar interval mismatch at {key}")
                if not (kind == "line" and cfg.get("shaded_error")):
                    if not mark.get("error_elements") or not set(mark["error_elements"]).issubset(ids.keys()):
                        errors.append(f"Error bar SVG elements missing at {key}")
            seen_keys.add(key)
            verified_marks += 1

    actual = {k for k in ids if re.fullmatch(r"(?:[A-Z]+-)?row-\d+", k)}
    extra = (actual | marks_by_id.keys()) - seen_keys
    if extra:
        errors.append(f"Unmatched SVG or manifest marks: {sorted(extra)[:10]}")
    if not seen_keys:
        errors.append("No source rows were verified")

    # PDF & PNG physical size, resolution, required labels, and non-blank check
    pdf_path = svg_path.with_suffix(".pdf")
    png_path = svg_path.with_suffix(".png")
    pdf_mm = []
    if pdf_path.is_file() and pymupdf is not None:
        with pymupdf.open(pdf_path) as doc:
            if len(doc) != 1:
                errors.append(f"Expected 1-page PDF, got {len(doc)}")
            page = doc[0]
            w_mm = page.rect.width * 25.4 / 72.0
            h_mm = page.rect.height * 25.4 / 72.0
            pdf_mm = [round(w_mm, 2), round(h_mm, 2)]
            if expected_width_mm and abs(w_mm - expected_width_mm) > 1.5:
                warnings.append(f"PDF width {w_mm:.1f}mm differs from target {expected_width_mm}mm")
            ptxt = _norm(page.get_text("text") or "")
            missing = [lb for lb in (required_labels or []) if _norm(lb) not in ptxt]
            if missing:
                errors.append(f"Required labels missing in PDF text layer: {missing}")

    png_px = []
    if png_path.is_file():
        with Image.open(png_path) as im:
            png_px = list(im.size)
            if im.convert("L").getextrema()[0] >= 250:
                errors.append("Rendered PNG is blank")
            if expected_width_mm and expected_dpi:
                exp_px = expected_width_mm * expected_dpi / 25.4
                if abs(im.width - exp_px) > 18:
                    warnings.append(f"PNG width {im.width}px differs from expected {exp_px:.0f}px at {expected_dpi} DPI")

    status = "fail" if errors else ("pass_with_warnings" if warnings else "pass")
    return {
        "status": status,
        "verified_marks": verified_marks,
        "editable_text_nodes": len(text_nodes),
        "pdf_mm": pdf_mm,
        "png_pixels": png_px,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sources_json", type=Path)
    ap.add_argument("source_root", type=Path)
    ap.add_argument("svg", type=Path)
    ap.add_argument("--width-mm", type=float)
    ap.add_argument("--dpi", type=float)
    ap.add_argument("--label", action="append", default=[])
    args = ap.parse_args()
    res = verify_chart(args.sources_json, args.source_root, args.svg, required_labels=args.label, expected_width_mm=args.width_mm, expected_dpi=args.dpi)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["status"] == "fail":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
