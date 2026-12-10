"""Automated 10-gate visual and structural QA auditor for scientific SVG, PDF, and PNG deliverables."""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image

from font_utils import contains_cjk, estimate_text_width_px

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _parse_hex_color(value: str | None) -> tuple[int, int, int] | None:
    if not value:
        return None
    val = value.strip()
    m = re.fullmatch(r"#([0-9a-fA-F]{6})", val)
    if m:
        h = m.group(1)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    m3 = re.fullmatch(r"#([0-9a-fA-F]{3})", val)
    if m3:
        h = m3.group(1)
        return (int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16))
    return None


def _contrast_ratio(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    def lum(rgb):
        vals = []
        for ch in rgb:
            v = ch / 255.0
            vals.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
        return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]

    l1, l2 = lum(c1), lum(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _float_attr(el: ET.Element, name: str, default: float | None = None) -> float | None:
    raw = el.get(name)
    if raw is None:
        return default
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)", raw)
    return float(m.group(1)) if m else default


def _boxes_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float], shrink: float = 1.5) -> bool:
    ax0, ay0, ax1, ay1 = a[0] + shrink, a[1] + shrink, a[2] - shrink, a[3] - shrink
    bx0, by0, bx1, by1 = b[0] + shrink, b[1] + shrink, b[2] - shrink, b[3] - shrink
    return ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1


def run_qa(
    svg_path: Path,
    pdf_path: Path | None = None,
    png_path: Path | None = None,
    required_labels: list[str] | None = None,
    expected_width_mm: float | None = None,
    expected_dpi: float | None = None,
) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    checks: dict = {}

    # Gate 1: Valid XML, viewBox, and unique IDs
    tree = ET.parse(svg_path)
    root = tree.getroot()
    vb = root.get("viewBox")
    if vb:
        vb_parts = [float(p) for p in re.split(r"[\s,]+", vb.strip())]
        vb_x, vb_y, vb_w, vb_h = vb_parts[0], vb_parts[1], vb_parts[2], vb_parts[3]
    else:
        vb_x, vb_y = 0.0, 0.0
        vb_w = _float_attr(root, "width", 1000.0) or 1000.0
        vb_h = _float_attr(root, "height", 600.0) or 600.0
        warnings.append("SVG missing explicit viewBox attribute; add viewBox for reliable scaling")

    seen_ids: dict[str, int] = {}
    text_boxes: list[tuple[str, tuple[float, float, float, float], float, str | None]] = []
    all_text_concat: list[str] = []
    low_contrast_texts: list[str] = []
    out_of_bounds_texts: list[str] = []

    for el in root.iter():
        tag = el.tag.split("}")[-1]
        eid = el.get("id")
        if eid:
            seen_ids[eid] = seen_ids.get(eid, 0) + 1
        if tag == "text":
            txt = " ".join("".join(el.itertext()).split())
            if not txt:
                continue
            all_text_concat.append(txt)
            x = _float_attr(el, "x")
            y = _float_attr(el, "y")
            fs = _float_attr(el, "font-size", 12.0) or 12.0
            bold = el.get("font-weight") in {"bold", "700", "600"}
            anchor = el.get("text-anchor", "start")
            if x is not None and y is not None:
                tw = estimate_text_width_px(txt, fs, bold=bold)
                if anchor == "middle":
                    x0, x1 = x - tw / 2.0, x + tw / 2.0
                elif anchor == "end":
                    x0, x1 = x - tw, x
                else:
                    x0, x1 = x, x + tw
                y0, y1 = y - fs * 0.85, y + fs * 0.25
                text_boxes.append((txt[:40], (x0, y0, x1, y1), fs, el.get("fill")))
                if x0 < vb_x - 2 or x1 > vb_x + vb_w + 2 or y0 < vb_y - 2 or y1 > vb_y + vb_h + 2:
                    out_of_bounds_texts.append(f"'{txt[:30]}' at [{x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}] outside viewBox")
            fill_rgb = _parse_hex_color(el.get("fill"))
            if fill_rgb is not None and fill_rgb != (255, 255, 255):
                # Check contrast against white canvas baseline (skip pure white badge labels)
                cr = _contrast_ratio(fill_rgb, (255, 255, 255))
                if cr < 3.0:
                    low_contrast_texts.append(f"'{txt[:24]}' fill={el.get('fill')} contrast={cr:.2f}")

    dup_ids = [k for k, v in seen_ids.items() if v > 1]
    if dup_ids:
        errors.append(f"Duplicate SVG IDs detected: {dup_ids[:10]}")
    checks["unique_ids"] = {"count": len(seen_ids), "duplicates": dup_ids}

    # Gate 2: Real editable <text> presence
    checks["editable_text_count"] = len(all_text_concat)
    if not all_text_concat:
        errors.append("No editable <text> elements found in SVG (text may be missing or converted to outlines)")

    # Gate 3: Text-vs-text overlap check
    overlaps = []
    for i in range(len(text_boxes)):
        for j in range(i + 1, len(text_boxes)):
            if _boxes_overlap(text_boxes[i][1], text_boxes[j][1], shrink=2.0):
                overlaps.append(f"'{text_boxes[i][0]}' overlaps '{text_boxes[j][0]}'")
    if overlaps:
        warnings.append(f"Potential text overlaps ({len(overlaps)}): {overlaps[:6]}")
    checks["text_overlaps"] = overlaps[:10]

    # Gate 4: Canvas bounds check
    if out_of_bounds_texts:
        warnings.append(f"Text near/outside canvas bounds: {out_of_bounds_texts[:6]}")
    checks["out_of_bounds_texts"] = out_of_bounds_texts[:10]

    # Gate 5: Contrast check
    if low_contrast_texts:
        warnings.append(f"Low-contrast text vs light background: {low_contrast_texts[:6]}")
    checks["low_contrast_texts"] = low_contrast_texts[:10]

    # Gate 6: CJK / scientific symbols check
    joined_text = "\n".join(all_text_concat)
    has_cjk = contains_cjk(joined_text)
    checks["has_cjk"] = has_cjk

    # Gate 7 & 8: PDF text layer, required labels, physical size, and font embedding
    pdf_file = pdf_path or svg_path.with_suffix(".pdf")
    if pdf_file.is_file() and pymupdf is not None:
        with pymupdf.open(pdf_file) as doc:
            if len(doc) != 1:
                errors.append(f"Expected 1-page PDF, got {len(doc)} pages")
            page = doc[0]
            w_mm = page.rect.width * 25.4 / 72.0
            h_mm = page.rect.height * 25.4 / 72.0
            checks["pdf_size_mm"] = [round(w_mm, 2), round(h_mm, 2)]
            if expected_width_mm and abs(w_mm - expected_width_mm) > 0.5:
                errors.append(f"PDF width {w_mm:.2f} mm differs from expected {expected_width_mm} mm")
            pdf_text = _norm(page.get_text("text") or "")
            missing_labels = [lbl for lbl in (required_labels or []) if _norm(lbl) not in pdf_text]
            if missing_labels:
                errors.append(f"Required labels missing from rendered PDF text layer: {missing_labels}")
            checks["missing_required_labels"] = missing_labels
            fonts = []
            for f in page.get_fonts(full=True):
                emb = False
                try:
                    emb = bool(doc.extract_font(f[0])[3]) if f[0] else False
                except Exception:
                    emb = False
                fonts.append({"name": f[3], "embedded": emb})
            checks["pdf_fonts"] = fonts
            if has_cjk and not fonts:
                warnings.append("CJK text present but PDF reported 0 font records; verify PNG preview for tofu boxes")
    elif required_labels:
        # Check in SVG text if PDF unavailable
        svg_norm = _norm(joined_text)
        missing_labels = [lbl for lbl in required_labels if _norm(lbl) not in svg_norm]
        if missing_labels:
            errors.append(f"Required labels missing from SVG: {missing_labels}")

    # Gate 9 & 10: PNG render integrity, DPI, non-blank, and border-clipping ink check
    png_file = png_path or svg_path.with_suffix(".png")
    if png_file.is_file():
        with Image.open(png_file) as im:
            w_px, h_px = im.size
            checks["png_pixels"] = [w_px, h_px]
            if expected_width_mm and expected_dpi:
                exp_w = expected_width_mm * expected_dpi / 25.4
                if abs(w_px - exp_w) > 3:
                    warnings.append(f"PNG width {w_px}px differs slightly from expected {exp_w:.1f}px")
            gray = im.convert("L")
            gmin, gmax = gray.getextrema()
            if gmin >= 250:
                errors.append("Rendered PNG appears completely blank")
            # Sample ink density & 2px border clipping check
            px = gray.load()
            border_dark = 0
            border_total = 0
            for x in range(0, w_px, max(1, w_px // 200)):
                for y in (0, 1, h_px - 2, h_px - 1):
                    border_total += 1
                    if px[x, y] < 180:
                        border_dark += 1
            for y in range(0, h_px, max(1, h_px // 200)):
                for x in (0, 1, w_px - 2, w_px - 1):
                    border_total += 1
                    if px[x, y] < 180:
                        border_dark += 1
            border_ratio = border_dark / max(1, border_total)
            checks["png_border_ink_ratio"] = round(border_ratio, 4)
            if border_ratio > 0.08:
                warnings.append(f"High ink density on outer 2px PNG border ({border_ratio:.1%}); check for edge clipping")
    else:
        warnings.append(f"PNG preview not found at {png_file}")

    status = "fail" if errors else ("pass_with_warnings" if warnings else "pass")
    return {
        "status": status,
        "svg": str(svg_path),
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("svg", type=Path)
    ap.add_argument("--pdf", type=Path)
    ap.add_argument("--png", type=Path)
    ap.add_argument("--width-mm", type=float)
    ap.add_argument("--dpi", type=float)
    ap.add_argument("--label", action="append", default=[])
    ap.add_argument("--fail-on-warning", action="store_true")
    args = ap.parse_args()

    report = run_qa(
        args.svg,
        pdf_path=args.pdf,
        png_path=args.png,
        required_labels=args.label,
        expected_width_mm=args.width_mm,
        expected_dpi=args.dpi,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["status"] == "fail" or (args.fail_on_warning and report["warnings"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
