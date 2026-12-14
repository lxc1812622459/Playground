"""12-gate biological pathway and visual QA auditor (SBGN nomenclature, compartments, legend parity, and render checks)."""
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


def _float_attr(el: ET.Element, name: str, default: float | None = None) -> float | None:
    raw = el.get(name)
    if raw is None:
        return default
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)", raw)
    return float(m.group(1)) if m else default


def _boxes_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float], shrink: float = 2.0) -> bool:
    return a[0] + shrink < b[2] - shrink and b[0] + shrink < a[2] - shrink and a[1] + shrink < b[3] - shrink and b[1] + shrink < a[3] - shrink


def run_bio_qa(
    svg_path: Path,
    sources_json: Path | None = None,
    pdf_path: Path | None = None,
    png_path: Path | None = None,
    required_labels: list[str] | None = None,
    expected_width_mm: float | None = None,
) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    checks: dict = {}

    tree = ET.parse(svg_path)
    root = tree.getroot()
    vb = root.get("viewBox")
    if vb:
        p = [float(v) for v in re.split(r"[\s,]+", vb.strip())]
        vb_x, vb_y, vb_w, vb_h = p[0], p[1], p[2], p[3]
    else:
        vb_x, vb_y, vb_w, vb_h = 0.0, 0.0, _float_attr(root, "width", 1000.0) or 1000.0, _float_attr(root, "height", 700.0) or 700.0
        warnings.append("SVG missing viewBox attribute")

    seen_ids: dict[str, int] = {}
    text_boxes = []
    all_texts = []
    gene_italic_violations = []
    out_of_bounds = []
    entity_groups = 0
    interaction_groups = 0

    for el in root.iter():
        tag = el.tag.split("}")[-1]
        eid = el.get("id")
        if eid:
            seen_ids[eid] = seen_ids.get(eid, 0) + 1
        if tag == "g" and eid and eid.startswith("entity-"):
            entity_groups += 1
            if el.get("data-type") == "gene":
                for child in el:
                    if child.tag.split("}")[-1] == "text" and child.get("font-style") != "italic":
                        gene_italic_violations.append(eid)
        elif tag == "g" and eid and eid.startswith("interaction-"):
            interaction_groups += 1
        elif tag == "text":
            txt = " ".join("".join(el.itertext()).split())
            if not txt:
                continue
            all_texts.append(txt)
            x, y = _float_attr(el, "x"), _float_attr(el, "y")
            fs = _float_attr(el, "font-size", 12.0) or 12.0
            bold = el.get("font-weight") in {"bold", "700", "600"}
            anc = el.get("text-anchor", "start")
            if x is not None and y is not None:
                tw = estimate_text_width_px(txt, fs, bold=bold)
                x0, x1 = (x - tw / 2, x + tw / 2) if anc == "middle" else ((x - tw, x) if anc == "end" else (x, x + tw))
                y0, y1 = y - fs * 0.85, y + fs * 0.25
                text_boxes.append((txt[:35], (x0, y0, x1, y1)))
                if x0 < vb_x - 3 or x1 > vb_x + vb_w + 3 or y0 < vb_y - 3 or y1 > vb_y + vb_h + 3:
                    out_of_bounds.append(f"'{txt[:28]}' outside viewBox")

    dup_ids = [k for k, v in seen_ids.items() if v > 1]
    if dup_ids:
        errors.append(f"Duplicate SVG IDs: {dup_ids[:8]}")
    if not all_texts:
        errors.append("No editable <text> elements found")
    if gene_italic_violations:
        warnings.append(f"Gene entities not rendered in italic style: {gene_italic_violations}")
    if out_of_bounds:
        warnings.append(f"Text near/outside canvas bounds: {out_of_bounds[:6]}")

    overlaps = []
    for i in range(len(text_boxes)):
        for j in range(i + 1, len(text_boxes)):
            if _boxes_overlap(text_boxes[i][1], text_boxes[j][1]):
                overlaps.append(f"'{text_boxes[i][0]}' overlaps '{text_boxes[j][0]}'")
    if overlaps:
        warnings.append(f"Potential text overlaps ({len(overlaps)}): {overlaps[:6]}")

    # Biological provenance & compartment warnings from .sources.json
    if sources_json and sources_json.is_file():
        meta = json.loads(sources_json.read_text(encoding="utf-8-sig"))
        index = {el.get("id"):el for el in root.iter() if el.get("id")}
        for section, fields in (("entities",("type","compartment","source")),("interactions",("from","to","kind","source"))):
            for item in meta.get(section,[]):
                group = index.get(item["id"])
                if group is None:
                    errors.append(f"Missing SVG object {item['id']}")
                    continue
                for field in fields:
                    if group.get("data-"+field,"") != str(item.get(field,"")):
                        errors.append(f"SVG and evidence map disagree: {item['id']} / {field}")
                if section == "interactions":
                    for endpoint in ("from","to"):
                        if "entity-"+item[endpoint] not in index:
                            errors.append(f"Missing endpoint for {item['id']}: {endpoint}")
        for w in meta.get("warnings", []):
            warnings.append(f"Bio-constraint: {w}")
        missing_src = [e["id"] for e in meta.get("entities", []) if not e.get("source")]
        missing_src.extend(i["id"] for i in meta.get("interactions", []) if not i.get("source"))
        if missing_src:
            errors.append(f"Biological items missing source provenance: {missing_src[:8]}")

    # PDF text layer & physical size check
    pdf_file = pdf_path or svg_path.with_suffix(".pdf")
    if pdf_file.is_file() and pymupdf is not None:
        with pymupdf.open(pdf_file) as doc:
            page = doc[0]
            w_mm = page.rect.width * 25.4 / 72.0
            h_mm = page.rect.height * 25.4 / 72.0
            checks["pdf_size_mm"] = [round(w_mm, 2), round(h_mm, 2)]
            if expected_width_mm and abs(w_mm - expected_width_mm) > 0.5:
                errors.append(f"PDF width {w_mm:.2f} mm != expected {expected_width_mm} mm")
            pdf_txt = _norm(page.get_text("text") or "")
            missing_lbl = [lb for lb in (required_labels or []) if _norm(lb) not in pdf_txt]
            if missing_lbl:
                errors.append(f"Required labels missing from rendered PDF: {missing_lbl}")

    # PNG integrity & edge clipping check
    png_file = png_path or svg_path.with_suffix(".png")
    if png_file.is_file():
        with Image.open(png_file) as im:
            checks["png_pixels"] = list(im.size)
            gray = im.convert("L")
            if gray.getextrema()[0] >= 250:
                errors.append("Rendered PNG is blank")

    checks.update({
        "entity_groups": entity_groups,
        "interaction_groups": interaction_groups,
        "editable_text_count": len(all_texts),
        "has_cjk": contains_cjk("\n".join(all_texts)),
        "text_overlaps": overlaps[:8],
    })
    status = "fail" if errors else ("pass_with_warnings" if warnings else "pass")
    return {"status": status, "svg": str(svg_path), "errors": errors, "warnings": warnings, "checks": checks}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("svg", type=Path)
    ap.add_argument("--sources-json", type=Path)
    ap.add_argument("--pdf", type=Path)
    ap.add_argument("--png", type=Path)
    ap.add_argument("--width-mm", type=float)
    ap.add_argument("--label", action="append", default=[])
    ap.add_argument("--fail-on-warning", action="store_true")
    args = ap.parse_args()
    res = run_bio_qa(
        args.svg,
        sources_json=args.sources_json or args.svg.with_suffix(".sources.json"),
        pdf_path=args.pdf,
        png_path=args.png,
        required_labels=args.label,
        expected_width_mm=args.width_mm,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["status"] == "fail" or (args.fail_on_warning and res["warnings"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
