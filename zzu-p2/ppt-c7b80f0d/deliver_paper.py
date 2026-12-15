"""One-command Paper-to-PPT delivery: build_deck -> PDF + 150 DPI PNG + contact_sheet -> render_review + paper_qa + fact_check -> audit JSON."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from deck_adapter import build_deck
from fact_check import contains as fact_contains, normalize as fact_norm
from paper_qa import audit_paper_deck
from ppt_render import render_deck
from render_review import review as review_pdf
from talk_planner import audit_talk_plan, export_talk_artifacts

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


def deliver(
    plan_path: Path,
    material_root: Path,
    output_pptx: Path,
    paper_index: Path | None = None,
    template_path: Path | None = None,
    dpi: int = 150,
) -> dict:
    plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
    output_pptx = output_pptx.resolve()
    out_dir = output_pptx.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    talk_rep = audit_talk_plan(plan)
    export_talk_artifacts(plan, talk_rep, out_dir)
    manifest = build_deck(plan, material_root.resolve(), output_pptx)
    render_rep = render_deck(output_pptx, out_dir, dpi=dpi)

    tpl = template_path
    if tpl is None and plan.get("base"):
        cand = (material_root / plan["base"]).resolve()
        if cand.is_file():
            tpl = cand

    pdf_path = Path(render_rep["pdf"]) if render_rep.get("pdf") else None
    qa_rep = audit_paper_deck(
        output_pptx,
        paper_index_path=paper_index if (paper_index and paper_index.is_file()) else None,
        template_path=tpl,
        sources_json_path=output_pptx.with_suffix(".sources.json"),
        pdf_path=pdf_path if (pdf_path and pdf_path.is_file()) else None,
        png_dir=out_dir if render_rep.get("preview_status") == "rendered" else None,
        expected_slides=plan.get("slide_count"),
        max_seconds=plan.get("max_seconds"),
    )

    fact_misses: list[str] = []
    req_by_page = {p["page"]: p.get("required_labels", []) for p in manifest.get("pages", []) if p.get("required_labels")}
    if pdf_path and pdf_path.is_file() and pymupdf is not None and req_by_page:
        with pymupdf.open(pdf_path) as doc:
            for pno, labels in req_by_page.items():
                if 1 <= pno <= len(doc):
                    raw = doc[pno - 1].get_text("text") or ""
                    norm_txt = fact_norm(raw)
                    for lbl in labels:
                        if not (fact_contains(raw, lbl) or fact_norm(lbl) in norm_txt):
                            fact_misses.append(f"Slide {pno}: missing/mismatched '{lbl}'")

    pdf_review = review_pdf(str(pdf_path)) if (pdf_path and pdf_path.is_file()) else {"status": "unavailable"}
    audit = {
        "case_id": plan.get("case_id", ""),
        "pptx": str(output_pptx),
        "pdf": str(pdf_path) if (pdf_path and pdf_path.is_file()) else None,
        "contact_sheet": render_rep.get("contact_sheet"),
        "talk_outline": str(out_dir / "talk_outline.md"),
        "slide_pngs": render_rep.get("slide_pngs", []),
        "base_slides_cleared": manifest.get("base_slides_cleared", 0),
        "talk_pacing": talk_rep,
        "fonts_applied": manifest.get("fonts_applied"),
        "font_substitutions": manifest.get("font_substitutions", []),
        "render": render_rep,
        "render_review": pdf_review,
        "paper_qa": qa_rep,
        "fact_misses": fact_misses,
        "warnings": manifest.get("warnings", []),
        "uncertainties": manifest.get("uncertainties", []),
    }
    output_pptx.with_suffix(".audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    return audit


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan", type=Path)
    ap.add_argument("material_root", type=Path)
    ap.add_argument("output_pptx", type=Path)
    ap.add_argument("--paper-index", type=Path)
    ap.add_argument("--template", type=Path)
    ap.add_argument("--dpi", type=int, default=150)
    args = ap.parse_args()
    rep = deliver(args.plan, args.material_root, args.output_pptx, paper_index=args.paper_index, template_path=args.template, dpi=args.dpi)
    print(json.dumps({
        "pptx": rep["pptx"],
        "pdf": rep["pdf"],
        "contact_sheet": rep["contact_sheet"],
        "talk_outline": rep["talk_outline"],
        "slides": len(rep.get("slide_pngs", [])) or rep["paper_qa"].get("slide_count"),
        "base_slides_cleared": rep["base_slides_cleared"],
        "talk_status": rep["talk_pacing"].get("status"),
        "talk_warnings": rep["talk_pacing"].get("warnings", [])[:5],
        "render_status": rep["render"].get("preview_status"),
        "render_review": rep["render_review"].get("status"),
        "render_issues": rep["render_review"].get("issues", [])[:8],
        "qa_status": rep["paper_qa"]["status"],
        "qa_errors": rep["paper_qa"]["errors"],
        "qa_warnings": rep["paper_qa"]["warnings"][:8],
        "fact_misses": rep["fact_misses"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
