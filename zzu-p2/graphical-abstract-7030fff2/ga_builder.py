"""Deterministic, publication-grade Graphical Abstract SVG studio (Elsevier/Cell/ACS/Nature presets, visual KPIs & mini-charts)."""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from font_utils import (
    contains_cjk,
    estimate_text_width_px,
    recommended_font_stack,
    wrap_text_lines,
)

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)

ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")

ASPECT_PRESETS: dict[str, tuple[int, int]] = {
    "nature_ga": (1200, 675),    # 16:9 widescreen
    "elsevier": (1328, 531),     # 5:2 journal banner
    "acs_toc": (1100, 480),      # ACS TOC (82.5 x 35 mm aspect)
    "cell_square": (1080, 1080), # 1:1 square
}

STAGE_THEMES = [
    ("#F0F6FC", "#1B5E91", "#1B5E91"),  # 1. Problem / Motivation (Deep Blue)
    ("#EEF8F3", "#0E7A5F", "#0E7A5F"),  # 2. Method / Mechanism (Emerald)
    ("#FFF5EB", "#C95B10", "#C95B10"),  # 3. Key Results (Warm Amber)
    ("#F5EFFA", "#6C3B94", "#6C3B94"),  # 4. Takeaway / Impact (Plum)
]


def _el(parent: ET.Element, tag: str, **attrs) -> ET.Element:
    clean = {k.replace("_", "-"): str(v) for k, v in attrs.items() if v is not None}
    return ET.SubElement(parent, f"{{{SVG_NS}}}{tag}", clean)


def _text(parent: ET.Element, x: float, y: float, content: str, size: float = 13.0, fill: str = "#132230", **attrs) -> ET.Element:
    node = _el(parent, "text", x=f"{x:g}", y=f"{y:g}", fill=fill, font_size=f"{size:g}", **attrs)
    node.text = content
    return node


def _draw_mini_bars(parent: ET.Element, x: float, y: float, w: float, h: float, chart: dict, accent: str) -> None:
    """Render an embedded source-grounded quantitative horizontal bar mini-chart inside a GA panel."""
    bars = chart.get("bars", [])
    if not bars:
        return
    title = chart.get("title", "")
    g = _el(parent, "g", id=f"ga-minichart-{chart.get('id', '1')}", data_source=chart.get("source", ""))
    if chart.get("source"):
        _el(g, "desc").text = str(chart["source"])
    _el(g, "rect", x=f"{x:g}", y=f"{y:g}", width=f"{w:g}", height=f"{h:g}", rx="8", fill="#FFFFFF", stroke="#D2DCE6", stroke_width="1.1")
    cur_y = y + 18
    if title:
        _text(g, x + 12, cur_y, title, size=11.0, fill="#1E354D", font_weight="bold")
        cur_y += 14
    values = [float(b["value"]) for b in bars]
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Mini-chart requires finite values")
    low, high = min(0.0, min(values)), max(0.0, max(values))
    unit = chart.get("unit", "")
    row_h = min(82.0, (y + h - cur_y - 10) / max(1, len(bars)))
    cur_y+=max(0,(y+h-cur_y-10-row_h*len(bars))/2)
    val_width=max(estimate_text_width_px(f"{b['value']}{unit}",10.2,bold=True) for b in bars)+20
    lbl_w=min(w*.43,max(54,max(estimate_text_width_px(str(b["label"]),10.2,bold=True) for b in bars)+20))
    bar_max_w=w-lbl_w-val_width
    label_lines=[wrap_text_lines(str(b["label"]),lbl_w-18,10.2,bold=True) for b in bars]
    if any(len(lines)*12+2>row_h or any(estimate_text_width_px(t,10.2,bold=True)>lbl_w-14 for t in lines) for lines in label_lines):
        raise ValueError("Mini-chart label too long; increase panel space or shorten the label")
    if row_h < 15 or bar_max_w < 24:
        raise ValueError("Enlarge the mini-chart or reduce the number of rows")
    factor = bar_max_w / (high - low or 1.0)
    baseline = x + lbl_w - low * factor
    _el(g, "line", x1=baseline, x2=baseline, y1=cur_y, y2=cur_y+len(bars)*row_h, stroke="#64748B", stroke_width="0.8")

    for idx, b in enumerate(bars):
        val = float(b["value"])
        by = cur_y + idx * row_h
        bw = abs(val) * factor
        col = accent if b.get("highlight", idx == len(bars) - 1) else "#8FA4B8"
        by+=(row_h-17)/2
        for k,line in enumerate(label_lines[idx]):
            _text(g,x+10,by+13+12*(k-(len(label_lines[idx])-1)/2),line,size=10.2,fill="#24384D",font_weight="bold" if b.get("highlight") else "normal")
        bh=min(32,row_h*.55)
        _el(g, "rect", x=baseline + min(0, val)*factor, y=by+8.5-bh/2, width=bw, height=bh,
            id=f"{g.get('id')}-bar-{idx+1}", data_value=str(b["value"]),
            data_source=b.get("source",chart.get("source","")), fill=col)
        val_col = col if b.get("highlight", idx == len(bars) - 1) else "#3B5166"
        _text(g, x + lbl_w + bar_max_w + 6, by + 13, f"{b['value']}{unit}", size=10.2, fill=val_col, font_weight="bold")


def _draw_flow_nodes(parent: ET.Element, x: float, y: float, w: float, h: float, steps: list[dict], accent: str) -> None:
    """Render clean vertical visual flow steps inside a Problem or Method GA column."""
    if not steps:
        return
    n = len(steps)
    gap = 18.0
    card_h = min(155.0, (h - gap * max(0, n - 1)) / max(1, n))
    y+=max(0,(h-n*card_h-gap*(n-1))/2)
    for idx, st in enumerate(steps):
        cy = y + idx * (card_h + gap)
        sid = st.get("id", f"step-{idx + 1}")
        sg = _el(parent, "g", id=f"ga-node-{sid}", data_source=st.get("source", ""))
        if st.get("source"):
            _el(sg, "desc").text = str(st["source"])
        _el(sg, "rect", x=f"{x:g}", y=f"{cy:g}", width=f"{w:g}", height=f"{card_h:g}", rx="8", fill="#FFFFFF", stroke=accent, stroke_width="1.5")
        _el(sg, "rect", x=f"{x:g}", y=f"{cy:g}", width="5", height=f"{card_h:g}", rx="2.5", fill=accent)
        detail=st.get("detail","")
        for fs in (16,15,14,13,12,11):
            title_lines=wrap_text_lines(st["label"],w-30,fs,bold=True)
            det_lines=wrap_text_lines(detail,w-30,fs-2) if detail else []
            block=len(title_lines)*fs*1.25+len(det_lines)*(fs-2)*1.3+(6 if detail else 0)
            if block<=card_h-12:
                break
        else:
            raise ValueError(f"Step {sid} would be truncated; shorten it or enlarge the panel")
        cur_ty=cy+(card_h-block)/2+fs
        for li,ln in enumerate(title_lines):
            _text(sg,x+14,cur_ty,ln,size=fs,fill="#132230",font_weight="bold",id=f"label-{sid}-{li+1}")
            cur_ty+=fs*1.25
        for dl in det_lines:
            _text(sg,x+14,cur_ty+4,dl,size=fs-2,fill="#455B70")
            cur_ty+=(fs-2)*1.3
        if idx < n - 1:
            ax = x + w / 2.0
            ay0, ay1 = cy + card_h + 2, cy + card_h + gap - 2
            _el(parent, "line", x1=f"{ax:g}", y1=f"{ay0:g}", x2=f"{ax:g}", y2=f"{ay1 - 5:g}", stroke=accent, stroke_width="2.0")
            _el(parent, "polygon", points=f"{ax:g},{ay1:g} {ax - 4.5:g},{ay1 - 7:g} {ax + 4.5:g},{ay1 - 7:g}", fill=accent)


def build_graphical_abstract(plan: dict) -> tuple[ET.Element, dict]:
    """Build deterministic multi-column Graphical Abstract SVG and provenance manifest."""
    needs_cjk = contains_cjk(json.dumps(plan, ensure_ascii=False))
    font_stack = plan.get("font_family") or recommended_font_stack(needs_cjk=needs_cjk)
    preset = plan.get("aspect_preset", "nature_ga")
    default_w, default_h = ASPECT_PRESETS.get(preset, (1200, 675))
    width, height = [float(v) for v in plan.get("size", [default_w, default_h])]

    stages = plan.get("stages", [])
    if not (2 <= len(stages) <= 4):
        raise ValueError("Graphical Abstract requires 2 to 4 visual narrative stages (Problem -> Method -> Results -> Conclusion)")

    provenance: dict = {
        "title": plan.get("title", ""),
        "aspect_preset": preset,
        "canvas": [width, height],
        "font_family": font_stack,
        "stages": [],
        "kpis": [],
        "uncertainties": list(plan.get("uncertainties", [])),
    }

    root = ET.Element(f"{{{SVG_NS}}}svg", {"width": f"{width:g}", "height": f"{height:g}", "viewBox": f"0 0 {width:g} {height:g}", "font-family": font_stack})
    bg_layer = _el(root, "g", id="layer-background")
    stage_layer = _el(root, "g", id="layer-stages")
    arrow_layer = _el(root, "g", id="layer-transitions")
    content_layer = _el(root, "g", id="layer-content")
    takeaway_layer = _el(root, "g", id="layer-takeaway")

    # Background & Clean Print-Friendly Header Banner
    _el(bg_layer, "rect", x="0", y="0", width=f"{width:g}", height=f"{height:g}", fill="#FFFFFF")
    header_h = 62.0
    _el(bg_layer, "rect", x="16", y="8", width=f"{width - 32:g}", height=f"{header_h - 8:g}", rx="8", fill="#F3F7FB", stroke="#CFE0EE", stroke_width="1.2")
    _el(bg_layer, "rect", x="16", y="8", width="6", height=f"{header_h - 8:g}", rx="3", fill="#0F2C47")
    _text(bg_layer, 34, 34, plan.get("title", "Graphical Abstract"), size=18.5, fill="#0F2C47", font_weight="bold", id="ga-title")
    if plan.get("subtitle"):
        _text(bg_layer, 34, 52, plan["subtitle"], size=11.0, fill="#3D556E", id="ga-subtitle")

    # Horizontal Stage Columns
    margin_x = 24.0
    col_gap = 28.0
    top_y = header_h + 18.0
    bottom_h = 54.0
    stage_h = height - top_y - bottom_h - 14.0
    n_st = len(stages)
    col_w = (width - 2 * margin_x - col_gap * (n_st - 1)) / n_st

    for idx, st in enumerate(stages):
        sid = st.get("id", f"stage-{idx + 1}")
        if not str(st.get("source", "")).strip():
            raise ValueError(f"Stage '{sid}' missing primary source locator")
        fill, stroke, accent = STAGE_THEMES[idx % len(STAGE_THEMES)]
        sx = margin_x + idx * (col_w + col_gap)
        sy = top_y

        sg = _el(stage_layer, "g", id=f"stage-{sid}", data_source=st["source"])
        _el(sg, "desc").text = str(st["source"])
        _el(sg, "rect", x=f"{sx:g}", y=f"{sy:g}", width=f"{col_w:g}", height=f"{stage_h:g}", rx="12", fill=fill, stroke=stroke, stroke_width="1.6")
        # Numbered Stage Header Ribbon
        _el(sg, "rect", x=f"{sx:g}", y=f"{sy:g}", width=f"{col_w:g}", height="36", rx="12", fill=accent)
        _el(sg, "rect", x=f"{sx:g}", y=f"{sy + 22:g}", width=f"{col_w:g}", height="14", fill=accent)
        _el(sg, "circle", cx=f"{sx + 20:g}", cy=f"{sy + 18:g}", r="10.5", fill="#FFFFFF")
        _text(sg, sx + 20, sy + 22, str(idx + 1), size=12.0, fill=accent, font_weight="bold", text_anchor="middle")
        _text(sg, sx + 38, sy + 22.5, st["label"], size=13.2, fill="#FFFFFF", font_weight="bold", id=f"stage-label-{sid}")

        # Big Chevron Connector Arrow to Next Stage
        if idx < n_st - 1:
            ax0 = sx + col_w + 5
            ax1 = sx + col_w + col_gap - 5
            ay = sy + stage_h / 2.0
            _el(arrow_layer, "polygon", points=f"{ax0:g},{ay - 12:g} {ax1 - 8:g},{ay - 12:g} {ax1:g},{ay:g} {ax1 - 8:g},{ay + 12:g} {ax0:g},{ay + 12:g} {ax0 + 5:g},{ay:g}", fill="#334E68", opacity="0.82")

        # Inner Stage Content Area
        ix, iy, iw, ih = sx + 14.0, sy + 48.0, col_w - 28.0, stage_h - 60.0
        cur_y = iy

        # Optional KPI Metric Highlight Cards (e.g., '94.2%', '3.4x')
        kpis = st.get("kpis", [])
        if kpis:
            kw = (iw - 10.0 * max(0, len(kpis) - 1)) / max(1, len(kpis))
            kh = min(102.0,ih*.24)
            for ki, kpi in enumerate(kpis):
                if not str(kpi.get("source", "")).strip():
                    raise ValueError(f"KPI '{kpi.get('value')}' missing source locator")
                kx = ix + ki * (kw + 10.0)
                kg = _el(content_layer, "g", id=f"kpi-{sid}-{ki + 1}", data_source=kpi["source"])
                _el(kg, "desc").text = str(kpi["source"])
                _el(kg, "rect", x=f"{kx:g}", y=f"{cur_y:g}", width=f"{kw:g}", height=f"{kh:g}", rx="8", fill="#FFFFFF", stroke=accent, stroke_width="1.6")
                _text(kg, kx + kw / 2.0, cur_y + kh*.48, str(kpi["value"]), size=min(25,kh*.32), fill=accent, font_weight="bold", text_anchor="middle", id=f"kpi-val-{sid}-{ki + 1}")
                _text(kg, kx + kw / 2.0, cur_y + kh*.77, str(kpi["label"]), size=11.5, fill="#24384D", font_weight="bold", text_anchor="middle")
                provenance["kpis"].append({"stage": sid, **kpi})
            cur_y += kh + 14.0

        # Optional Embedded Quantitative Mini-Chart
        if st.get("mini_chart"):
            mh = (iy+ih)-cur_y-((12+78*len(st["steps"])) if st.get("steps") else 0)
            chart=dict(st["mini_chart"])
            chart.setdefault("id",sid)
            chart.setdefault("source",st.get("source",""))
            for bar in chart["bars"]:
                if not (bar.get("source") or chart.get("source")):
                    raise ValueError("Mini-chart value missing source locator")
                provenance.setdefault("bar_values",[]).append(dict(stage=sid,label=bar["label"],value=bar["value"],unit=chart.get("unit",""),source=bar.get("source") or chart.get("source")))
            _draw_mini_bars(content_layer, ix, cur_y, iw, mh, chart, accent)
            cur_y += mh + 12.0

        # Optional Visual Flow Nodes / Mechanism Cards
        if st.get("steps"):
            _draw_flow_nodes(content_layer, ix, cur_y, iw, (iy + ih) - cur_y, st["steps"], accent)

        provenance["stages"].append({"id": f"stage-{sid}", "label": st["label"], "source": st["source"]})

    # Bottom Core Takeaway Banner
    ty = height - bottom_h
    _el(takeaway_layer, "rect", x="24", y=f"{ty:g}", width=f"{width - 48:g}", height="38", rx="8", fill="#F4F7FA", stroke="#1B5E91", stroke_width="1.3")
    takeaway = plan.get("takeaway", "")
    if takeaway:
        _text(takeaway_layer, width / 2.0, ty + 23.5, takeaway, size=12.8, fill="#0F2C47", font_weight="bold", text_anchor="middle", id="ga-takeaway")
    note = plan.get("scale_note") or ("Graphical Abstract — visual summary grounded in primary source; schematic elements not to physical scale" if not needs_cjk else "图形摘要（基于原始论文数据与机制构建；示意图部分非物理比例）")
    _text(takeaway_layer, width - 24, height - 4, note, size=9.2, fill="#607385", text_anchor="end", id="ga-footer")
    return root, provenance


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    root, prov = build_graphical_abstract(plan)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(args.output, encoding="utf-8", xml_declaration=True)
    src_out = args.output.with_suffix(".sources.json")
    src_out.write_text(json.dumps(prov, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"svg": str(args.output), "sources": str(src_out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
