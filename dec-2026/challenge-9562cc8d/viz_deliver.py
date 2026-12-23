"""One-command scientific data visualization delivery & publication QA:
- mode 'config': runs sci_plotter.py (CSV/TSV/SQLite + JSON config) -> SVG/PDF/300 DPI PNG + caption.md + stats_summary.json + reproduce_plot.py
- mode 'audit' : verifies any agent-authored SVG + PDF + PNG (e.g. bespoke Matplotlib/Seaborn script)
Always produces:
- *_grayscale.png (grayscale printability preview)
- *_accessibility_sheet.png (2x2 Original | Grayscale | Deuteranopia | Protanopia CVD simulation sheet)
- *_single_col_89mm.png (89 mm single-column legibility preview)
- PDF font-size & single-column scaled pt audit + SVG live-text/zero-raster check + PDF render_review + source-to-figure consistency audit -> viz_audit.json.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw

from render_review import review as review_pdf
from sci_plotter import build_visualization

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None

# Viénot et al. (1999) linearized sRGB 3x3 simulation matrices for severe dichromacy
_DEUTERANOPIA_M = np.array([
    [0.367322, 0.860646, -0.227968],
    [0.280085, 0.672501, 0.047413],
    [-0.011820, 0.042940, 0.968881],
], dtype=np.float32)

_PROTANOPIA_M = np.array([
    [0.152286, 1.052583, -0.204868],
    [0.114503, 0.786281, 0.099216],
    [-0.003882, -0.048116, 1.051998],
], dtype=np.float32)


def _simulate_cvd(im_rgb: Image.Image, matrix: np.ndarray) -> Image.Image:
    arr = np.asarray(im_rgb, dtype=np.float32) / 255.0
    # Approximate sRGB -> linear -> matrix -> sRGB
    lin = np.where(arr <= 0.04045, arr / 12.92, ((arr + 0.055) / 1.055) ** 2.4)
    sim_lin = np.clip(lin @ matrix.T, 0.0, 1.0)
    sim_srgb = np.where(sim_lin <= 0.0031308, sim_lin * 12.92, 1.055 * (sim_lin ** (1.0 / 2.4)) - 0.055)
    out = np.clip(np.round(sim_srgb * 255.0), 0, 255).astype(np.uint8)
    return Image.fromarray(out, mode="RGB")


def _build_accessibility_sheet(png_path: Path) -> tuple[Path, Path, Path]:
    """Generate grayscale preview, 2x2 colorblind accessibility sheet, and 89mm single-column scaled preview."""
    with Image.open(png_path) as im:
        rgb = im.convert("RGB")
        gray_l = rgb.convert("L")
        gray_path = png_path.with_name(f"{png_path.stem}_grayscale.png")
        gray_l.save(gray_path)

        # Single-column 89 mm @ 150 DPI preview (~526 px wide)
        target_w = 526
        scale = min(1.0, target_w / max(1, rgb.width))
        sc_w = max(1, int(round(rgb.width * scale)))
        sc_h = max(1, int(round(rgb.height * scale)))
        single_col_path = png_path.with_name(f"{png_path.stem}_single_col_89mm.png")
        rgb.resize((sc_w, sc_h), Image.Resampling.LANCZOS).save(single_col_path)

        # Downsample quadrant for crisp, compact 2x2 inspection sheet (max 900 px per tile)
        tile_w = min(900, rgb.width)
        tile_h = max(1, int(round(rgb.height * (tile_w / max(1, rgb.width)))))
        orig_t = rgb.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        gray_t = gray_l.convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        deut_t = _simulate_cvd(orig_t, _DEUTERANOPIA_M)
        prot_t = _simulate_cvd(orig_t, _PROTANOPIA_M)

        banner_h = 26
        pad = 10
        sheet = Image.new("RGB", (tile_w * 2 + pad * 3, (tile_h + banner_h) * 2 + pad * 3), (245, 247, 250))
        draw = ImageDraw.Draw(sheet)
        tiles = [
            ("Original (sRGB)", orig_t, 0, 0),
            ("Grayscale Printability Check", gray_t, 1, 0),
            ("Deuteranopia (Red-Green CVD) Simulation", deut_t, 0, 1),
            ("Protanopia (Red-Green CVD) Simulation", prot_t, 1, 1),
        ]
        for title, tile_im, cx, cy in tiles:
            x0 = pad + cx * (tile_w + pad)
            y0 = pad + cy * (tile_h + banner_h + pad)
            draw.rectangle([x0, y0, x0 + tile_w, y0 + banner_h], fill=(30, 41, 59))
            draw.text((x0 + 8, y0 + 6), title, fill=(255, 255, 255))
            sheet.paste(tile_im, (x0, y0 + banner_h))

        sheet_path = png_path.with_name(f"{png_path.stem}_accessibility_sheet.png")
        sheet.save(sheet_path)
        return gray_path, sheet_path, single_col_path


def _check_source_consistency(pdf_text: str, stats_payload: dict | None, caption_path: Path | None) -> dict:
    """Verify plotted figure text & caption align with computed source statistics."""
    if not stats_payload:
        return {"status": "skipped", "reason": "no stats_summary provided"}
    norm_pdf = re.sub(r"\s+", " ", pdf_text)
    cap_txt = caption_path.read_text(encoding="utf-8-sig", errors="replace") if (caption_path and caption_path.is_file()) else ""
    missing_labels = []
    checked_labels = []
    missing_error_defs = []
    for p in stats_payload.get("panels", []):
        for lbl in p.get("expected_labels", []):
            checked_labels.append(lbl)
            if lbl not in norm_pdf:
                missing_labels.append(lbl)
        if p.get("error_definition") and cap_txt:
            if p["error_definition"][:18] not in cap_txt:
                missing_error_defs.append(p.get("title") or p.get("type"))
    return {
        "status": "pass" if (not missing_labels and not missing_error_defs) else "warning",
        "checked_sample_labels": len(checked_labels),
        "missing_from_pdf_text": missing_labels,
        "missing_error_defs_in_caption": missing_error_defs,
        "source_sha256_recorded": bool(stats_payload.get("source_sha256")),
    }


def audit_figure(
    svg_path: Path | None,
    pdf_path: Path | None,
    png_path: Path | None,
    expected_width_mm: float | None = None,
    min_dpi: int = 300,
    required_labels: list[str] | None = None,
    stats_payload: dict | None = None,
    caption_path: Path | None = None,
) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    checks: dict = {}
    pdf_full_text = ""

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
                pdf_full_text = pg.get_text("text") or ""
                norm_txt = re.sub(r"\s+", " ", pdf_full_text)
                missing = [lb for lb in (required_labels or []) if re.sub(r"\s+", " ", lb) not in norm_txt]
                if missing:
                    errors.append(f"Required labels missing from PDF: {missing}")

                # Measure actual PDF text span sizes and scaled single-column (89 mm) legibility
                sizes = []
                for blk in pg.get_text("dict").get("blocks", []):
                    for ln in blk.get("lines", []):
                        for sp in ln.get("spans", []):
                            if sp.get("text", "").strip() and sp.get("size", 0) > 0:
                                sizes.append(float(sp["size"]))
                if sizes:
                    min_pt = round(min(sizes), 2)
                    med_pt = round(float(np.median(sizes)), 2)
                    max_pt = round(max(sizes), 2)
                    scale_89 = min(1.0, 89.0 / max(1.0, w_mm))
                    scaled_min_pt = round(min_pt * scale_89, 2)
                    checks["pdf_font_pt"] = {
                        "min_pt": min_pt,
                        "median_pt": med_pt,
                        "max_pt": max_pt,
                        "scaled_89mm_min_pt": scaled_min_pt,
                    }
                    if min_pt < 5.0:
                        warnings.append(f"Native PDF min font size {min_pt} pt < 5.0 pt; increase tick/annotation font sizes")
                    elif w_mm <= 95.0 and scaled_min_pt < 5.0:
                        warnings.append(f"Single-column 89mm scaled min font {scaled_min_pt} pt < 5.0 pt")

    if png_path and png_path.is_file():
        with Image.open(png_path) as im:
            checks["png_pixels"] = list(im.size)
            gray = im.convert("L")
            lo, hi = gray.getextrema()
            if lo >= 250 or hi - lo < 10:
                errors.append("Rendered PNG appears blank or nearly uniform")
            if expected_width_mm:
                eff_dpi = round(im.size[0] / (expected_width_mm / 25.4), 1)
                checks["effective_dpi"] = eff_dpi
                if eff_dpi < min_dpi - 15:
                    warnings.append(f"Effective PNG DPI {eff_dpi} < target {min_dpi}")
        gray_p, sheet_p, sc_p = _build_accessibility_sheet(png_path)
        checks["grayscale_preview"] = str(gray_p)
        checks["accessibility_sheet"] = str(sheet_p)
        checks["single_col_89mm_preview"] = str(sc_p)

    checks["source_consistency"] = _check_source_consistency(pdf_full_text, stats_payload, caption_path)
    if checks["source_consistency"].get("status") == "warning":
        warnings.append(f"Source consistency check flagged items: {checks['source_consistency'].get('missing_from_pdf_text')}")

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
    a.add_argument("--stats-json", type=Path)
    a.add_argument("--caption", type=Path)
    a.add_argument("--out-json", type=Path)

    args = ap.parse_args()
    if args.mode == "config":
        rep = build_visualization(args.source, args.config, args.out_dir)
        out_dir = args.out_dir.resolve()
        outs = rep["outputs"]
        stats_payload = json.loads((out_dir / outs["stats_summary"]).read_text(encoding="utf-8-sig"))
        qa = audit_figure(
            out_dir / outs["svg"],
            out_dir / outs["pdf"],
            out_dir / outs["png"],
            expected_width_mm=rep["width_mm"],
            min_dpi=rep["dpi"],
            required_labels=args.label,
            stats_payload=stats_payload,
            caption_path=out_dir / outs["caption"],
        )
        full = {"plot": rep, "qa": qa}
        (out_dir / "viz_audit.json").write_text(json.dumps(full, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({
            "outputs": outs,
            "accessibility_sheet": qa["checks"].get("accessibility_sheet"),
            "single_col_89mm_preview": qa["checks"].get("single_col_89mm_preview"),
            "pdf_size_mm": qa["checks"].get("pdf_size_mm"),
            "pdf_font_pt": qa["checks"].get("pdf_font_pt"),
            "effective_dpi": qa["checks"].get("effective_dpi"),
            "render_review": qa["checks"].get("render_review", {}).get("status"),
            "source_consistency": qa["checks"].get("source_consistency", {}).get("status"),
            "qa_status": qa["status"],
            "qa_errors": qa["errors"],
            "qa_warnings": qa["warnings"][:8],
        }, ensure_ascii=False, indent=2))
    else:
        stats_payload = json.loads(args.stats_json.read_text(encoding="utf-8-sig")) if (args.stats_json and args.stats_json.is_file()) else None
        qa = audit_figure(
            args.svg, args.pdf, args.png,
            expected_width_mm=args.width_mm,
            min_dpi=args.min_dpi,
            required_labels=args.label,
            stats_payload=stats_payload,
            caption_path=args.caption,
        )
        if args.out_json:
            args.out_json.parent.mkdir(parents=True, exist_ok=True)
            args.out_json.write_text(json.dumps(qa, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(qa, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
