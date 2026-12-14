"""Primary evidence provenance verifier (PPTX/PDF/XLSX/DOCX/TXT) and result.json output_contract validator."""
from __future__ import annotations

import argparse
import hashlib
import json
import unicodedata
from pathlib import Path

from pptx import Presentation

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def resolve_inside(root: Path, rel: str) -> Path:
    target = (root / rel).resolve()
    if not target.is_relative_to(root.resolve()) or not target.is_file():
        raise ValueError(f"Missing or out-of-root file: {rel}")
    return target


def verify_evidence_entry(entry: dict, source_root: Path, strict: bool = False) -> dict:
    file_path = resolve_inside(source_root, entry["file"])
    loc = entry.get("locator", {})
    ext = file_path.suffix.lower()
    out = {**entry, "sha256": sha256_file(file_path), "verified": False}

    if ext == ".pptx":
        deck = Presentation(file_path)
        pno = int(loc["page"])
        if not (1 <= pno <= len(deck.slides)):
            raise ValueError(f"PPTX page {pno} out of range")
        slide = deck.slides[pno - 1]
        if "shape_id" in loc:
            sh = next((s for s in slide.shapes if s.shape_id == loc["shape_id"]), None)
            if sh is None:
                raise ValueError(f"PPTX shape_id={loc['shape_id']} missing on slide {pno}")
            content = sh.text if sh.has_text_frame else sh.name
        else:
            content = "\n".join(s.text for s in slide.shapes if s.has_text_frame)
    elif ext == ".pdf":
        if pymupdf is None:
            if strict: raise ValueError("PyMuPDF required for PDF verification")
            out["warning"] = "PDF content not verified"
            out["check"] = "sha256_recorded_pymupdf_missing"
            return out
        with pymupdf.open(file_path) as doc:
            pno = int(loc["page"])
            if not (1 <= pno <= len(doc)):
                raise ValueError(f"PDF page {pno} out of range")
            page = doc[pno - 1]
            if "box_pt" in loc:
                rect = pymupdf.Rect(loc["box_pt"])
                if rect.is_empty or not page.rect.contains(rect):
                    raise ValueError(f"Invalid PDF box_pt {loc['box_pt']}")
                pix = page.get_pixmap(clip=rect, dpi=144, alpha=False)
                if min(pix.width,pix.height)<8 or pix.samples==pix.samples[:pix.n]*(pix.width*pix.height):
                    raise ValueError("PDF crop too small or uniform")
                out["crop_sha256"] = hashlib.sha256(pix.tobytes("png")).hexdigest()
                out["verified"] = True
                out["check"] = "pdf_crop_rendered"
                return out
            content = page.get_text("text") or ""
    elif ext in {".txt", ".md", ".csv", ".tsv", ".json"}:
        lines = file_path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        if "lines" in loc:
            s, e = loc["lines"]
            if not (1 <= s <= e <= len(lines)):
                raise ValueError(f"Invalid line range {loc['lines']}")
            content = "\n".join(lines[s - 1 : e])
        else:
            content = "\n".join(lines)
    elif ext == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(file_path, read_only=True, data_only=True)
        try:
            v = wb[loc["sheet"]][loc["cell"]].value
            content = "" if v is None else str(v)
        finally:
            wb.close()
    elif ext == ".docx":
        from docx import Document
        for k in ("paragraph","table","row","column"):
            if k in entry.get("locator",{}):
                index=entry["locator"][k]
                if isinstance(index,bool) or not str(index).isdigit() or int(index)<1:
                    raise ValueError(f"Invalid one-based DOCX {k}: {index}")
        doc = Document(file_path)
        if "paragraph" in loc:
            content = doc.paragraphs[int(loc["paragraph"]) - 1].text
        elif "table" in loc:
            content = doc.tables[int(loc["table"]) - 1].rows[int(loc["row"]) - 1].cells[int(loc["column"]) - 1].text
        else:
            content = "\n".join(p.text for p in doc.paragraphs)
    else:
        out["verified"] = False
        out["warning"] = "File hash only; source content not verified"
        if strict and entry.get("quote"):
            raise ValueError("Unable to verify quoted text for "+ext)
        out["check"] = f"sha256_recorded_{ext}"
        return out

    quote = norm(entry.get("quote", ""))
    if quote:
        from fact_check import contains
        if contains(content,quote):
            out["verified"] = True
            out["check"] = "locator_and_quote_matched"
        else:
            msg = f"Quote mismatch at {entry['file']} {loc}: '{quote[:60]}'"
            if strict:
                raise ValueError(msg)
            out["warning"] = msg
            out["check"] = "locator_exists_quote_mismatch"
    else:
        out["verified"] = True
        out["check"] = "locator_verified"
    return out


def verify_evidence_map(ev_map: dict, source_root: Path, strict: bool = False) -> dict:
    verified = {}
    warnings = []
    for k, v in ev_map.items():
        rec = verify_evidence_entry(v, source_root, strict=strict)
        verified[k] = rec
        if rec.get("warning"):
            warnings.append(f"{k}: {rec['warning']}")
    return {"evidence": verified, "warnings": warnings}


from preflight import validate_result_contract


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("evidence")
    p1.add_argument("evidence_json", type=Path)
    p1.add_argument("source_root", type=Path)
    p1.add_argument("--strict", action="store_true")
    p2 = sub.add_parser("contract")
    p2.add_argument("case_json", type=Path)
    p2.add_argument("result_json", type=Path)
    p2.add_argument("artifacts", nargs="*")
    args = ap.parse_args()
    if args.cmd == "evidence":
        raw = json.loads(args.evidence_json.read_text(encoding="utf-8-sig"))
        print(json.dumps(verify_evidence_map(raw.get("evidence", raw), args.source_root, strict=args.strict), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(validate_result_contract(args.case_json, args.result_json, args.artifacts), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
