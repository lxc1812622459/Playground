"""One-command Graphical Abstract delivery: build_graphical_abstract (or existing SVG) -> PDF + 300 DPI PNG export -> render_review + visual_qa -> audit JSON."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from ga_builder import build_graphical_abstract
from render_export import export_svg
from render_review import review as review_pdf
from visual_qa import run_qa


def deliver(
    mode: str,
    src_path: Path,
    out_svg: Path,
    width_mm: float = 175.0,
    dpi: int = 300,
    labels: list[str] | None = None,
) -> dict:
    out_svg = out_svg.resolve()
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    provenance_path: Path | None = None

    if mode == "plan":
        plan = json.loads(src_path.read_text(encoding="utf-8-sig"))
        root, prov = build_graphical_abstract(plan)
        ET.indent(root, space="  ")
        out_svg.write_bytes(ET.tostring(root, encoding="utf-8", xml_declaration=True))
        provenance_path = out_svg.with_suffix(".sources.json")
        provenance_path.write_text(json.dumps(prov, ensure_ascii=False, indent=2), encoding="utf-8")
    elif mode == "svg":
        if src_path.resolve() != out_svg:
            out_svg.write_bytes(src_path.read_bytes())
        cand = out_svg.with_suffix(".sources.json")
        if cand.is_file():
            provenance_path = cand
    else:
        raise ValueError(f"Unsupported mode: {mode}")

    export_rep = export_svg(
        out_svg,
        pdf_path=out_svg.with_suffix(".pdf"),
        png_path=out_svg.with_suffix(".png"),
        width_mm=width_mm,
        dpi=dpi,
    )
    pdf_path = Path(export_rep["pdf"]) if export_rep.get("pdf") else out_svg.with_suffix(".pdf")
    png_path = Path(export_rep["png"]) if export_rep.get("png") else out_svg.with_suffix(".png")
    pdf_review = review_pdf(str(pdf_path)) if pdf_path.is_file() else {"status": "unavailable"}
    qa_rep = run_qa(
        out_svg,
        pdf_path=pdf_path if pdf_path.is_file() else None,
        png_path=png_path if png_path.is_file() else None,
        required_labels=labels or [],
        expected_width_mm=width_mm,
    )
    audit = {
        "mode": mode,
        "svg": str(out_svg),
        "pdf": str(pdf_path) if pdf_path.is_file() else None,
        "png": str(png_path) if png_path.is_file() else None,
        "sources_json": str(provenance_path) if provenance_path else None,
        "export": export_rep,
        "render_review": pdf_review,
        "visual_qa": qa_rep,
    }
    out_svg.with_suffix(".audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    return audit


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=["plan", "svg"])
    ap.add_argument("source", type=Path)
    ap.add_argument("out_svg", type=Path)
    ap.add_argument("--width-mm", type=float, default=175.0)
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--label", action="append", default=[])
    args = ap.parse_args()
    rep = deliver(args.mode, args.source, args.out_svg, width_mm=args.width_mm, dpi=args.dpi, labels=args.label)
    print(json.dumps({
        "svg": rep["svg"],
        "pdf": rep["pdf"],
        "png": rep["png"],
        "render_review": rep["render_review"].get("status"),
        "render_issues": rep["render_review"].get("issues", [])[:8],
        "qa_status": rep["visual_qa"]["status"],
        "qa_errors": rep["visual_qa"]["errors"],
        "qa_warnings": rep["visual_qa"]["warnings"][:8],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
