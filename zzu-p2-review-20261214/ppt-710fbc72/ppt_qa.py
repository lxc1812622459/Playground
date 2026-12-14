"""Automated 12-gate QA auditor for academic PPT template fidelity, overflow, stretch, and batch consistency."""
from __future__ import annotations

import argparse
import json
import unicodedata
from pathlib import Path

from PIL import Image
from pptx import Presentation

from font_utils import estimate_wrapped_lines
from template_inspector import EMU_PER_INCH, EMU_PER_PT

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _boxes_overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int], margin_emu: int = 18000) -> bool:
    ax0, ay0, ax1, ay1 = a[0] + margin_emu, a[1] + margin_emu, a[2] - margin_emu, a[3] - margin_emu
    bx0, by0, bx1, by1 = b[0] + margin_emu, b[1] + margin_emu, b[2] - margin_emu, b[3] - margin_emu
    return ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1


def layout_signature(layout):
    """Compare inherited theme and layout content independently of package part filenames."""
    import hashlib
    from lxml import etree
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    master = layout.slide_master
    theme = master.part.part_related_by(RT.THEME)
    def canonical(part):
        xml = etree.fromstring(part.blob)
        return hashlib.sha256(etree.tostring(xml,method="c14n")).hexdigest()
    return (canonical(layout.part), canonical(master.part), canonical(theme))


def audit_deck(
    pptx_path: Path,
    template_path: Path | None = None,
    pdf_path: Path | None = None,
    png_dir: Path | None = None,
    expected_slides: int | None = None,
    required_labels_by_page: dict[int, list[str]] | None = None,
) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    prs = Presentation(pptx_path)
    sw, sh = prs.slide_width, prs.slide_height

    # Gate 1: Slide count
    if expected_slides is not None and len(prs.slides) != expected_slides:
        errors.append(f"Slide count {len(prs.slides)} differs from expected {expected_slides}")
    if len(prs.slides) == 0:
        errors.append("Deck contains 0 slides")

    # Gate 2 & 3: Template master/layout & aspect ratio fidelity
    template_layouts: set[str] = set()
    signatures = set()
    if template_path and template_path.is_file():
        tpl = Presentation(template_path)
        if abs(tpl.slide_width - sw) > 50000 or abs(tpl.slide_height - sh) > 50000:
            errors.append(
                f"Slide dimensions {[round(sw/EMU_PER_INCH,2), round(sh/EMU_PER_INCH,2)]} in "
                f"do not match template {[round(tpl.slide_width/EMU_PER_INCH,2), round(tpl.slide_height/EMU_PER_INCH,2)]} in"
            )
        for m in tpl.slide_masters:
            for ly in m.slide_layouts:
                template_layouts.add(ly.name)
                signatures.add(layout_signature(ly))

    slide_reports = []
    title_tops_in: list[float] = []
    body_fonts_seen: set[str] = set()
    footer_pages: list[int] = []
    blank_layout_count = 0

    for pno, slide in enumerate(prs.slides, start=1):
        ly_name = slide.slide_layout.name
        if "blank" in ly_name.lower() or "空白" in ly_name:
            blank_layout_count += 1
        if template_layouts and ly_name not in template_layouts:
            warnings.append(f"Slide {pno}: layout '{ly_name}' not found in target template layouts")
        elif signatures and layout_signature(slide.slide_layout) not in signatures:
            warnings.append(f"Slide {pno}: same layout name but different layout, master or theme XML; verify template inheritance")

        content_boxes: list[tuple[str, tuple[int, int, int, int]]] = []
        s_overlaps = []
        s_clipping = []
        s_overflow = []
        s_stretch = []
        has_footer = False

        for shape in slide.shapes:
            x0, y0 = shape.left, shape.top
            x1, y1 = shape.left + shape.width, shape.top + shape.height
            # Skip full-slide decorative background rectangles from overlap checks
            is_bg = shape.width >= sw * 0.96 and shape.height >= sh * 0.96

            # Gate 4: Boundary clipping
            tol = int(EMU_PER_INCH * 0.08)
            if not is_bg and (x0 < -tol or y0 < -tol or x1 > sw + tol or y1 > sh + tol):
                s_clipping.append(f"shape '{shape.name}' exceeds slide boundary")

            is_footer_shape = (
                (shape.is_placeholder and any(k in str(shape.placeholder_format.type) for k in ("FOOTER", "SLIDE_NUMBER", "DATE")))
                or shape.name in {"TemplateFooter", "TemplateSlideNumber"}
                or (y0 >= sh * 0.89 and shape.height <= sh * 0.11)
            )
            if is_footer_shape:
                has_footer = True

            if shape.has_text_frame:
                txt = shape.text.strip()
                if not txt:
                    continue
                if shape.is_placeholder and "TITLE" in str(shape.placeholder_format.type) and "SUBTITLE" not in str(shape.placeholder_format.type) and pno > 1:
                    title_tops_in.append(round(y0 / EMU_PER_INCH, 2))
                # Gate 6: Readability floor & CJK-aware overflow check
                sizes = [r.font.size.pt for p in shape.text_frame.paragraphs for r in p.runs if r.font.size is not None]
                min_sz = min(sizes) if sizes else 14.0
                for p in shape.text_frame.paragraphs:
                    for r in p.runs:
                        if r.font.name and not is_footer_shape:
                            body_fonts_seen.add(r.font.name)
                if not is_footer_shape:
                    if min_sz < 9.0:
                        errors.append(f"Slide {pno} '{shape.name}': unreadable font size {min_sz:.1f}pt (<9pt)")
                    elif min_sz < 10.5:
                        warnings.append(f"Slide {pno} '{shape.name}': small body font {min_sz:.1f}pt (<10.5pt)")
                    w_pt = max(40.0, shape.width / EMU_PER_PT - 12.0)
                    h_pt = max(18.0, shape.height / EMU_PER_PT - 6.0)
                    est_h = 0.0
                    for p in shape.text_frame.paragraphs:
                        ptxt = p.text.strip()
                        if not ptxt:
                            continue
                        p_sizes = [r.font.size.pt for r in p.runs if r.font.size is not None]
                        fpt = max(p_sizes) if p_sizes else min_sz
                        lines = estimate_wrapped_lines(ptxt, max(36.0, w_pt - p.level * 18.0), fpt)
                        est_h += lines * (fpt * 1.24) + 3.0
                    if est_h > h_pt * 1.18:
                        s_overflow.append(f"'{shape.name}' est_h={est_h:.0f}pt > box_h={h_pt:.0f}pt")
                if not is_bg:
                    content_boxes.append((shape.name, (x0, y0, x1, y1)))

            elif hasattr(shape, "image"):
                # Gate 7: Image aspect-ratio distortion check
                try:
                    iw, ih = shape.image.size
                    nat = iw / max(1, ih)
                    ren = shape.width / max(1, shape.height)
                    distort = abs(ren / nat - 1.0)
                    if distort > 0.03:
                        s_stretch.append(f"'{shape.name}' stretched by {distort:.1%} (native {iw}x{ih})")
                except Exception:
                    pass
                if not is_bg:
                    content_boxes.append((shape.name, (x0, y0, x1, y1)))

            elif shape.has_table or shape.has_chart:
                if not is_bg:
                    content_boxes.append((shape.name, (x0, y0, x1, y1)))

        # Gate 5: Shape-vs-shape overlap check
        for i in range(len(content_boxes)):
            for j in range(i + 1, len(content_boxes)):
                if _boxes_overlap(content_boxes[i][1], content_boxes[j][1]):
                    s_overlaps.append(f"'{content_boxes[i][0]}' overlaps '{content_boxes[j][0]}'")

        if has_footer:
            footer_pages.append(pno)
        if s_clipping:
            warnings.append(f"Slide {pno} boundary clipping: {s_clipping[:4]}")
        if s_overlaps:
            warnings.append(f"Slide {pno} shape overlaps: {s_overlaps[:4]}")
        if s_overflow:
            warnings.append(f"Slide {pno} text overflow risk: {s_overflow[:4]}")
        if s_stretch:
            errors.append(f"Slide {pno} image distortion: {s_stretch[:4]}")

        notes_len = len(slide.notes_slide.notes_text_frame.text.strip()) if (slide.has_notes_slide and slide.notes_slide.notes_text_frame) else 0
        slide_reports.append({
            "page": pno,
            "layout": ly_name,
            "has_footer": has_footer,
            "notes_chars": notes_len,
            "clipping": s_clipping,
            "overlaps": s_overlaps,
            "overflow": s_overflow,
            "stretch": s_stretch,
        })

    # Gate 8: Batch consistency across entire deck
    if len(prs.slides) >= 4 and blank_layout_count > len(prs.slides) * 0.5:
        warnings.append(f"{blank_layout_count}/{len(prs.slides)} slides use Blank layout; prefer template master layouts")
    if len(title_tops_in) >= 2 and (max(title_tops_in) - min(title_tops_in)) > 0.35:
        warnings.append(f"Inconsistent title top Y across content slides: {title_tops_in} in")
    if len(body_fonts_seen) > 3:
        warnings.append(f"Too many distinct font families across deck ({len(body_fonts_seen)}): {sorted(body_fonts_seen)[:6]}")
    if footer_pages and len(prs.slides) >= 3 and len(footer_pages) < len(prs.slides) - 1:
        warnings.append(f"Partial footer coverage: only slides {footer_pages} have footers out of {len(prs.slides)}")

    # Gate 10 & 11: PDF parity & required labels
    pdf_info = {}
    if pdf_path and pdf_path.is_file() and pymupdf is not None:
        with pymupdf.open(pdf_path) as doc:
            pdf_info["page_count"] = len(doc)
            if len(doc) != len(prs.slides):
                errors.append(f"PDF page count ({len(doc)}) != PPTX slide count ({len(prs.slides)})")
            missing_by_page = {}
            for pno, labels in (required_labels_by_page or {}).items():
                if 1 <= pno <= len(doc):
                    txt = _norm(doc[pno - 1].get_text("text") or "")
                    miss = [lb for lb in labels if _norm(lb) not in txt]
                    if miss:
                        missing_by_page[pno] = miss
            if missing_by_page:
                errors.append(f"Required labels missing from rendered PDF: {missing_by_page}")
            pdf_info["missing_labels"] = missing_by_page
    elif required_labels_by_page:
        # Fallback check against PPTX native text
        missing_by_page = {}
        for pno, labels in required_labels_by_page.items():
            if 1 <= pno <= len(prs.slides):
                stxt = _norm(" ".join(s.text for s in prs.slides[pno - 1].shapes if s.has_text_frame))
                miss = [lb for lb in labels if _norm(lb) not in stxt]
                if miss:
                    missing_by_page[pno] = miss
        if missing_by_page:
            errors.append(f"Required labels missing from PPTX slide text: {missing_by_page}")

    # Gate 12: Rendered PNG blank check
    png_checked = 0
    if png_dir and png_dir.is_dir():
        for png in sorted(png_dir.glob("slide-*.png")):
            png_checked += 1
            with Image.open(png) as im:
                gmin, _ = im.convert("L").getextrema()
                if gmin >= 250:
                    errors.append(f"Rendered slide PNG appears blank: {png.name}")

    status = "fail" if errors else ("pass_with_warnings" if warnings else "pass")
    return {
        "status": status,
        "pptx": str(pptx_path),
        "slide_count": len(prs.slides),
        "slide_size_in": [round(sw / EMU_PER_INCH, 3), round(sh / EMU_PER_INCH, 3)],
        "fonts_used": sorted(body_fonts_seen),
        "footer_slides": footer_pages,
        "pdf_parity": pdf_info,
        "png_checked": png_checked,
        "errors": errors,
        "warnings": warnings,
        "slides": slide_reports,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pptx", type=Path)
    ap.add_argument("--template", type=Path)
    ap.add_argument("--pdf", type=Path)
    ap.add_argument("--png-dir", type=Path)
    ap.add_argument("--expected-slides", type=int)
    ap.add_argument("--sources-json", type=Path, help="Optional .sources.json with per-page required_labels")
    ap.add_argument("--fail-on-warning", action="store_true")
    args = ap.parse_args()

    req_labels: dict[int, list[str]] = {}
    if args.sources_json and args.sources_json.is_file():
        meta = json.loads(args.sources_json.read_text(encoding="utf-8-sig"))
        for pg in meta.get("pages", []):
            if pg.get("required_labels"):
                req_labels[int(pg["page"])] = list(pg["required_labels"])

    res = audit_deck(
        args.pptx,
        template_path=args.template,
        pdf_path=args.pdf,
        png_dir=args.png_dir,
        expected_slides=args.expected_slides,
        required_labels_by_page=req_labels or None,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["status"] == "fail" or (args.fail_on_warning and res["warnings"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
