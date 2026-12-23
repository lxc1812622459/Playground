"""Evidence provenance verifier and /app/output/result.json contract validator."""
from __future__ import annotations

import argparse
import hashlib
import json
import unicodedata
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


def norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def resolve_inside(root: Path, rel: str) -> Path:
    target = (root / rel).resolve()
    if not target.is_relative_to(root.resolve()) or not target.is_file():
        raise ValueError(f"Missing or out-of-root file: {rel}")
    return target


def verify_evidence_entry(entry: dict, source_root: Path, strict: bool = False) -> dict:
    """Verify one evidence locator against primary material (PDF, SVG, TXT/MD/CSV, XLSX, DOCX)."""
    file_path = resolve_inside(source_root, entry["file"])
    locator = entry.get("locator", {})
    ext = file_path.suffix.lower()
    result = {**entry, "sha256": sha256_file(file_path), "verified": False}

    if ext == ".pdf":
        if pymupdf is None:
            if strict: raise ValueError("PyMuPDF required for PDF verification")
            result["warning"] = "PyMuPDF unavailable; recorded file SHA-256 only"
            return result
        with pymupdf.open(file_path) as doc:
            page_no = int(locator["page"])
            if not (1 <= page_no <= len(doc)):
                raise ValueError(f"PDF page {page_no} out of range (1..{len(doc)})")
            page = doc[page_no - 1]
            if "box_pt" in locator:
                rect = pymupdf.Rect(locator["box_pt"])
                if rect.is_empty or not page.rect.contains(rect):
                    raise ValueError(f"Invalid PDF box_pt {locator['box_pt']} on page {page_no}")
                pix = page.get_pixmap(clip=rect, dpi=144, alpha=False)
                if min(pix.width, pix.height) < 8 or pix.samples==pix.samples[:pix.n]*(pix.width*pix.height):
                    raise ValueError("PDF visual evidence crop is empty or blank")
                result["crop_sha256"] = hashlib.sha256(pix.tobytes("png")).hexdigest()
                result["verified"] = True
                result["check"] = "pdf_visual_crop_rendered"
                return result
            content = page.get_text("text") or ""
    elif ext == ".svg":
        tree = ET.parse(file_path)
        target_id = locator.get("id")
        matches = [e for e in tree.iter() if e.get("id") == target_id]
        if len(matches) != 1:
            raise ValueError(f"Expected 1 SVG element with id='{target_id}', found {len(matches)}")
        content = " ".join("".join(matches[0].itertext()).split())
    elif ext in {".txt", ".md", ".csv", ".tsv", ".json"}:
        lines = file_path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        if "lines" in locator:
            start, end = locator["lines"]
            if not (1 <= start <= end <= len(lines)):
                raise ValueError(f"Invalid line range {locator['lines']} for {entry['file']}")
            content = "\n".join(lines[start - 1 : end])
        else:
            content = "\n".join(lines)
    elif ext == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(file_path, read_only=True, data_only=True)
        try:
            ws = wb[locator["sheet"]]
            val = ws[locator["cell"]].value
            content = "" if val is None else str(val)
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
        if "paragraph" in locator:
            p_idx = int(locator["paragraph"]) - 1
            content = doc.paragraphs[p_idx].text
        elif "table" in locator:
            t_idx = int(locator["table"]) - 1
            r_idx = int(locator["row"]) - 1
            c_idx = int(locator["column"]) - 1
            content = doc.tables[t_idx].rows[r_idx].cells[c_idx].text
        else:
            content = "\n".join(p.text for p in doc.paragraphs)
    else:
        result["check"] = f"sha256_recorded_for_{ext}"
        result["verified"] = False
        result["warning"] = "File hash only; source content not verified"
        if strict and entry.get("quote"):
            raise ValueError("Unable to verify quoted text for "+ext)
        return result

    quote = norm(entry.get("quote", ""))
    if quote:
        if quote in norm(content):
            result["verified"] = True
            result["check"] = "locator_and_quote_matched"
        else:
            msg = f"Quote not found verbatim at {entry['file']} {locator}: '{quote[:60]}'"
            if strict:
                raise ValueError(msg)
            result["verified"] = False
            result["warning"] = msg
            result["check"] = "locator_exists_quote_mismatch"
    else:
        result["verified"] = True
        result["check"] = "locator_verified_no_quote_requested"
    return result


def verify_evidence_map(evidence_map: dict, source_root: Path, strict: bool = False) -> dict:
    verified = {}
    warnings = []
    for key, entry in evidence_map.items():
        rec = verify_evidence_entry(entry, source_root, strict=strict)
        verified[key] = rec
        if rec.get("warning"):
            warnings.append(f"{key}: {rec['warning']}")
    return {"evidence": verified, "warnings": warnings}


from preflight import validate_result_contract


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ev = sub.add_parser("evidence", help="Verify an evidence JSON map against primary files")
    p_ev.add_argument("evidence_json", type=Path)
    p_ev.add_argument("source_root", type=Path)
    p_ev.add_argument("--strict", action="store_true")

    p_ct = sub.add_parser("contract", help="Validate /app/output/result.json against /input/case.json")
    p_ct.add_argument("case_json", type=Path)
    p_ct.add_argument("result_json", type=Path)
    p_ct.add_argument("artifacts", nargs="*")

    args = ap.parse_args()
    if args.cmd == "evidence":
        raw = json.loads(args.evidence_json.read_text(encoding="utf-8-sig"))
        ev_map = raw.get("evidence", raw)
        out = verify_evidence_map(ev_map, args.source_root, strict=args.strict)
        print(json.dumps(out, ensure_ascii=False, indent=2))
    elif args.cmd == "contract":
        out = validate_result_contract(args.case_json, args.result_json, args.artifacts)
        print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
