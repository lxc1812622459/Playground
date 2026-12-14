"""14-gate Paper-to-Academic-PPT QA auditor: figure citation grounding, anti-prose-dump, non-duplicating speaker notes, and template/render checks."""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path

from PIL import Image
from pptx import Presentation

from font_utils import contains_cjk, estimate_wrapped_lines
from paper_extractor import normalize_ref_label
from template_inspector import EMU_PER_INCH, EMU_PER_PT

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None

REF_CITE_RE = re.compile(r"\b(Fig(?:ure|\.)?|Table|Scheme)\s*([S]?\d+)(?:[A-Za-z])?\b|(图|表)\s*(\d+)", re.IGNORECASE)


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _tokenize(text: str) -> set[str]:
    low = _norm(text).lower()
    words = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", low)
    return {w for w in words if len(w) > 1 or ("\u4e00" <= w <= "\u9fff")}


def _extract_citations(text: str) -> set[str]:
    found: set[str] = set()
    for m in REF_CITE_RE.finditer(text):
        if m.group(1) and m.group(2):
            found.add(normalize_ref_label(m.group(1), m.group(2)))
        elif m.group(3) and m.group(4):
            found.add(f"{m.group(3)} {m.group(4)}")
    return found


def _boxes_overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int], margin: int = 18000) -> bool:
    return a[0] + margin < b[2] - margin and b[0] + margin < a[2] - margin and a[1] + margin < b[3] - margin and b[1] + margin < a[3] - margin


def audit_paper_deck(
    pptx_path: Path,
    paper_index_path: Path | None = None,
    template_path: Path | None = None,
    sources_json_path: Path | None = None,
    pdf_path: Path | None = None,
    png_dir: Path | None = None,
    expected_slides: int | None = None,
    max_seconds: float | None = None,
) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    prs = Presentation(pptx_path)
    sw, sh = prs.slide_width, prs.slide_height

    if expected_slides is not None and len(prs.slides) != expected_slides:
        errors.append(f"Slide count {len(prs.slides)} != expected {expected_slides}")
    if len(prs.slides) == 0:
        errors.append("Presentation has 0 slides")

    # Template dimension & layout fidelity
    if template_path and template_path.is_file():
        tpl = Presentation(template_path)
        if abs(tpl.slide_width - sw) > 50000 or abs(tpl.slide_height - sh) > 50000:
            errors.append("Deck dimensions do not match target template")

    # Load known paper figure/table labels for phantom-citation detection
    known_paper_refs: set[str] = set()
    if paper_index_path and paper_index_path.is_file():
        idx_data = json.loads(paper_index_path.read_text(encoding="utf-8-sig"))
        for entry in idx_data.get("paper_figure_index", idx_data.get("figures_and_tables", [])):
            # Normalize base label (e.g., 'Fig. 2a' -> 'Fig. 2')
            lbl = entry.get("label", "")
            known_paper_refs.add(lbl)
            m = re.match(r"^(Fig\.|Table|Scheme|图|表)\s*([S]?\d+)", lbl)
            if m:
                known_paper_refs.add(f"{m.group(1)} {m.group(2)}")

    slide_reports = []
    notes_missing = []
    notes_duplicated = []
    prose_dumps = []
    phantom_citations = []

    for pno, slide in enumerate(prs.slides, start=1):
        boxes = []
        slide_texts = []
        s_overlaps = []
        s_stretch = []
        s_overflow = []

        for shape in slide.shapes:
            is_bg = shape.width >= sw * 0.96 and shape.height >= sh * 0.96
            is_footer = shape.name in {"TemplateFooter", "TemplateSlideNumber"} or (shape.top >= sh * 0.89 and shape.height <= sh * 0.11)
            box = (shape.left, shape.top, shape.left + shape.width, shape.top + shape.height)

            if shape.has_text_frame:
                txt = shape.text.strip()
                if not txt:
                    continue
                if not is_footer:
                    slide_texts.append(txt)
                    sizes = [r.font.size.pt for p in shape.text_frame.paragraphs for r in p.runs if r.font.size is not None]
                    min_sz = min(sizes) if sizes else 14.0
                    if min_sz < 9.0:
                        errors.append(f"Slide {pno} '{shape.name}': unreadable font {min_sz:.1f}pt (<9pt)")
                    elif min_sz < 10.5:
                        warnings.append(f"Slide {pno} '{shape.name}': small font {min_sz:.1f}pt (<10.5pt)")
                    # Anti-prose-dump check per bullet
                    for p in shape.text_frame.paragraphs:
                        pt = p.text.strip()
                        if not pt:
                            continue
                        if contains_cjk(pt):
                            if len(pt) > 95:
                                prose_dumps.append(f"Slide {pno}: overly long CJK bullet ({len(pt)} chars)")
                        else:
                            wc = len(pt.split())
                            if wc > 45:
                                prose_dumps.append(f"Slide {pno}: overly long English bullet ({wc} words)")
                    # CJK-aware overflow check
                    w_pt = max(40.0, shape.width / EMU_PER_PT - 12.0)
                    h_pt = max(18.0, shape.height / EMU_PER_PT - 6.0)
                    est_h = sum(
                        estimate_wrapped_lines(p.text.strip(), max(36.0, w_pt - p.level * 18.0), min_sz) * (min_sz * 1.24) + 3.0
                        for p in shape.text_frame.paragraphs
                        if p.text.strip()
                    )
                    if est_h > h_pt * 1.18:
                        s_overflow.append(f"'{shape.name}' est_h={est_h:.0f}pt > box_h={h_pt:.0f}pt")
                if not is_bg and not is_footer:
                    boxes.append((shape.name, box))
            elif hasattr(shape, "image"):
                try:
                    iw, ih = shape.image.size
                    distort = abs((shape.width / max(1, shape.height)) / (iw / max(1, ih)) - 1.0)
                    if distort > 0.03:
                        s_stretch.append(f"'{shape.name}' stretched {distort:.1%}")
                except Exception:
                    pass
                if not is_bg:
                    boxes.append((shape.name, box))
            elif shape.has_table or shape.has_chart:
                if not is_bg:
                    boxes.append((shape.name, box))

        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                if _boxes_overlap(boxes[i][1], boxes[j][1]):
                    s_overlaps.append(f"'{boxes[i][0]}' overlaps '{boxes[j][0]}'")

        full_slide_text = "\n".join(slide_texts)

        # Gate: Figure/Table citation grounding against paper index
        cites = _extract_citations(full_slide_text)
        if known_paper_refs:
            for c in sorted(cites):
                if c not in known_paper_refs:
                    phantom_citations.append(f"Slide {pno}: cites '{c}' not found in paper figure/table index {sorted(known_paper_refs)[:10]}")

        # Gate: Speaker notes presence & non-duplication
        notes = slide.notes_slide.notes_text_frame.text.strip() if (slide.has_notes_slide and slide.notes_slide.notes_text_frame) else ""
        sim = 0.0
        if not notes:
            notes_missing.append(pno)
        else:
            t_slide = _tokenize(full_slide_text)
            t_notes = _tokenize(notes)
            if t_slide and t_notes:
                sim = len(t_slide & t_notes) / max(1, len(t_slide | t_notes))
                if sim > 0.72:
                    notes_duplicated.append(f"Slide {pno}: notes overlap slide text by {sim:.0%} (add transitions/caveats instead of repeating bullets)")

        if s_stretch:
            errors.append(f"Slide {pno} image distortion: {s_stretch}")
        if s_overlaps:
            warnings.append(f"Slide {pno} overlaps: {s_overlaps[:4]}")
        if s_overflow:
            warnings.append(f"Slide {pno} text overflow risk: {s_overflow[:4]}")

        slide_reports.append({
            "page": pno,
            "citations": sorted(cites),
            "notes_chars": len(notes),
            "notes_slide_similarity": round(sim, 3),
            "overlaps": s_overlaps,
            "overflow": s_overflow,
            "stretch": s_stretch,
        })

    if phantom_citations:
        errors.extend(phantom_citations)
    if notes_duplicated:
        warnings.extend(notes_duplicated)
    if notes_missing:
        warnings.append(f"Slides missing speaker notes: {notes_missing}")
    if prose_dumps:
        warnings.extend(prose_dumps[:6])

    # Sources & storyline coverage & timing budget check
    req_labels_by_page: dict[int, list[str]] = {}
    if sources_json_path and sources_json_path.is_file():
        meta = json.loads(sources_json_path.read_text(encoding="utf-8-sig"))
        roles = {p.get("role", "") for p in meta.get("pages", [])}
        if len(meta.get("pages", [])) >= 4 and not ({"results", "conclusion"} & roles):
            warnings.append(f"Storyline roles {sorted(roles)} may be missing results/conclusion slides")
        for pg in meta.get("pages", []):
            page_number = pg.get("page",0)
            if not 1 <= page_number <= len(prs.slides):
                errors.append(f"Invalid mapped page {page_number}")
                continue
            for fact in pg.get("facts",[]):
                page = prs.slides[page_number-1]
                visible = [s.text for s in page.shapes if s.has_text_frame]
                visible.extend(c.text for s in page.shapes if s.has_table for c in s.table.iter_cells())
                from fact_check import contains,in_table
                if fact.get("table_cell") and not in_table(page,fact["table_cell"],fact["literal"]):
                    errors.append(f"Slide {page_number}: wrong or ambiguous fact cell {fact['table_cell']}")
                if fact["source"] not in pg["sources"] or not any(contains(t,fact["literal"]) for t in visible):
                    errors.append(f"Slide {page_number}: cited fact missing from native text or table: {fact['literal']}")
            if not pg.get("claim") or not pg.get("sources"):
                errors.append(f"Slide {pg.get('page')} missing claim or source provenance in .sources.json")
            if pg.get("required_labels"):
                req_labels_by_page[int(pg["page"])] = list(pg["required_labels"])
        if max_seconds is not None and meta.get("planned_seconds", 0) > max_seconds:
            errors.append(f"Planned speaking time {meta['planned_seconds']}s exceeds {max_seconds}s")

    # PDF parity & required label check
    if pdf_path and pdf_path.is_file() and pymupdf is not None:
        with pymupdf.open(pdf_path) as doc:
            if len(doc) != len(prs.slides):
                errors.append(f"PDF page count {len(doc)} != PPTX slide count {len(prs.slides)}")
            for pno, labels in req_labels_by_page.items():
                if 1 <= pno <= len(doc):
                    ptxt = _norm(doc[pno - 1].get_text("text") or "")
                    from fact_check import contains
                    miss = [lb for lb in labels if not contains(doc[pno-1].get_text(),lb)]
                    if miss:
                        errors.append(f"Slide {pno} missing required PDF labels: {miss}")

    if png_dir and png_dir.is_dir():
        for png in sorted(png_dir.glob("slide-*.png")):
            with Image.open(png) as im:
                if im.convert("L").getextrema()[0] >= 250:
                    errors.append(f"Blank slide PNG: {png.name}")

    status = "fail" if errors else ("pass_with_warnings" if warnings else "pass")
    return {
        "status": status,
        "pptx": str(pptx_path),
        "slide_count": len(prs.slides),
        "known_paper_refs": sorted(known_paper_refs),
        "errors": errors,
        "warnings": warnings,
        "slides": slide_reports,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pptx", type=Path)
    ap.add_argument("--paper-index", type=Path)
    ap.add_argument("--template", type=Path)
    ap.add_argument("--sources-json", type=Path)
    ap.add_argument("--pdf", type=Path)
    ap.add_argument("--png-dir", type=Path)
    ap.add_argument("--expected-slides", type=int)
    ap.add_argument("--max-seconds", type=float)
    ap.add_argument("--fail-on-warning", action="store_true")
    args = ap.parse_args()
    res = audit_paper_deck(
        args.pptx,
        paper_index_path=args.paper_index,
        template_path=args.template,
        sources_json_path=args.sources_json or args.pptx.with_suffix(".sources.json"),
        pdf_path=args.pdf,
        png_dir=args.png_dir,
        expected_slides=args.expected_slides,
        max_seconds=args.max_seconds,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["status"] == "fail" or (args.fail_on_warning and res["warnings"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
