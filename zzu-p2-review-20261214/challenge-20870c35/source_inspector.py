"""Multi-format primary material inspector for academic PPT adaptation cases (PPTX, PDF, XLSX, CSV, DOCX, TXT/MD)."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

from template_inspector import inspect_pptx

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect_pdf(path: Path, preview_dir: Path | None = None, dpi: int = 150, max_pages: int = 15) -> dict:
    if pymupdf is None:
        return {"type": "pdf", "file": path.name, "error": "PyMuPDF not installed"}
    info: dict = {"type": "pdf", "file": path.name, "sha256": sha256_file(path), "pages": []}
    cap_re = re.compile(r"^\s*(Fig(?:ure|\.)?|Table|Scheme|图|表)\s*[\dA-Za-z\-]+", re.IGNORECASE)
    with pymupdf.open(path) as doc:
        info["page_count"] = len(doc)
        for idx, page in enumerate(doc):
            if idx >= max_pages:
                info["truncated_pages"] = len(doc) - max_pages
                break
            text = page.get_text("text") or ""
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            entry = {
                "page": idx + 1,
                "size_pt": [round(page.rect.width, 1), round(page.rect.height, 1)],
                "char_count": len(text),
                "image_count": len(page.get_images(full=True)),
                "captions": [ln for ln in lines if cap_re.match(ln)][:8],
                "text_excerpt": "\n".join(lines[:30])[:2000],
            }
            if preview_dir is not None:
                preview_dir.mkdir(parents=True, exist_ok=True)
                out_png = preview_dir / f"{path.stem}_p{idx + 1}.png"
                page.get_pixmap(dpi=dpi, alpha=False).save(out_png)
                entry["preview_png"] = str(out_png)
            info["pages"].append(entry)
    return info


def inspect_tabular(path: Path) -> dict:
    ext = path.suffix.lower()
    if ext == ".xlsx":
        try:
            from openpyxl import load_workbook
        except ImportError:
            return {"type": "xlsx", "file": path.name, "error": "openpyxl not installed"}
        wb_v = load_workbook(path, read_only=True, data_only=True)
        wb_r = load_workbook(path, read_only=True, data_only=False)
        sheets = []
        try:
            for name in wb_v.sheetnames:
                rv = list(wb_v[name].iter_rows(max_row=20, values_only=True))
                rr = list(wb_r[name].iter_rows(max_row=20, values_only=True))
                uncached = []
                for ri, (row_v, row_r) in enumerate(zip(rv, rr), 1):
                    for ci, (cv, cr) in enumerate(zip(row_v, row_r), 1):
                        if isinstance(cr, str) and cr.startswith("=") and cv is None:
                            uncached.append(f"R{ri}C{ci}:{cr}")
                sheets.append({
                    "sheet": name,
                    "preview_rows": [["" if c is None else str(c) for c in row[:10]] for row in rv[:8]],
                    "uncached_formulas": uncached[:12],
                })
        finally:
            wb_v.close()
            wb_r.close()
        return {"type": "xlsx", "file": path.name, "sha256": sha256_file(path), "sheets": sheets}

    delim = "\t" if ext == ".tsv" else ","
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=delim))
    return {
        "type": ext.lstrip("."),
        "file": path.name,
        "sha256": sha256_file(path),
        "row_count": max(0, len(rows) - 1),
        "headers": rows[0] if rows else [],
        "sample_rows": rows[1:6],
    }


def inspect_docx(path: Path) -> dict:
    try:
        from docx import Document
    except ImportError:
        return {"type": "docx", "file": path.name, "error": "python-docx not installed"}
    doc = Document(path)
    paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    tables = [[[c.text.strip() for c in r.cells] for r in t.rows[:8]] for t in doc.tables[:5]]
    return {
        "type": "docx",
        "file": path.name,
        "sha256": sha256_file(path),
        "paragraph_count": len(paras),
        "paragraphs_preview": paras[:20],
        "table_count": len(doc.tables),
        "tables_preview": tables,
    }


def inspect_directory(input_dir: Path, preview_dir: Path | None = None, dpi: int = 150) -> dict:
    report: dict = {"input_root": str(input_dir), "files": []}
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(input_dir)).replace("\\", "/")
        ext = p.suffix.lower()
        try:
            if ext == ".pptx":
                item = inspect_pptx(p)
                item["type"] = "pptx"
            elif ext == ".pdf":
                item = inspect_pdf(p, preview_dir=preview_dir, dpi=dpi)
            elif ext in {".csv", ".tsv", ".xlsx"}:
                item = inspect_tabular(p)
            elif ext == ".docx":
                item = inspect_docx(p)
            elif ext in {".txt", ".md", ".json", ".yaml", ".yml"}:
                lines = p.read_text(encoding="utf-8-sig", errors="replace").splitlines()
                item = {
                    "type": ext.lstrip("."),
                    "file": p.name,
                    "sha256": sha256_file(p),
                    "line_count": len(lines),
                    "preview": "\n".join(f"{i+1}: {ln}" for i, ln in enumerate(lines[:45]))[:2600],
                }
            else:
                item = {"type": ext.lstrip(".") or "binary", "file": p.name, "size_bytes": p.stat().st_size}
            item["relative_path"] = rel
        except Exception as exc:
            item = {"relative_path": rel, "error": str(exc)}
        report["files"].append(item)

    case_json = input_dir / "case.json"
    if case_json.is_file():
        try:
            c = json.loads(case_json.read_text(encoding="utf-8-sig"))
            report["case_summary"] = {
                "case_id": c.get("case_id"),
                "output_contract_keys": list(c.get("output_contract", {}).keys()) if isinstance(c.get("output_contract"), dict) else str(type(c.get("output_contract")).__name__),
            }
        except Exception as exc:
            report["case_summary"] = {"error": str(exc)}
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target", type=Path)
    ap.add_argument("--previews", type=Path)
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    res = inspect_directory(args.target, preview_dir=args.previews, dpi=args.dpi) if args.target.is_dir() else (
        inspect_pptx(args.target) if args.target.suffix.lower() == ".pptx" else inspect_pdf(args.target, preview_dir=args.previews, dpi=args.dpi)
    )
    txt = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
