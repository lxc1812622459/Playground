"""One-command scientific data chart delivery: build_chart (or existing SVG) -> PDF + 300 DPI PNG export -> render_review + chart_qa -> audit JSON."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from chart_engine import build_chart
from chart_qa import verify_chart
from render_export import export_svg
from render_review import review as review_pdf


def deliver(
    mode: str,
    src_path: Path,
    out_svg: Path,
    table_path: Path | None = None,
    width_mm: float = 175.0,
    dpi: int = 300,
    labels: list[str] | None = None,
) -> dict:
    out_svg = out_svg.resolve()
    out_dir = out_svg.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    sources_json: Path | None = None
    export_rep: dict = {}

    if mode == "config":
        if table_path is None:
            raise ValueError("Mode 'config' requires --table <data.csv|tsv|xlsx>")
        cfg = json.loads(src_path.read_text(encoding="utf-8-sig"))
        stem = cfg.get("stem", "chart")
        prov = build_chart(table_path.resolve(), src_path.resolve(), out_dir)
        gen_svg = (out_dir / f"{stem}.svg").resolve()
        gen_pdf = (out_dir / f"{stem}.pdf").resolve()
        gen_png = (out_dir / f"{stem}.png").resolve()
        sources_json = (out_dir / f"{stem}-sources.json").resolve()
        if gen_svg != out_svg:
            out_svg.write_bytes(gen_svg.read_bytes())
        if gen_pdf.is_file() and gen_pdf != out_svg.with_suffix(".pdf"):
            out_svg.with_suffix(".pdf").write_bytes(gen_pdf.read_bytes())
        if gen_png.is_file() and gen_png != out_svg.with_suffix(".png"):
            out_svg.with_suffix(".png").write_bytes(gen_png.read_bytes())
        width_mm = float(prov.get("width_mm", width_mm))
        dpi = int(prov.get("dpi", dpi))
        export_rep = {"backend": "matplotlib", "pdf": str(out_svg.with_suffix(".pdf")), "png": str(out_svg.with_suffix(".png"))}
    elif mode == "svg":
        if src_path.resolve() != out_svg:
            out_svg.write_bytes(src_path.read_bytes())
        export_rep = export_svg(
            out_svg,
            pdf_path=out_svg.with_suffix(".pdf"),
            png_path=out_svg.with_suffix(".png"),
            width_mm=width_mm,
            dpi=dpi,
        )
        cand = out_dir / f"{out_svg.stem}-sources.json"
        if cand.is_file():
            sources_json = cand
    else:
        raise ValueError(f"Unsupported mode: {mode}")

    pdf_path = out_svg.with_suffix(".pdf")
    png_path = out_svg.with_suffix(".png")
    pdf_review = review_pdf(str(pdf_path)) if pdf_path.is_file() else {"status": "unavailable"}
    if sources_json and sources_json.is_file():
        src_root = (table_path.resolve().parent if table_path else src_path.resolve().parent)
        qa_rep = verify_chart(
            sources_json,
            src_root,
            out_svg,
            required_labels=labels or [],
            expected_width_mm=width_mm,
            expected_dpi=dpi,
        )
    else:
        qa_rep = {"status": "skipped_no_sources_json", "errors": [], "warnings": []}

    audit = {
        "mode": mode,
        "svg": str(out_svg),
        "pdf": str(pdf_path) if pdf_path.is_file() else None,
        "png": str(png_path) if png_path.is_file() else None,
        "sources_json": str(sources_json) if sources_json else None,
        "export": export_rep,
        "render_review": pdf_review,
        "chart_qa": qa_rep,
    }
    out_svg.with_suffix(".audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    return audit


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=["config", "svg"], help="'config' to plot from CSV/XLSX+JSON, 'svg' to export & QA an edited/bespoke SVG")
    ap.add_argument("source", type=Path, help="Chart config JSON (mode=config) or SVG path (mode=svg)")
    ap.add_argument("out_svg", type=Path, help="Destination SVG path under /app/output")
    ap.add_argument("--table", type=Path, help="Primary data file (CSV/TSV/XLSX) for mode=config or QA")
    ap.add_argument("--width-mm", type=float, default=175.0)
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--label", action="append", default=[])
    args = ap.parse_args()
    rep = deliver(args.mode, args.source, args.out_svg, table_path=args.table, width_mm=args.width_mm, dpi=args.dpi, labels=args.label)
    print(json.dumps({
        "svg": rep["svg"],
        "pdf": rep["pdf"],
        "png": rep["png"],
        "render_review": rep["render_review"].get("status"),
        "render_issues": rep["render_review"].get("issues", [])[:8],
        "qa_status": rep["chart_qa"]["status"],
        "qa_errors": rep["chart_qa"]["errors"],
        "qa_warnings": rep["chart_qa"]["warnings"][:8],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
