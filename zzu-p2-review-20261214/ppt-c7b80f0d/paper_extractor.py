"""Academic paper PDF/text parser: IMRaD sectioning, Figure/Table index with image box_pt, and quantitative claim extraction."""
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

SECTION_RE = re.compile(
    r"^\s*(?:(?:\d+(?:\.\d+)?|[IVX]+)\.?\s+)?"
    r"(Abstract|Introduction|Background|Related\s+Work|Methods?|Methodology|Materials?\s+and\s+Methods?|"
    r"Experimental|Results?|Results?\s+and\s+Discussion|Discussion|Limitations?|Conclusion[s]?|References?|"
    r"摘要|引言|背景|相关工作|方法|材料与方法|实验|结果|结果与讨论|讨论|局限性|结论|参考文献)\s*[:：]?\s*$",
    re.IGNORECASE,
)

CAPTION_RE = re.compile(
    r"^\s*(Fig(?:ure|\.)?|Table|Scheme|Supplementary\s+Fig(?:ure|\.)?|图|表)\s*([S]?\d+[A-Za-z]?)\s*[:：.\-–—]?\s*(.*)$",
    re.IGNORECASE,
)

QUANT_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?\s*(?:%|wt%|mol%|vol%|°C|K|MPa|kPa|Pa|bar|nm|μm|um|mm|cm|mL/min|mL|L|mg|g|kg|h|min|s|ms|GJ/tCO2|Barrer|eV|Hz|kHz|MHz|mV|V|mA|A)\b"
    r"|\b(?:p|FDR)\s*[<≤=]\s*0?\.\d+\b|\bn\s*=\s*\d+\b|\b(?:AUC|F1|R2|R²|RMSE|MAE)\s*[=:]\s*\d+(?:\.\d+)?\b)",
    re.IGNORECASE,
)

SCHEMATIC_HINTS = ("schematic", "overview", "architecture", "workflow", "framework", "illustration", "diagram", "示意", "框架", "流程")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize_ref_label(kind: str, num: str) -> str:
    k = kind.lower().strip().rstrip(".")
    if k in {"fig", "figure"}:
        return f"Fig. {num}"
    if k.startswith("supplementary"):
        return f"Fig. S{num.lstrip('Ss')}"
    if k == "table":
        return f"Table {num}"
    if k == "scheme":
        return f"Scheme {num}"
    return f"{kind.strip()} {num}"


def parse_paper_pdf(path: Path, preview_dir: Path | None = None, dpi: int = 150, max_pages: int = 20) -> dict:
    if pymupdf is None:
        return {"type": "pdf", "file": path.name, "error": "PyMuPDF not installed"}
    report: dict = {
        "type": "pdf",
        "file": path.name,
        "sha256": sha256_file(path),
        "encrypted": False,
        "needs_ocr": False,
        "sections": [],
        "figures_and_tables": [],
        "quantitative_claims": [],
        "pages": [],
    }
    with pymupdf.open(path) as doc:
        if doc.is_encrypted and not doc.authenticate(""):
            report["encrypted"] = True
            report["error"] = "PDF is password-encrypted; request decrypted source or report blocked status"
            return report
        report["page_count"] = len(doc)
        current_section = "FrontMatter"
        total_chars = 0

        for idx, page in enumerate(doc):
            if idx >= max_pages:
                report["truncated_pages"] = len(doc) - max_pages
                break
            pno = idx + 1
            text = page.get_text("text") or ""
            total_chars += len(text.strip())
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

            # Image bounding boxes on this page (for high-DPI cropping)
            img_boxes = []
            try:
                for blk in page.get_text("dict").get("blocks", []):
                    if blk.get("type") == 1 and blk.get("bbox"):
                        b = [round(v, 1) for v in blk["bbox"]]
                        if (b[2] - b[0]) > 30 and (b[3] - b[1]) > 30:
                            img_boxes.append(b)
            except Exception:
                pass

            for li, ln in enumerate(lines):
                msec = SECTION_RE.match(ln)
                if msec:
                    current_section = msec.group(1).strip()
                    report["sections"].append({"section": current_section, "page": pno, "heading": ln})
                    continue

                mcap = CAPTION_RE.match(ln)
                if mcap:
                    kind, num, rest = mcap.group(1), mcap.group(2), mcap.group(3)
                    if li + 1 < len(lines) and not CAPTION_RE.match(lines[li + 1]) and not SECTION_RE.match(lines[li + 1]):
                        rest = (rest + " " + lines[li + 1]).strip()
                    norm_lbl = normalize_ref_label(kind, num)
                    low_cap = rest.lower()
                    is_schematic = any(h in low_cap for h in SCHEMATIC_HINTS)
                    report["figures_and_tables"].append({
                        "label": norm_lbl,
                        "page": pno,
                        "caption": rest[:320],
                        "likely_kind": "schematic_or_overview" if is_schematic else "empirical_or_table",
                        "page_image_boxes_pt": img_boxes[:4],
                    })
                else:
                    # Also capture inline Fig./Table/Scheme references not starting at column 0 (common in 2-column PDFs)
                    for minl in re.finditer(r"\b(Fig(?:ure|\.)?|Table|Scheme)\s*([S]?\d+[A-Za-z]?)\s*[:：]?\s*([^.;]{0,180})", ln, re.IGNORECASE):
                        norm_lbl = normalize_ref_label(minl.group(1), minl.group(2))
                        if not any(x["label"] == norm_lbl and x["page"] == pno for x in report["figures_and_tables"]):
                            ctx = minl.group(3).strip() or ln[:220]
                            is_schematic = any(h in ln.lower() for h in SCHEMATIC_HINTS)
                            report["figures_and_tables"].append({
                                "label": norm_lbl,
                                "page": pno,
                                "caption": ctx[:320],
                                "likely_kind": "schematic_or_overview" if is_schematic else "empirical_or_table",
                                "page_image_boxes_pt": img_boxes[:4],
                            })

                if QUANT_RE.search(ln) and len(report["quantitative_claims"]) < 45:
                    report["quantitative_claims"].append({
                        "page": pno,
                        "section": current_section,
                        "line": ln[:240],
                    })

            page_entry = {
                "page": pno,
                "size_pt": [round(page.rect.width, 1), round(page.rect.height, 1)],
                "char_count": len(text),
                "image_boxes_pt": img_boxes[:6],
                "text_excerpt": "\n".join(lines[:28])[:1900],
            }
            if preview_dir is not None:
                preview_dir.mkdir(parents=True, exist_ok=True)
                out_png = preview_dir / f"{path.stem}_p{pno}.png"
                page.get_pixmap(dpi=dpi, alpha=False).save(out_png)
                page_entry["preview_png"] = str(out_png)
            report["pages"].append(page_entry)

        if len(doc) > 0 and total_chars < 60:
            report["needs_ocr"] = True
    return report


def parse_paper_text(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    figs = []
    claims = []
    for idx, raw in enumerate(lines, start=1):
        ln = raw.strip()
        if not ln:
            continue
        for m in re.finditer(r"\b(Fig(?:ure|\.)?|Table|Scheme)\s*([S]?\d+[A-Za-z]?)\b", ln, re.IGNORECASE):
            lbl = normalize_ref_label(m.group(1), m.group(2))
            if not any(f["label"] == lbl for f in figs):
                figs.append({"label": lbl, "line": idx, "caption": ln[:240], "likely_kind": "schematic_or_overview" if any(h in ln.lower() for h in SCHEMATIC_HINTS) else "empirical_or_table"})
        if QUANT_RE.search(ln):
            claims.append({"line": idx, "text": ln[:240]})
    return {
        "type": path.suffix.lstrip(".") or "txt",
        "file": path.name,
        "sha256": sha256_file(path),
        "line_count": len(lines),
        "figures_and_tables": figs,
        "quantitative_claims": claims[:40],
        "preview": "\n".join(f"{i+1}: {l}" for i, l in enumerate(lines[:50]))[:2600],
    }


def extract_bundle(input_dir: Path, preview_dir: Path | None = None, dpi: int = 150) -> dict:
    bundle: dict = {"input_root": str(input_dir), "files": [], "paper_figure_index": []}
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(input_dir)).replace("\\", "/")
        ext = p.suffix.lower()
        try:
            if ext == ".pdf":
                item = parse_paper_pdf(p, preview_dir=preview_dir, dpi=dpi)
                bundle["paper_figure_index"].extend(item.get("figures_and_tables", []))
            elif ext == ".pptx":
                item = inspect_pptx(p)
                item["type"] = "pptx"
            elif ext in {".txt", ".md"}:
                item = parse_paper_text(p)
                bundle["paper_figure_index"].extend(item.get("figures_and_tables", []))
            elif ext in {".csv", ".tsv"}:
                with p.open(encoding="utf-8-sig", newline="") as f:
                    rows = list(csv.reader(f, delimiter="\t" if ext == ".tsv" else ","))
                item = {"type": ext.lstrip("."), "file": p.name, "sha256": sha256_file(p), "headers": rows[0] if rows else [], "row_count": max(0, len(rows) - 1)}
            elif ext == ".json":
                item = {"type": "json", "file": p.name, "sha256": sha256_file(p), "preview": p.read_text(encoding="utf-8-sig")[:1200]}
            else:
                item = {"type": ext.lstrip(".") or "binary", "file": p.name, "size_bytes": p.stat().st_size}
            item["relative_path"] = rel
        except Exception as exc:
            item = {"relative_path": rel, "error": str(exc)}
        bundle["files"].append(item)
    return bundle


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target", type=Path)
    ap.add_argument("--previews", type=Path)
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    res = extract_bundle(args.target, preview_dir=args.previews, dpi=args.dpi) if args.target.is_dir() else (
        parse_paper_pdf(args.target, preview_dir=args.previews, dpi=args.dpi) if args.target.suffix.lower() == ".pdf" else parse_paper_text(args.target)
    )
    txt = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
