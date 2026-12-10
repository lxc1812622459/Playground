"""Slide-by-slide PPTX revision diff, numeric/unit integrity guard, untouched-slide C14N verifier, and visual diff strip."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from lxml import etree
from PIL import Image, ImageChops, ImageDraw
from pptx import Presentation

NUM_UNIT_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:%|wt%|°C|K|MPa|kPa|nm|μm|mm|mg|mL|h|min|s|eV|GJ/tCO2|Barrer)?\b")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _slide_text(slide) -> str:
    parts = []
    for sh in slide.shapes:
        if sh.has_text_frame and sh.text.strip():
            parts.append(sh.text.strip())
        elif sh.has_table:
            for r in sh.table.rows:
                parts.append(" | ".join(c.text.strip() for c in r.cells))
    return "\n".join(parts)


def diff_decks(before_pptx: Path, after_pptx: Path, allowed_pages: list[int] | None = None, allow_numeric_change: bool = False) -> dict:
    p1 = Presentation(before_pptx)
    p2 = Presentation(after_pptx)
    allowed = set(allowed_pages) if allowed_pages else None
    n_common = min(len(p1.slides), len(p2.slides))

    changed_pages = []
    unchanged_pages = []
    unauthorized_changes = []
    numeric_deltas = []

    for idx in range(n_common):
        pno = idx + 1
        xml1 = etree.tostring(p1.slides[idx]._element, method="c14n")
        xml2 = etree.tostring(p2.slides[idx]._element, method="c14n")
        if xml1 == xml2:
            unchanged_pages.append(pno)
            continue
        t1, t2 = _slide_text(p1.slides[idx]), _slide_text(p2.slides[idx])
        nums1 = sorted(set(NUM_UNIT_RE.findall(t1)))
        nums2 = sorted(set(NUM_UNIT_RE.findall(t2)))
        removed_nums = sorted(set(nums1) - set(nums2))
        added_nums = sorted(set(nums2) - set(nums1))
        entry = {
            "page": pno,
            "layout_before": p1.slides[idx].slide_layout.name,
            "layout_after": p2.slides[idx].slide_layout.name,
            "removed_numbers": removed_nums,
            "added_numbers": added_nums,
        }
        changed_pages.append(entry)
        if allowed is not None and pno not in allowed:
            unauthorized_changes.append(f"Untargeted slide {pno} XML was modified outside allowed_pages {sorted(allowed)}")
        if (removed_nums or added_nums) and not allow_numeric_change:
            numeric_deltas.append(f"Slide {pno} numeric tokens changed: removed={removed_nums}, added={added_nums}")

    status = "fail" if unauthorized_changes else ("pass_with_warnings" if numeric_deltas else "pass")
    return {
        "status": status,
        "before_file": before_pptx.name,
        "before_sha256": sha256_file(before_pptx),
        "after_file": after_pptx.name,
        "after_sha256": sha256_file(after_pptx),
        "slide_count_before": len(p1.slides),
        "slide_count_after": len(p2.slides),
        "changed_pages": changed_pages,
        "unchanged_pages": unchanged_pages,
        "unauthorized_changes": unauthorized_changes,
        "numeric_warnings": numeric_deltas,
        "rollback_hint": f"Restore original revision by SHA-256 {sha256_file(before_pptx)[:12]}",
    }


def make_slide_diff_png(before_png: Path, after_png: Path, out_png: Path) -> dict:
    im1 = Image.open(before_png).convert("RGB")
    im2 = Image.open(after_png).convert("RGB")
    if im1.size != im2.size:
        im2 = im2.resize(im1.size, Image.Resampling.LANCZOS)
    gray = ImageChops.difference(im1, im2).convert("L")
    changed = sum(1 for px in gray.getdata() if px > 8)
    hl = im2.convert("L").convert("RGB")
    hpx, gpx = hl.load(), gray.load()
    for y in range(gray.height):
        for x in range(gray.width):
            if gpx[x, y] > 8:
                hpx[x, y] = (220, 38, 127)
    w, h = im1.size
    strip = Image.new("RGB", (w * 3 + 20, h + 28), (245, 247, 250))
    draw = ImageDraw.Draw(strip)
    strip.paste(im1, (0, 28))
    strip.paste(im2, (w + 10, 28))
    strip.paste(hl, (w * 2 + 20, 28))
    draw.text((8, 6), "BEFORE", fill=(20, 35, 50))
    draw.text((w + 18, 6), "AFTER", fill=(20, 35, 50))
    draw.text((w * 2 + 28, 6), f"DIFF ({changed} px)", fill=(180, 20, 90))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    strip.save(out_png)
    return {"diff_png": str(out_png), "changed_pixels": changed}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("pptx", help="Compare two PPTX revisions slide-by-slide")
    p1.add_argument("before_pptx", type=Path)
    p1.add_argument("after_pptx", type=Path)
    p1.add_argument("--allow-page", type=int, action="append")
    p1.add_argument("--allow-numeric-change", action="store_true")
    p1.add_argument("--out", type=Path)

    p2 = sub.add_parser("png", help="Generate Before | After | Diff PNG strip for a slide")
    p2.add_argument("before_png", type=Path)
    p2.add_argument("after_png", type=Path)
    p2.add_argument("out_png", type=Path)

    args = ap.parse_args()
    if args.cmd == "pptx":
        res = diff_decks(args.before_pptx, args.after_pptx, allowed_pages=args.allow_page, allow_numeric_change=args.allow_numeric_change)
        txt = json.dumps(res, ensure_ascii=False, indent=2)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(txt, encoding="utf-8")
        print(txt)
        if res["status"] == "fail":
            raise SystemExit(1)
    else:
        print(json.dumps(make_slide_diff_png(args.before_png, args.after_png, args.out_png), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
