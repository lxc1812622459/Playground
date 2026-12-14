"""Cross-platform font discovery and CJK-aware text width/line-count estimation for academic slides."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path

LATIN_CANDIDATES = [
    "DejaVu Sans",
    "Liberation Sans",
    "Noto Sans",
    "Calibri",
    "Arial",
    "Segoe UI",
    "Helvetica",
]

CJK_CANDIDATES = [
    "Noto Sans CJK SC",
    "Noto Sans SC",
    "Source Han Sans SC",
    "WenQuanYi Zen Hei",
    "WenQuanYi Micro Hei",
    "Microsoft YaHei",
    "SimHei",
    "PingFang SC",
]


def discover_fonts() -> dict:
    families: set[str] = set()
    method = "none"
    fc_list = shutil.which("fc-list")
    if fc_list:
        try:
            proc = subprocess.run([fc_list, ":", "family"], capture_output=True, text=True, timeout=10, check=False)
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
        dirs = []
        if os.name == "nt":
            dirs.append(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts")
            la = os.environ.get("LOCALAPPDATA")
            if la:
                dirs.append(Path(la) / "Microsoft" / "Windows" / "Fonts")
        else:
            dirs.extend([Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".local/share/fonts"])
        file_map = {
            "dejavusans": "DejaVu Sans",
            "liberationsans": "Liberation Sans",
            "notosanscjk": "Noto Sans CJK SC",
            "notosanssc": "Noto Sans SC",
            "notosans": "Noto Sans",
            "wqy-zenhei": "WenQuanYi Zen Hei",
            "msyh": "Microsoft YaHei",
            "simhei": "SimHei",
            "arial": "Arial",
            "calibri": "Calibri",
            "segoeui": "Segoe UI",
        }
        for root in dirs:
            if not root.exists():
                continue
            for p in root.rglob("*"):
                if p.suffix.lower() not in {".ttf", ".otf", ".ttc"}:
                    continue
                low = p.stem.lower().replace(" ", "").replace("_", "")
                for key, fam in file_map.items():
                    if key in low:
                        families.add(fam)

    lmap = {f.lower(): f for f in families}
    latin = [lmap[c.lower()] for c in LATIN_CANDIDATES if c.lower() in lmap]
    cjk = [lmap[c.lower()] for c in CJK_CANDIDATES if c.lower() in lmap]
    return {"method": method, "total_discovered": len(families), "latin": latin, "cjk": cjk}


def best_slide_fonts(needs_cjk: bool = False) -> tuple[str, str]:
    """Return (latin_font, cjk_font) grounded in actually installed fonts."""
    info = discover_fonts()
    latin = info["latin"][0] if info["latin"] else "DejaVu Sans"
    cjk = info["cjk"][0] if info["cjk"] else (latin if not needs_cjk else "Noto Sans CJK SC")
    if os.name=="nt" and needs_cjk and "Microsoft YaHei" in info["cjk"]:
        cjk="Microsoft YaHei"
    return latin, cjk


def contains_cjk(text: str) -> bool:
    return any(0x4E00 <= ord(ch) <= 0x9FFF or 0x3400 <= ord(ch) <= 0x4DBF or 0x3000 <= ord(ch) <= 0x303F for ch in text)


def estimate_text_width_pt(text: str, font_pt: float, bold: bool = False) -> float:
    w = 0.0
    for ch in text:
        ea = unicodedata.east_asian_width(ch)
        if ea in {"W", "F"}:
            w += 1.02 * font_pt
        elif ch in "ilIj1.,:;|!' ":
            w += 0.34 * font_pt
        elif ch in "mwMW@%#&":
            w += 0.84 * font_pt
        elif ch.isupper():
            w += 0.68 * font_pt
        else:
            w += 0.56 * font_pt
    return w * (1.06 if bold else 1.0)


def estimate_wrapped_lines(text: str, box_width_pt: float, font_pt: float, bold: bool = False) -> int:
    """Estimate how many wrapped lines `text` takes inside `box_width_pt`."""
    usable_w = max(24.0, box_width_pt)
    total = 0
    for para in text.split("\n"):
        para = para.strip()
        if not para:
            total += 1
            continue
        pw = estimate_text_width_pt(para, font_pt, bold=bold)
        total += max(1, int((pw + usable_w - 0.1) // usable_w))
    return total


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cjk", action="store_true")
    args = ap.parse_args()
    info = discover_fonts()
    latin, cjk = best_slide_fonts(needs_cjk=args.cjk)
    info["recommended_latin"] = latin
    info["recommended_cjk"] = cjk
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
