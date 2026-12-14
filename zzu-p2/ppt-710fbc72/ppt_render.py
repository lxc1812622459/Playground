"""Render .pptx to vector PDF, crisp per-slide PNGs, and a visual contact sheet with font audit."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _convert_to_pdf(pptx_path: Path, pdf_out: Path) -> str:
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if office:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            profile = (tmp_dir / "lo_profile").as_uri()
            subprocess.run(
                [office, f"-env:UserInstallation={profile}", "--headless", "--convert-to", "pdf", "--outdir", str(tmp_dir), str(pptx_path)],
                check=True,
                capture_output=True,
                timeout=180,
            )
            generated = tmp_dir / f"{pptx_path.stem}.pdf"
            if not generated.is_file():
                raise RuntimeError("LibreOffice exited 0 but produced no PDF")
            shutil.copyfile(generated, pdf_out)
        return "LibreOffice"

    if sys.platform == "win32":
        ps_cmd = (
            "$ErrorActionPreference='Stop'; "
            "$app=New-Object -ComObject PowerPoint.Application; "
            "try { $doc=$app.Presentations.Open($env:SLIDE_IN,-1,0,0); "
            "try { $doc.SaveAs($env:SLIDE_OUT,32) } finally { $doc.Close() } } "
            "finally { if ($app.Presentations.Count -eq 0) { $app.Quit() } }"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            env={**os.environ, "SLIDE_IN": str(pptx_path.resolve()), "SLIDE_OUT": str(pdf_out.resolve())},
            check=True,
            capture_output=True,
            timeout=180,
        )
        return "Microsoft PowerPoint"

    raise RuntimeError("No Office renderer installed (need soffice/libreoffice or Windows PowerPoint)")


def build_contact_sheet(slide_pngs: list[Path], out_png: Path, cols: int = 3, thumb_w: int = 440) -> Path | None:
    if not slide_pngs:
        return None
    thumbs = []
    for p in slide_pngs:
        with Image.open(p) as im:
            im_rgb = im.convert("RGB")
            ratio = thumb_w / max(1, im_rgb.width)
            th = max(1, int(round(im_rgb.height * ratio)))
            thumbs.append((p.stem, im_rgb.resize((thumb_w, th), Image.Resampling.LANCZOS)))
    thumb_h = max(t.height for _, t in thumbs)
    rows = math.ceil(len(thumbs) / cols)
    pad = 16
    lbl_h = 22
    sheet = Image.new("RGB", (cols * (thumb_w + pad) + pad, rows * (thumb_h + lbl_h + pad) + pad), (242, 245, 249))
    draw = ImageDraw.Draw(sheet)
    for idx, (name, im) in enumerate(thumbs):
        r, c = divmod(idx, cols)
        x = pad + c * (thumb_w + pad)
        y = pad + r * (thumb_h + lbl_h + pad)
        draw.rectangle([x - 1, y - 1, x + im.width, y + im.height], outline=(190, 200, 212), width=1)
        sheet.paste(im, (x, y))
        draw.text((x + 4, y + im.height + 4), f"Slide {idx + 1} ({name})", fill=(35, 50, 68))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png)
    return out_png


def render_deck(pptx_path: Path, out_dir: Path, dpi: int = 150) -> dict:
    from pptx import Presentation
    expected=len(Presentation(pptx_path).slides)
    out_dir.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out_dir) as stage:
        tmp=Path(stage)
        report=_staged_render(pptx_path,tmp,dpi)
        if report["preview_status"]!="rendered":
            return report
        if pymupdf is not None and (report["pdf_page_count"]!=expected or len(report["slide_pngs"])!=expected):
            raise ValueError("Rendered deck page count mismatch")
        def publish(old):
            f=Path(old)
            dest=out_dir/f.name
            f.replace(dest)
            return str(dest)
        report["pdf"]=publish(report["pdf"])
        report["slide_pngs"]=[publish(img) for img in report["slide_pngs"]]
        if report["contact_sheet"]:
            report["contact_sheet"]=publish(report["contact_sheet"])
        if pymupdf is None:
            report["preview_status"]="pdf_only"
        previous=set(out_dir.glob("slide-*.png"))-{Path(a) for a in report["slide_pngs"]}
        report["excluded_previous_previews"]=sorted(f.name for f in previous)
        return report


def _staged_render(pptx_path: Path, out_dir: Path, dpi: int = 150) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{pptx_path.stem}.pdf"
    report: dict = {
        "pptx": str(pptx_path),
        "pptx_sha256": sha256_file(pptx_path),
        "preview_status": "pending",
    }
    try:
        renderer = _convert_to_pdf(pptx_path, pdf_path)
        if not pdf_path.is_file() or not pdf_path.stat().st_size:
            raise ValueError("Renderer produced no new PDF")
    except Exception as exc:
        report["preview_status"] = "renderer_unavailable"
        report["renderer_error"] = str(exc)
        return report

    report["renderer"] = renderer
    report["pdf"] = str(pdf_path)
    report["pdf_sha256"] = sha256_file(pdf_path)
    slide_pngs: list[Path] = []
    fonts_seen: dict[str, bool] = {}

    if pymupdf is not None:
        with pymupdf.open(pdf_path) as doc:
            report["pdf_page_count"] = len(doc)
            for idx, page in enumerate(doc, start=1):
                png_out = out_dir / f"slide-{idx:03d}.png"
                pix = page.get_pixmap(dpi=dpi, alpha=False)
                pix.save(png_out)
                slide_pngs.append(png_out)
                for f in page.get_fonts(full=True):
                    fname = f[3]
                    emb = False
                    try:
                        emb = bool(doc.extract_font(f[0])[3]) if f[0] else False
                    except Exception:
                        emb = False
                    fonts_seen[fname] = fonts_seen.get(fname, False) or emb

    contact = build_contact_sheet(slide_pngs, out_dir / "contact_sheet.png")
    report.update({
        "render_review": __import__("render_review").review(pdf_path),
        "preview_status": "rendered",
        "dpi": dpi,
        "slide_pngs": [str(p) for p in slide_pngs],
        "contact_sheet": str(contact) if contact else None,
        "pdf_fonts": [{"name": k, "embedded": v} for k, v in sorted(fonts_seen.items())],
    })
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pptx", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--out-json", type=Path)
    args = ap.parse_args()
    res = render_deck(args.pptx, args.out_dir, dpi=args.dpi)
    txt = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
