"""Multi-backend high-fidelity SVG exporter to vector PDF and high-DPI PNG with font and dimension audit."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def available_backends() -> list[str]:
    found = []
    if shutil.which("inkscape"):
        found.append("inkscape")
    if shutil.which("rsvg-convert"):
        found.append("rsvg-convert")
    try:
        import cairosvg  # noqa: F401
        found.append("cairosvg")
    except Exception:
        pass
    if pymupdf is not None:
        found.append("pymupdf")
    return found


def _scale_pdf_to_width_mm(raw_pdf: Path, out_pdf: Path, width_mm: float | None) -> tuple[float, float]:
    if pymupdf is None:
        shutil.copyfile(raw_pdf, out_pdf)
        return (width_mm or 0.0, 0.0)
    with pymupdf.open(raw_pdf) as src_doc:
        page = src_doc[0]
        if width_mm is None:
            src_doc.save(out_pdf)
            return (round(page.rect.width * 25.4 / 72.0, 2), round(page.rect.height * 25.4 / 72.0, 2))
        target_w = width_mm * 72.0 / 25.4
        target_h = target_w * (page.rect.height / max(1e-6, page.rect.width))
        with pymupdf.open() as dst:
            dest_page = dst.new_page(width=target_w, height=target_h)
            dest_page.show_pdf_page(dest_page.rect, src_doc, 0)
            dst.save(out_pdf)
        return (round(width_mm, 2), round(target_h * 25.4 / 72.0, 2))


def _export_with_backend(svg_path: Path, pdf_path: Path, png_path: Path, backend: str, width_mm: float | None, dpi: int) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        raw_pdf = Path(tmp) / "raw.pdf"
        if backend == "inkscape":
            subprocess.run(
                ["inkscape", str(svg_path), f"--export-filename={raw_pdf}"],
                check=True,
                capture_output=True,
                timeout=90,
            )
            _scale_pdf_to_width_mm(raw_pdf, pdf_path, width_mm)
            cmd_png = ["inkscape", str(svg_path), f"--export-filename={png_path}", f"--export-dpi={dpi}"]
            if width_mm is not None:
                px_w = max(16, int(round(width_mm * dpi / 25.4)))
                cmd_png.append(f"--export-width={px_w}")
            subprocess.run(cmd_png, check=True, capture_output=True, timeout=90)
            return "inkscape"

        if backend == "rsvg-convert":
            subprocess.run(
                ["rsvg-convert", "-f", "pdf", "-o", str(raw_pdf), str(svg_path)],
                check=True,
                capture_output=True,
                timeout=60,
            )
            _scale_pdf_to_width_mm(raw_pdf, pdf_path, width_mm)
            cmd_png = ["rsvg-convert", "-f", "png", "-d", str(dpi), "-p", str(dpi), "-o", str(png_path)]
            if width_mm is not None:
                px_w = max(16, int(round(width_mm * dpi / 25.4)))
                cmd_png.extend(["-w", str(px_w)])
            cmd_png.append(str(svg_path))
            subprocess.run(cmd_png, check=True, capture_output=True, timeout=60)
            return "rsvg-convert"

        if backend == "cairosvg":
            import cairosvg
            cairosvg.svg2pdf(url=str(svg_path), write_to=str(raw_pdf))
            _scale_pdf_to_width_mm(raw_pdf, pdf_path, width_mm)
            kwargs = {"url": str(svg_path), "write_to": str(png_path), "dpi": dpi}
            if width_mm is not None:
                kwargs["output_width"] = max(16, int(round(width_mm * dpi / 25.4)))
            cairosvg.svg2png(**kwargs)
            return "cairosvg"

        if backend == "pymupdf":
            if pymupdf is None:
                raise RuntimeError("PyMuPDF is not installed")
            with pymupdf.open(svg_path) as src, pymupdf.open("pdf", src.convert_to_pdf()) as vec:
                page = vec[0]
                if width_mm is not None:
                    w_pt = width_mm * 72.0 / 25.4
                    h_pt = w_pt * (page.rect.height / max(1e-6, page.rect.width))
                else:
                    w_pt, h_pt = page.rect.width, page.rect.height
                if w_pt * h_pt * (dpi / 72.0) ** 2 > 64_000_000:
                    raise ValueError("Requested raster exceeds 64 megapixels; lower DPI or width_mm")
                with pymupdf.open() as final:
                    dest = final.new_page(width=w_pt, height=h_pt)
                    dest.show_pdf_page(dest.rect, vec, 0)
                    final.save(pdf_path)
            with pymupdf.open(pdf_path) as final:
                pix = final[0].get_pixmap(dpi=dpi, alpha=False)
                pix.save(png_path)
            return f"PyMuPDF {getattr(pymupdf, 'VersionBind', 'unknown')}"

    raise ValueError(f"Unsupported backend: {backend}")


def export_svg(
    svg_path: Path,
    pdf_path: Path | None = None,
    png_path: Path | None = None,
    width_mm: float | None = None,
    dpi: int = 300,
    preferred_backend: str = "auto",
) -> dict:
    if width_mm is not None and (not math.isfinite(width_mm) or width_mm <= 0):
        raise ValueError(f"Invalid width_mm: {width_mm}")
    if not (36 <= dpi <= 1200):
        raise ValueError(f"Invalid dpi: {dpi}")

    pdf_out = pdf_path or svg_path.with_suffix(".pdf")
    png_out = png_path or svg_path.with_suffix(".png")
    pdf_out.parent.mkdir(parents=True, exist_ok=True)
    png_out.parent.mkdir(parents=True, exist_ok=True)

    import tempfile
    if len({svg_path.resolve(),pdf_out.resolve(),png_out.resolve()})!=3:
        raise ValueError("Choose distinct source, PDF and PNG paths")
    candidates=available_backends()
    if preferred_backend!="auto":
        candidates=[preferred_backend,*[b for b in candidates if b!=preferred_backend]]
    errors=[]
    for backend in candidates:
        with tempfile.TemporaryDirectory(dir=pdf_out.parent) as tmp_pdf, tempfile.TemporaryDirectory(dir=png_out.parent) as tmp_png:
            pdf=Path(tmp_pdf)/pdf_out.name
            png=Path(tmp_png)/png_out.name
            try:
                renderer_used=_export_with_backend(svg_path,pdf,png,backend,width_mm,dpi)
                if not pdf.is_file() or not pdf.stat().st_size:
                    raise ValueError("No PDF generated")
                if pymupdf is not None:
                    with pymupdf.open(pdf) as doc:
                        if not doc.is_pdf or len(doc)!=1 or doc.needs_pass:
                            raise ValueError("Expected a readable single-page PDF")
                        doc[0].get_text()
                with Image.open(png) as image:
                    if image.format!="PNG":
                        raise ValueError("Wrong preview format")
                    image.load()
                    if image.convert("RGBA").getchannel("A").getextrema()[1]==0 or image.convert("RGB").getcolors(1):
                        raise ValueError("Empty preview")
            except Exception as exc:
                errors.append({"backend":backend,"error":str(exc)})
                continue
            pdf.replace(pdf_out)
            png.replace(png_out)
            break
    else:
        raise RuntimeError(f"No successful SVG renderer: {errors}")

    # Inspect exported PDF & PNG
    pdf_mm = [0.0, 0.0]
    fonts = []
    pdf_text_len = 0
    if pymupdf is not None and pdf_out.is_file():
        with pymupdf.open(pdf_out) as doc:
            page = doc[0]
            pdf_mm = [round(page.rect.width * 25.4 / 72.0, 2), round(page.rect.height * 25.4 / 72.0, 2)]
            pdf_text_len = len((page.get_text("text") or "").strip())
            for f in page.get_fonts(full=True):
                embedded = False
                try:
                    embedded = bool(doc.extract_font(f[0])[3]) if f[0] else False
                except Exception:
                    embedded = False
                fonts.append({"name": f[3], "embedded": embedded})

    with Image.open(png_out) as im:
        px_size = list(im.size)
        gray_min, gray_max = im.convert("L").getextrema()
        non_blank = gray_min < 250

    return {
        "renderer": renderer_used,
        "fallback_errors": errors,
        "svg": str(svg_path),
        "pdf": str(pdf_out),
        "png": str(png_out),
        "width_mm": pdf_mm[0],
        "height_mm": pdf_mm[1],
        "dpi": dpi,
        "png_pixels": px_size,
        "png_non_blank": non_blank,
        "pdf_text_chars": pdf_text_len,
        "render_review": __import__("render_review").review(pdf_out),
        "fonts": fonts,
        "sha256": {
            svg_path.name: sha256_file(svg_path),
            pdf_out.name: sha256_file(pdf_out),
            png_out.name: sha256_file(png_out),
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("svg", type=Path)
    ap.add_argument("--pdf", type=Path)
    ap.add_argument("--png", type=Path)
    ap.add_argument("--width-mm", type=float, default=None)
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--backend", default="auto", choices=["auto", "inkscape", "rsvg-convert", "cairosvg", "pymupdf"])
    ap.add_argument("--out-json", type=Path)
    args = ap.parse_args()

    res = export_svg(args.svg, args.pdf, args.png, width_mm=args.width_mm, dpi=args.dpi, preferred_backend=args.backend)
    payload = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
