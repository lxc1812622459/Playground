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
        doc = Document(file_path)
        if "paragraph" in loc:
            content = doc.paragraphs[int(loc["paragraph"]) - 1].text
        elif "table" in loc:
            content = doc.tables[int(loc["table"]) - 1].rows[int(loc["row"]) - 1].cells[int(loc["column"]) - 1].text
        else:
            content = "\n".join(p.text for p in doc.paragraphs)
    else:
        out["verified"] = True
        out["check"] = f"sha256_recorded_{ext}"
        return out

    quote = norm(entry.get("quote", ""))
    if quote:
        if quote in norm(content):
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


def _check_schema(schema: dict, value, path: str) -> None:
    tmap = {"object": dict, "array": list, "string": str, "number": (int, float), "integer": int, "boolean": bool, "null": type(None)}
    kind = schema.get("type")
    if isinstance(kind, str) and kind in tmap:
        if not isinstance(value, tmap[kind]) or (kind in ("number", "integer") and isinstance(value, bool)):
            raise ValueError(f"{path}: expected {kind}")
    if isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                raise ValueError(f"Missing required field {path}.{req}")
        props = schema.get("properties", {})
        if isinstance(props, dict):
            for k, v in value.items():
                if k in props and isinstance(props[k], dict):
                    _check_schema(props[k], v, f"{path}.{k}")
    elif isinstance(value, list) and isinstance(schema.get("items"), dict):
        for i, item in enumerate(value):
            _check_schema(schema["items"], item, f"{path}[{i}]")


def validate_result_contract(case_path: Path, result_path: Path, artifacts: list[str] | None = None) -> dict:
    case = json.loads(case_path.read_text(encoding="utf-8-sig"))
    result = json.loads(result_path.read_text(encoding="utf-8-sig"))
    cid = case.get("case_id")
    if not cid or result.get("case_id") != cid:
        raise ValueError(f"case_id mismatch: expected '{cid}', got '{result.get('case_id')}'")
    spec = case.get("output_contract")
    mode = "none"
    if isinstance(spec, dict):
        if "properties" in spec or "required" in spec:
            _check_schema(spec, result, "result")
            mode = "json_schema"
        else:
            fields = spec.get("fields", spec)
            if isinstance(fields, dict):
                missing = sorted(set(fields) - set(result))
                if missing:
                    raise ValueError(f"Missing contract keys: {missing}")
                mode = "field_dict"
            elif isinstance(fields, list):
                missing = sorted(set(fields) - set(result))
                if missing:
                    raise ValueError(f"Missing contract fields: {missing}")
                mode = "field_list"
    out_root = result_path.resolve().parent
    checked = {}
    for rel in artifacts or []:
        f = resolve_inside(out_root, rel)
        if f.stat().st_size <= 0:
            raise ValueError(f"Empty artifact: {rel}")
        checked[rel] = {"bytes": f.stat().st_size, "sha256": sha256_file(f)}
    return {"status": "valid", "case_id": cid, "contract_mode": mode, "checked_artifacts": checked}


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
