"""Cross-platform font discovery, safe CJK/Latin/Math font stacks, and SVG font normalization."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path
from xml.etree import ElementTree as ET

LATIN_CANDIDATES = [
    "DejaVu Sans",
    "Liberation Sans",
    "Noto Sans",
    "Arial",
    "Helvetica",
    "Segoe UI",
    "Calibri",
]

CJK_CANDIDATES = [
    "Noto Sans CJK SC",
    "Noto Sans SC",
    "Source Han Sans SC",
    "Source Han Sans CN",
    "WenQuanYi Zen Hei",
    "WenQuanYi Micro Hei",
    "Droid Sans Fallback",
    "Microsoft YaHei",
    "SimHei",
    "PingFang SC",
]

MONO_CANDIDATES = [
    "DejaVu Sans Mono",
    "Liberation Mono",
    "Noto Sans Mono",
    "Consolas",
    "Courier New",
]


def discover_fonts() -> dict:
    """Discover installed font families using fc-list when available, else OS font dirs."""
    families: set[str] = set()
    method = "none"

    fc_list = shutil.which("fc-list")
    if fc_list:
        try:
            proc = subprocess.run(
                [fc_list, ":", "family"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                method = "fc-list"
                for line in proc.stdout.splitlines():
                    for fam in line.split(","):
                        fam = fam.strip()
                        if fam:
                            families.add(fam)
        except Exception:
            pass

    if not families:
        method = "filesystem-scan"
        font_dirs = []
        if os.name == "nt":
            windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
            font_dirs.append(windir / "Fonts")
            localapp = os.environ.get("LOCALAPPDATA")
            if localapp:
                font_dirs.append(Path(localapp) / "Microsoft" / "Windows" / "Fonts")
        else:
            font_dirs.extend([
                Path("/usr/share/fonts"),
                Path("/usr/local/share/fonts"),
                Path.home() / ".fonts",
                Path.home() / ".local" / "share" / "fonts",
            ])
        file_map = {
            "dejavusans": "DejaVu Sans",
            "liberationsans": "Liberation Sans",
            "notosanscjk": "Noto Sans CJK SC",
            "notosanssc": "Noto Sans SC",
            "notosans": "Noto Sans",
            "wqy-zenhei": "WenQuanYi Zen Hei",
            "wqy-microhei": "WenQuanYi Micro Hei",
            "msyh": "Microsoft YaHei",
            "simhei": "SimHei",
            "arial": "Arial",
            "segoeui": "Segoe UI",
            "calibri": "Calibri",
            "consola": "Consolas",
            "dejavusansmono": "DejaVu Sans Mono",
        }
        for root in font_dirs:
            if not root.exists():
                continue
            for p in root.rglob("*"):
                if p.suffix.lower() not in {".ttf", ".otf", ".ttc"}:
                    continue
                low = p.stem.lower().replace(" ", "").replace("_", "")
                for key, fam in file_map.items():
                    if key in low:
                        families.add(fam)

    lower_map = {f.lower(): f for f in families}
    latin = [lower_map[c.lower()] for c in LATIN_CANDIDATES if c.lower() in lower_map]
    cjk = [lower_map[c.lower()] for c in CJK_CANDIDATES if c.lower() in lower_map]
    mono = [lower_map[c.lower()] for c in MONO_CANDIDATES if c.lower() in lower_map]

    return {
        "method": method,
        "total_discovered": len(families),
        "latin": latin,
        "cjk": cjk,
        "mono": mono,
    }


def recommended_font_stack(needs_cjk: bool = False) -> str:
    """Return a clean CSS font-family stack grounded in actually installed fonts."""
    info = discover_fonts()
    chosen: list[str] = []
    if needs_cjk:
        chosen.extend(info["cjk"][:2])
        chosen.extend(info["latin"][:2])
    else:
        chosen.extend(info["latin"][:2])
        chosen.extend(info["cjk"][:2])

    for fallback in ("DejaVu Sans", "Noto Sans CJK SC", "Liberation Sans", "Arial", "Helvetica"):
        if fallback not in chosen:
            chosen.append(fallback)
    chosen.append("sans-serif")
    return ", ".join(chosen)


def contains_cjk(text: str) -> bool:
    for ch in text:
        cp = ord(ch)
        if (
            0x4E00 <= cp <= 0x9FFF
            or 0x3400 <= cp <= 0x4DBF
            or 0x3000 <= cp <= 0x303F
            or 0xFF00 <= cp <= 0xFFEF
        ):
            return True
    return False


def estimate_text_width_px(text: str, font_size: float, bold: bool = False) -> float:
    """CJK- and uppercase-aware approximate rendered text width in SVG px."""
    if not text:
        return 0.0
    width = 0.0
    for ch in text:
        ea = unicodedata.east_asian_width(ch)
        if ea in {"W", "F"}:
            width += 1.02 * font_size
        elif ch in "ilIj1.,:;|!' ":
            width += 0.34 * font_size
        elif ch in "mwMW@%#&":
            width += 0.84 * font_size
        elif ch.isupper():
            width += 0.68 * font_size
        else:
            width += 0.56 * font_size
    if bold:
        width *= 1.06
    return width


def wrap_text_lines(text: str, max_width_px: float, font_size: float, bold: bool = False) -> list[str]:
    """Wrap mixed CJK/Latin text cleanly into lines that fit within max_width_px."""
    result: list[str] = []
    for raw_para in text.split("\n"):
        para = raw_para.strip()
        if not para:
            result.append("")
            continue
        if estimate_text_width_px(para, font_size, bold) <= max_width_px:
            result.append(para)
            continue

        # Tokenize into CJK chars or Latin words with trailing space preserved
        tokens = re.findall(r"[\u3000-\u9fff\uff00-\uffef]|\S+\s*|\s+", para)
        current = ""
        for tok in tokens:
            if not current:
                current = tok.lstrip()
                continue
            candidate = current + tok
            if estimate_text_width_px(candidate.strip(), font_size, bold) > max_width_px:
                result.append(current.strip())
                current = tok.lstrip()
            else:
                current = candidate
        if current.strip():
            result.append(current.strip())
    return result or [text]


def inspect_svg_text_charset(svg_path: Path) -> dict:
    """Scan all <text>/<tspan> elements in an SVG for CJK, Greek/math symbols, and fonts."""
    tree = ET.parse(svg_path)
    root = tree.getroot()
    texts: list[str] = []
    fonts_used: set[str] = set()
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        ff = el.get("font-family")
        if ff:
            fonts_used.add(ff)
        style = el.get("style", "")
        m = re.search(r"font-family\s*:\s*([^;]+)", style)
        if m:
            fonts_used.add(m.group(1).strip())
        if tag in {"text", "tspan"}:
            t = "".join(el.itertext()).strip()
            if t:
                texts.append(t)
    joined = "\n".join(texts)
    non_ascii = sorted({ch for ch in joined if ord(ch) > 127 and not ch.isspace()})
    cjk_chars = [ch for ch in non_ascii if contains_cjk(ch)]
    math_symbols = [ch for ch in non_ascii if not contains_cjk(ch)]
    return {
        "text_nodes": len(texts),
        "has_cjk": bool(cjk_chars),
        "cjk_unique_count": len(cjk_chars),
        "non_ascii_symbols": "".join(math_symbols[:60]),
        "fonts_declared": sorted(fonts_used),
        "installed_fonts": discover_fonts(),
        "recommended_stack": recommended_font_stack(needs_cjk=bool(cjk_chars)),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--svg", type=Path, help="Optional SVG to inspect charset and fonts")
    ap.add_argument("--cjk", action="store_true", help="Prioritize CJK font in stack")
    args = ap.parse_args()
    if args.svg:
        print(json.dumps(inspect_svg_text_charset(args.svg), ensure_ascii=False, indent=2))
    else:
        info = discover_fonts()
        info["recommended_stack"] = recommended_font_stack(needs_cjk=args.cjk)
        print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
