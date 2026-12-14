"""Multi-format primary material inspector for /input case bundles (PDF, SVG, CSV/TSV/XLSX, DOCX, TXT/MD)."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect_pdf(path: Path, preview_dir: Path | None = None, dpi: int = 150, max_pages: int = 12) -> dict:
    if pymupdf is None:
        return {"type": "pdf", "error": "PyMuPDF not installed"}
    info: dict = {"type": "pdf", "file": path.name, "sha256": sha256_file(path), "pages": []}
    with pymupdf.open(path) as doc:
        info["page_count"] = len(doc)
        caption_re = re.compile(r"^\s*(Fig(?:ure|\.)?|Scheme|Table|图|表)\s*[\dA-Za-z\-]+", re.IGNORECASE)
        for idx, page in enumerate(doc):
            if idx >= max_pages:
                info["truncated_pages"] = len(doc) - max_pages
                break
            text = page.get_text("text") or ""
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            captions = [ln for ln in lines if caption_re.match(ln)]
            entry = {
                "page": idx + 1,
                "size_pt": [round(page.rect.width, 1), round(page.rect.height, 1)],
                "char_count": len(text),
                "image_count": len(page.get_images(full=True)),
                "captions": captions[:8],
                "text_excerpt": "\n".join(lines[:35])[:2200],
            }
            if preview_dir is not None:
                preview_dir.mkdir(parents=True, exist_ok=True)
                out_png = preview_dir / f"{path.stem}_page_{idx + 1}.png"
                pix = page.get_pixmap(dpi=dpi, alpha=False)
                pix.save(out_png)
                entry["preview_png"] = str(out_png)
            info["pages"].append(entry)
    return info


def inspect_svg(path: Path) -> dict:
    tree = ET.parse(path)
    root = tree.getroot()
    texts = []
    layers = []
    shapes = 0
    linked_assets = []
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        eid = el.get("id")
        if tag == "g" and eid:
            layers.append(eid)
        elif tag in {"rect", "circle", "ellipse", "polygon", "polyline", "path", "line"}:
            shapes += 1
        elif tag == "image":
            href = el.get("{http://www.w3.org/1999/xlink}href") or el.get("href")
            if href:
                linked_assets.append({"id": eid, "href": href[:120]})
        elif tag == "text":
            content = " ".join("".join(el.itertext()).split())
            if content:
                texts.append({
                    "id": eid,
                    "text": content,
                    "x": el.get("x"),
                    "y": el.get("y"),
                    "font_size": el.get("font-size"),
                    "has_tspan": any(c.tag.split("}")[-1] == "tspan" for c in el),
                })
    return {
        "type": "svg",
        "file": path.name,
        "sha256": sha256_file(path),
        "width": root.get("width"),
        "height": root.get("height"),
        "viewBox": root.get("viewBox"),
        "layer_ids": layers[:50],
        "shape_count": shapes,
        "text_count": len(texts),
        "texts": texts[:80],
        "linked_assets": linked_assets,
    }


def inspect_tabular(path: Path) -> dict:
    ext = path.suffix.lower()
    if ext == ".xlsx":
        try:
            from openpyxl import load_workbook
        except ImportError:
            return {"type": "xlsx", "file": path.name, "error": "openpyxl not installed"}
        wb_val = load_workbook(path, read_only=True, data_only=True)
        wb_raw = load_workbook(path, read_only=True, data_only=False)
        sheets = []
        try:
            for name in wb_val.sheetnames:
                ws_v = wb_val[name]
                ws_r = wb_raw[name]
                rows_v = list(ws_v.iter_rows(max_row=20, values_only=True))
                rows_r = list(ws_r.iter_rows(max_row=20, values_only=True))
                uncached_formulas = []
                for r_idx, (rv, rr) in enumerate(zip(rows_v, rows_r), start=1):
                    for c_idx, (vv, vr) in enumerate(zip(rv, rr), start=1):
                        if isinstance(vr, str) and vr.startswith("=") and vv is None:
                            uncached_formulas.append(f"R{r_idx}C{c_idx}:{vr}")
                sheets.append({
                    "sheet": name,
                    "preview_rows": [[str(c) if c is not None else "" for c in row[:12]] for row in rows_v[:8]],
                    "uncached_formulas": uncached_formulas[:15],
                })
        finally:
            wb_val.close()
            wb_raw.close()
        return {"type": "xlsx", "file": path.name, "sha256": sha256_file(path), "sheets": sheets}

    delim = "\t" if ext == ".tsv" else ","
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = list(csv.reader(f, delimiter=delim))
    return {
        "type": ext.lstrip("."),
        "file": path.name,
        "sha256": sha256_file(path),
        "row_count": max(0, len(reader) - 1),
        "headers": reader[0] if reader else [],
        "sample_rows": reader[1:7],
    }


def inspect_docx(path: Path) -> dict:
    try:
        from docx import Document
    except ImportError:
        return {"type": "docx", "file": path.name, "error": "python-docx not installed"}
    doc = Document(path)
    paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    tables = []
    for t_idx, tbl in enumerate(doc.tables[:6], start=1):
        rows = [[c.text.strip() for c in r.cells] for r in tbl.rows[:8]]
        tables.append({"table": t_idx, "rows": rows})
    return {
        "type": "docx",
        "file": path.name,
        "sha256": sha256_file(path),
        "paragraph_count": len(paras),
        "paragraphs_preview": paras[:25],
        "table_count": len(doc.tables),
        "tables_preview": tables,
    }


def inspect_text(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    return {
        "type": path.suffix.lstrip(".") or "txt",
        "file": path.name,
        "sha256": sha256_file(path),
        "line_count": len(lines),
        "preview": "\n".join(f"{i+1}: {ln}" for i, ln in enumerate(lines[:50]))[:3000],
    }


def inspect_directory(input_dir: Path, preview_dir: Path | None = None, dpi: int = 150) -> dict:
    report: dict = {"input_root": str(input_dir), "files": []}
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = str(path.relative_to(input_dir)).replace("\\", "/")
        ext = path.suffix.lower()
        try:
            if ext == ".pdf":
                item = inspect_pdf(path, preview_dir=preview_dir, dpi=dpi)
            elif ext == ".svg":
                item = inspect_svg(path)
            elif ext in {".csv", ".tsv", ".xlsx"}:
                item = inspect_tabular(path)
            elif ext == ".docx":
                item = inspect_docx(path)
            elif ext in {".txt", ".md", ".json", ".yaml", ".yml"}:
                item = inspect_text(path)
            else:
                item = {"type": ext.lstrip(".") or "binary", "file": path.name, "size_bytes": path.stat().st_size}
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
    ap.add_argument("target", type=Path, help="Input directory or single file")
    ap.add_argument("--previews", type=Path, help="Directory to save rendered PDF page PNG previews")
    ap.add_argument("--dpi", type=int, default=150, help="DPI for PDF page previews")
    ap.add_argument("--out", type=Path, help="Optional JSON file to save the inventory report")
    args = ap.parse_args()

    if args.target.is_dir():
        result = inspect_directory(args.target, preview_dir=args.previews, dpi=args.dpi)
    else:
        ext = args.target.suffix.lower()
        if ext == ".pdf":
            result = inspect_pdf(args.target, preview_dir=args.previews, dpi=args.dpi)
        elif ext == ".svg":
            result = inspect_svg(args.target)
        elif ext in {".csv", ".tsv", ".xlsx"}:
            result = inspect_tabular(args.target)
        elif ext == ".docx":
            result = inspect_docx(args.target)
        else:
            result = inspect_text(args.target)

    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
