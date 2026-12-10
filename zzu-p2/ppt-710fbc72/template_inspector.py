"""Deep PowerPoint template and deck analyzer: masters, layouts, theme colors/fonts, placeholders, and slide inventory."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from lxml import etree
from pptx import Presentation

A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
EMU_PER_INCH = 914400.0
EMU_PER_PT = 12700.0


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _extract_theme(master) -> dict:
    colors: dict[str, str] = {}
    fonts: dict[str, dict[str, str]] = {"major": {}, "minor": {}}
    try:
        for rel in master.part.rels.values():
            if "theme" in rel.reltype.lower():
                root = etree.fromstring(rel.target_part.blob)
                clr = root.find(f".//{A_NS}clrScheme")
                if clr is not None:
                    for child in clr:
                        name = child.tag.split("}")[-1]
                        srgb = child.find(f"{A_NS}srgbClr")
                        sys_clr = child.find(f"{A_NS}sysClr")
                        if srgb is not None and srgb.get("val"):
                            colors[name] = "#" + srgb.get("val")
                        elif sys_clr is not None and sys_clr.get("lastClr"):
                            colors[name] = "#" + sys_clr.get("lastClr")
                fscheme = root.find(f".//{A_NS}fontScheme")
                if fscheme is not None:
                    for bucket, tag in (("major", "majorFont"), ("minor", "minorFont")):
                        node = fscheme.find(f"{A_NS}{tag}")
                        if node is not None:
                            for kind in ("latin", "ea", "cs"):
                                sub = node.find(f"{A_NS}{kind}")
                                if sub is not None and sub.get("typeface"):
                                    fonts[bucket][kind] = sub.get("typeface")
                break
    except Exception:
        pass
    return {"colors": colors, "fonts": fonts}


def _aspect_label(w_in: float, h_in: float) -> str:
    ratio = w_in / max(1e-6, h_in)
    if abs(ratio - 16.0 / 9.0) < 0.04:
        return "16:9"
    if abs(ratio - 4.0 / 3.0) < 0.04:
        return "4:3"
    if abs(ratio - 16.0 / 10.0) < 0.04:
        return "16:10"
    return f"{ratio:.2f}:1"


def inspect_pptx(path: Path) -> dict:
    prs = Presentation(path)
    w_in = round(prs.slide_width / EMU_PER_INCH, 3)
    h_in = round(prs.slide_height / EMU_PER_INCH, 3)

    masters = []
    for m_idx, master in enumerate(prs.slide_masters):
        layouts = []
        for l_idx, layout in enumerate(master.slide_layouts):
            phs = []
            for ph in layout.placeholders:
                phs.append({
                    "idx": ph.placeholder_format.idx,
                    "type": str(ph.placeholder_format.type),
                    "name": ph.name,
                    "left_in": round(ph.left / EMU_PER_INCH, 2),
                    "top_in": round(ph.top / EMU_PER_INCH, 2),
                    "width_in": round(ph.width / EMU_PER_INCH, 2),
                    "height_in": round(ph.height / EMU_PER_INCH, 2),
                })
            layouts.append({
                "master": m_idx,
                "layout": l_idx,
                "name": layout.name,
                "placeholder_count": len(phs),
                "placeholders": phs,
            })
        masters.append({
            "master": m_idx,
            "name": master.name,
            "theme": _extract_theme(master),
            "layouts": layouts,
        })

    slides = []
    for s_idx, slide in enumerate(prs.slides, start=1):
        shapes = []
        for sh in slide.shapes:
            item: dict = {
                "shape_id": sh.shape_id,
                "name": sh.name,
                "is_placeholder": bool(sh.is_placeholder),
                "placeholder_idx": sh.placeholder_format.idx if sh.is_placeholder else None,
                "left_in": round(sh.left / EMU_PER_INCH, 2),
                "top_in": round(sh.top / EMU_PER_INCH, 2),
                "width_in": round(sh.width / EMU_PER_INCH, 2),
                "height_in": round(sh.height / EMU_PER_INCH, 2),
            }
            if sh.has_text_frame:
                item["kind"] = "text"
                item["text"] = sh.text[:220]
                item["paragraph_count"] = len(sh.text_frame.paragraphs)
                sizes = [
                    round(r.font.size.pt, 1)
                    for p in sh.text_frame.paragraphs
                    for r in p.runs
                    if r.font.size is not None
                ]
                item["font_sizes_pt"] = sorted(set(sizes))
            elif sh.has_table:
                tbl = sh.table
                item["kind"] = "table"
                item["rows"] = len(tbl.rows)
                item["cols"] = len(tbl.columns)
                item["has_merged_cells"] = any(c.is_merge_origin or c.is_spanned for c in tbl.iter_cells())
            elif sh.has_chart:
                item["kind"] = "chart"
                item["chart_type"] = str(sh.chart.chart_type)
            elif hasattr(sh, "image"):
                try:
                    iw, ih = sh.image.size
                    item["kind"] = "image"
                    item["image_ext"] = sh.image.ext
                    item["native_px"] = [iw, ih]
                    item["aspect_distortion"] = round(
                        abs((sh.width / max(1, sh.height)) / (iw / max(1, ih)) - 1.0), 4
                    )
                except Exception:
                    item["kind"] = "shape"
            else:
                item["kind"] = "shape"
            shapes.append(item)

        notes = ""
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            notes = slide.notes_slide.notes_text_frame.text.strip()
        slides.append({
            "page": s_idx,
            "layout": slide.slide_layout.name,
            "shape_count": len(shapes),
            "has_notes": bool(notes),
            "notes_preview": notes[:160],
            "shapes": shapes,
        })

    return {
        "file": path.name,
        "sha256": sha256_file(path),
        "slide_size_in": [w_in, h_in],
        "slide_size_emu": [prs.slide_width, prs.slide_height],
        "aspect_ratio": _aspect_label(w_in, h_in),
        "master_count": len(masters),
        "slide_count": len(slides),
        "masters": masters,
        "slides": slides,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pptx", type=Path, help="Template or starting deck .pptx file")
    ap.add_argument("--out", type=Path, help="Optional JSON output file")
    args = ap.parse_args()
    data = inspect_pptx(args.pptx)
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
