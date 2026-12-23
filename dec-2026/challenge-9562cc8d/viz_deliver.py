"""One-command scientific data visualization delivery & publication QA:
- mode 'config': runs sci_plotter.py (CSV/TSV/SQLite + JSON config) -> SVG/PDF/300 DPI PNG + caption.md
- mode 'audit' : verifies any agent-authored SVG + PDF + PNG (e.g. bespoke Matplotlib/Seaborn script)
Always produces grayscale_preview.png, SVG live-text/zero-raster checks, PDF render_review, and viz_audit.json.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image

from render_review import review as review_pdf
from sci_plotter import build_visualization

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


def audit_figure(
    svg_path: Path | None,
    pdf_path: Path | None,
    png_path: Path | None,
    expected_width_mm: float | None = None,
    min_dpi: int = 300,
    required_labels: list[str] | None = None,
) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    checks: dict = {}

    if svg_path and svg_path.is_file():
        root = ET.parse(svg_path).getroot()
        texts = [" ".join("".join(el.itertext()).split()) for el in root.iter() if el.tag.split("}")[-1] == "text"]
        texts = [t for t in texts if t]
        imgs = [el for el in root.iter() if el.tag.split("}")[-1] == "image"]
        checks["svg_live_text_nodes"] = len(texts)
        checks["svg_embedded_raster_count"] = len(imgs)
        if not texts:
            errors.append("SVG contains 0 live <text> nodes (text may be outlined; set svg.fonttype='none')")
        if imgs:
            warnings.append(f"SVG contains {len(imgs)} embedded raster <image> element(s)")

    if pdf_path and pdf_path.is_file():
        checks["render_review"] = review_pdf(str(pdf_path))
        if checks["render_review"].get("status") == "review":
            warnings.append(f"PDF render_review flagged {len(checks['render_review'].get('issues', []))} geometric issue(s); inspect PNG")
        if pymupdf is not None:
            with pymupdf.open(pdf_path) as doc:
                pg = doc[0]
                w_mm = round(pg.rect.width * 25.4 / 72.0, 2)
                h_mm = round(pg.rect.height * 25.4 / 72.0, 2)
                checks["pdf_size_mm"] = [w_mm, h_mm]
                if expected_width_mm and abs(w_mm - expected_width_mm) > 2.0:
                    warnings.append(f"PDF width {w_mm}mm differs from target {expected_width_mm}mm")
                txt = re.sub(r"\s+", " ", pg.get_text("text") or "")
                missing = [lb for lb in (required_labels or []) if re.sub(r"\s+", " ", lb) not in txt]
                if missing:
                    errors.append(f"Required labels missing from PDF: {missing}")

    if png_path and png_path.is_file():
        with Image.open(png_path) as im:
            checks["png_pixels"] = list(im.size)
            gray = im.convert("L")
            lo, hi = gray.getextrema()
            if lo >= 250 or hi - lo < 10:
                errors.append("Rendered PNG appears blank or nearly uniform")
            # Save grayscale printability preview alongside PNG
            gray_path = png_path.with_name(f"{png_path.stem}_grayscale.png")
            gray.save(gray_path)
            checks["grayscale_preview"] = str(gray_path)
            if expected_width_mm:
                eff_dpi = round(im.size[0] / (expected_width_mm / 25.4), 1)
                checks["effective_dpi"] = eff_dpi
                if eff_dpi < min_dpi - 15:
                    warnings.append(f"Effective PNG DPI {eff_dpi} < target {min_dpi}")

    status = "fail" if errors else ("pass_with_warnings" if warnings else "pass")
    return {"status": status, "errors": errors, "warnings": warnings, "checks": checks}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="mode", required=True)

    c = sub.add_parser("config")
    c.add_argument("source", type=Path, help="Primary CSV/TSV/SQLite data file")
    c.add_argument("config", type=Path, help="JSON chart configuration")
    c.add_argument("out_dir", type=Path, help="Output directory (e.g. /app/output)")
    c.add_argument("--label", action="append", default=[])

    a = sub.add_parser("audit")
    a.add_argument("--svg", type=Path)
    a.add_argument("--pdf", type=Path)
    a.add_argument("--png", type=Path)
    a.add_argument("--width-mm", type=float)
    a.add_argument("--min-dpi", type=int, default=300)
    a.add_argument("--label", action="append", default=[])
    a.add_argument("--out-json", type=Path)

    args = ap.parse_args()
    if args.mode == "config":
        rep = build_visualization(args.source, args.config, args.out_dir)
        out_dir = args.out_dir.resolve()
        outs = rep["outputs"]
        qa = audit_figure(
            out_dir / outs["svg"],
            out_dir / outs["pdf"],
            out_dir / outs["png"],
            expected_width_mm=rep["width_mm"],
            min_dpi=rep["dpi"],
            required_labels=args.label,
        )
        full = {"plot": rep, "qa": qa}
        (out_dir / "viz_audit.json").write_text(json.dumps(full, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({
            "outputs": outs,
            "grayscale_preview": qa["checks"].get("grayscale_preview"),
            "pdf_size_mm": qa["checks"].get("pdf_size_mm"),
            "effective_dpi": qa["checks"].get("effective_dpi"),
            "render_review": qa["checks"].get("render_review", {}).get("status"),
            "qa_status": qa["status"],
            "qa_errors": qa["errors"],
            "qa_warnings": qa["warnings"][:8],
        }, ensure_ascii=False, indent=2))
    else:
        qa = audit_figure(args.svg, args.pdf, args.png, expected_width_mm=args.width_mm, min_dpi=args.min_dpi, required_labels=args.label)
        if args.out_json:
            args.out_json.parent.mkdir(parents=True, exist_ok=True)
            args.out_json.write_text(json.dumps(qa, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(qa, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
