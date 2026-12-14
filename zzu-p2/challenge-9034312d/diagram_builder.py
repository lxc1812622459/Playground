"""Publication-grade layered SVG builder for experimental apparatus and technical roadmaps."""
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
from routing import route_orthogonal, simplify_points

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)

ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")

# Colorblind-safe scientific palette (Okabe-Ito / Nature-inspired)
FLOW_STYLES: dict[str, dict] = {
    "material": {"color": "#0072B2", "dash": "", "arrow": "filled", "width": 2.4, "label": "Material flow", "label_zh": "物料流向"},
    "energy": {"color": "#D55E00", "dash": "10 4", "arrow": "filled", "width": 2.4, "label": "Energy / Heat", "label_zh": "能量 / 热流"},
    "signal": {"color": "#7A3E9D", "dash": "6 4", "arrow": "open", "width": 2.1, "label": "Signal / Control", "label_zh": "信号 / 控制"},
    "sequence": {"color": "#1F3A52", "dash": "", "arrow": "filled", "width": 2.2, "label": "Process step", "label_zh": "步骤顺序"},
    "feedback": {"color": "#009E73", "dash": "8 3 2 3", "arrow": "filled", "width": 2.1, "label": "Feedback / Recycle", "label_zh": "反馈 / 回流"},
    "waste": {"color": "#5C6770", "dash": "3 4", "arrow": "filled", "width": 2.0, "label": "Waste / Exhaust", "label_zh": "废料 / 尾气"},
    "undirected": {"color": "#4A6572", "dash": "", "arrow": "none", "width": 2.1, "label": "Undirected link", "label_zh": "无向关联"},
    "inhibits": {"color": "#B83A2D", "dash": "", "arrow": "blunt", "width": 2.2, "label": "Inhibition / Stop", "label_zh": "抑制 / 终止"},
}

ROLE_THEMES: dict[str, tuple[str, str, str]] = {
    # role -> (fill, stroke, accent_header)
    "module": ("#F4F8FB", "#2E5B7C", "#2E5B7C"),
    "reactor": ("#EEF6FA", "#0072B2", "#0072B2"),
    "tank": ("#F0F7F4", "#008060", "#008060"),
    "pump": ("#EDF5FA", "#1B6CA8", "#1B6CA8"),
    "valve": ("#FFF7EE", "#C96A1B", "#C96A1B"),
    "sensor": ("#F6F1FA", "#6E3B8E", "#6E3B8E"),
    "detector": ("#F6F1FA", "#6E3B8E", "#6E3B8E"),
    "laser": ("#FFF2EE", "#C94A29", "#C94A29"),
    "heater": ("#FFF3EB", "#D55E00", "#D55E00"),
    "cooler": ("#ECF7FD", "#0077B6", "#0077B6"),
    "filter": ("#F2F8F5", "#2A7F62", "#2A7F62"),
    "controller": ("#F2F3F8", "#3B4B75", "#3B4B75"),
    "mixer": ("#EEF7F8", "#1F7A8C", "#1F7A8C"),
    "sample": ("#FBF7EE", "#9A6B16", "#9A6B16"),
    "step": ("#F5F8FC", "#2C5282", "#2C5282"),
    "decision": ("#FFF9EB", "#B7791F", "#B7791F"),
    "milestone": ("#EEF8F3", "#1E7B57", "#1E7B57"),
    "terminal": ("#F3F4F6", "#4A5568", "#4A5568"),
}

PHASE_PALETTE = [
    ("#EEF5FB", "#2B6CB0"),
    ("#EEF8F3", "#2F855A"),
    ("#F6F1FA", "#6B46C1"),
    ("#FFF6EC", "#C05621"),
    ("#F0F7F8", "#2C7A7B"),
]


def _el(parent: ET.Element, tag: str, **attrs) -> ET.Element:
    clean = {k.replace("_", "-"): str(v) for k, v in attrs.items() if v is not None}
    return ET.SubElement(parent, f"{{{SVG_NS}}}{tag}", clean)


def _text(parent: ET.Element, x: float, y: float, content: str, size: float = 13, fill: str = "#162433", **attrs) -> ET.Element:
    node = _el(parent, "text", x=f"{x:g}", y=f"{y:g}", fill=fill, font_size=f"{size:g}", **attrs)
    node.text = content
    return node


def _draw_role_icon(parent: ET.Element, role: str, cx: float, cy: float, color: str) -> None:
    """Draw a clean, minimal vector scientific equipment glyph at (cx, cy) within ~18x18 px."""
    g = _el(parent, "g", fill="none", stroke=color, stroke_width="1.5", stroke_linecap="round", stroke_linejoin="round")
    if role == "pump":
        _el(g, "circle", cx=f"{cx:g}", cy=f"{cy:g}", r="7.5", fill="#FFFFFF")
        _el(g, "polygon", points=f"{cx-3:g},{cy-4.5:g} {cx+5:g},{cy:g} {cx-3:g},{cy+4.5:g}", fill=color)
    elif role == "valve":
        _el(g, "polygon", points=f"{cx-7:g},{cy-5:g} {cx:g},{cy:g} {cx-7:g},{cy+5:g}", fill="#FFFFFF")
        _el(g, "polygon", points=f"{cx+7:g},{cy-5:g} {cx:g},{cy:g} {cx+7:g},{cy+5:g}", fill="#FFFFFF")
        _el(g, "line", x1=f"{cx:g}", y1=f"{cy:g}", x2=f"{cx:g}", y2=f"{cy-7:g}")
        _el(g, "line", x1=f"{cx-4:g}", y1=f"{cy-7:g}", x2=f"{cx+4:g}", y2=f"{cy-7:g}")
    elif role in {"reactor", "tank"}:
        _el(g, "rect", x=f"{cx-6.5:g}", y=f"{cy-5.5:g}", width="13", height="11", rx="3", fill="#FFFFFF")
        _el(g, "line", x1=f"{cx-6.5:g}", y1=f"{cy+1:g}", x2=f"{cx+6.5:g}", y2=f"{cy+1:g}")
    elif role in {"sensor", "detector"}:
        _el(g, "circle", cx=f"{cx:g}", cy=f"{cy:g}", r="7", fill="#FFFFFF")
        _el(g, "path", d=f"M {cx-4:g} {cy+1:g} Q {cx-2:g} {cy-4:g} {cx:g} {cy+1:g} T {cx+4:g} {cy+1:g}")
    elif role == "laser":
        _el(g, "rect", x=f"{cx-7:g}", y=f"{cy-4:g}", width="9", height="8", rx="1.5", fill="#FFFFFF")
        _el(g, "line", x1=f"{cx+2:g}", y1=f"{cy:g}", x2=f"{cx+8:g}", y2=f"{cy:g}", stroke_width="2")
    elif role in {"heater", "cooler"}:
        _el(g, "rect", x=f"{cx-7:g}", y=f"{cy-6:g}", width="14", height="12", rx="2", fill="#FFFFFF")
        _el(g, "polyline", points=f"{cx-4.5:g},{cy+3:g} {cx-2:g},{cy-3:g} {cx+0.5:g},{cy+3:g} {cx+3:g},{cy-3:g} {cx+4.5:g},{cy+1:g}")
    elif role == "filter":
        _el(g, "rect", x=f"{cx-6.5:g}", y=f"{cy-6:g}", width="13", height="12", rx="1.5", fill="#FFFFFF")
        _el(g, "line", x1=f"{cx-6.5:g}", y1=f"{cy-2:g}", x2=f"{cx+6.5:g}", y2=f"{cy-2:g}", stroke_dasharray="2 2")
        _el(g, "line", x1=f"{cx-6.5:g}", y1=f"{cy+2:g}", x2=f"{cx+6.5:g}", y2=f"{cy+2:g}", stroke_dasharray="2 2")
    elif role == "controller":
        _el(g, "rect", x=f"{cx-7:g}", y=f"{cy-5.5:g}", width="14", height="9.5", rx="1.5", fill="#FFFFFF")
        _el(g, "line", x1=f"{cx-3.5:g}", y1=f"{cy+6.5:g}", x2=f"{cx+3.5:g}", y2=f"{cy+6.5:g}")
        _el(g, "line", x1=f"{cx:g}", y1=f"{cy+4:g}", x2=f"{cx:g}", y2=f"{cy+6.5:g}")
    elif role == "mixer":
        _el(g, "circle", cx=f"{cx:g}", cy=f"{cy:g}", r="7", fill="#FFFFFF")
        _el(g, "line", x1=f"{cx-4.5:g}", y1=f"{cy-4.5:g}", x2=f"{cx+4.5:g}", y2=f"{cy+4.5:g}")
        _el(g, "line", x1=f"{cx+4.5:g}", y1=f"{cy-4.5:g}", x2=f"{cx-4.5:g}", y2=f"{cy+4.5:g}")
    elif role == "sample":
        _el(g, "path", d=f"M {cx-3:g} {cy-6.5:g} L {cx-3:g} {cy-1:g} L {cx-6.5:g} {cy+6:g} L {cx+6.5:g} {cy+6:g} L {cx+3:g} {cy-1:g} L {cx+3:g} {cy-6.5:g} Z", fill="#FFFFFF")


def _draw_stroked_polyline(parent: ET.Element, points: list[tuple[float, float]], color: str, width: float, dash: str) -> None:
    """Draw solid polyline or renderer-independent vector dashed path (handles multi-value dash-dot patterns)."""
    if not dash:
        _el(
            parent,
            "polyline",
            points=" ".join(f"{p[0]:g},{p[1]:g}" for p in points),
            fill="none",
            stroke=color,
            stroke_width=f"{width:g}",
            stroke_linejoin="round",
            stroke_linecap="round",
        )
        return
    pattern = [float(v) for v in dash.split()]
    if len(pattern) % 2 == 1:
        pattern = pattern * 2
    commands: list[str] = []
    pat_idx = 0
    pat_rem = pattern[0]
    drawing = True
    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        seg_len = math.hypot(x2 - x1, y2 - y1)
        if seg_len < 1e-6:
            continue
        ux, uy = (x2 - x1) / seg_len, (y2 - y1) / seg_len
        pos = 0.0
        while pos < seg_len - 1e-6:
            step = min(pat_rem, seg_len - pos)
            if drawing and step > 0.2:
                sx, sy = x1 + ux * pos, y1 + uy * pos
                ex, ey = x1 + ux * (pos + step), y1 + uy * (pos + step)
                commands.append(f"M{sx:g} {sy:g} L{ex:g} {ey:g}")
            pos += step
            pat_rem -= step
            if pat_rem <= 1e-6:
                pat_idx = (pat_idx + 1) % len(pattern)
                pat_rem = pattern[pat_idx]
                drawing = not drawing
    _el(
        parent,
        "path",
        d=" ".join(commands),
        fill="none",
        stroke=color,
        stroke_width=f"{width:g}",
        stroke_linecap="round",
        data_dasharray=dash,
    )


def _draw_arrowhead(parent: ET.Element, prev_pt: tuple[float, float], tip_pt: tuple[float, float], color: str, style: str) -> None:
    if style == "none":
        return
    dx = tip_pt[0] - prev_pt[0]
    dy = tip_pt[1] - prev_pt[1]
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return
    ux, uy = dx / dist, dy / dist
    if style == "blunt":
        bx, by = tip_pt[0] - 2.5 * ux, tip_pt[1] - 2.5 * uy
        _el(
            parent,
            "line",
            x1=f"{bx - 6 * uy:g}",
            y1=f"{by + 6 * ux:g}",
            x2=f"{bx + 6 * uy:g}",
            y2=f"{by - 6 * ux:g}",
            stroke=color,
            stroke_width="2.6",
        )
        return
    bx, by = tip_pt[0] - 10.5 * ux, tip_pt[1] - 10.5 * uy
    left = (bx - 4.8 * uy, by + 4.8 * ux)
    right = (bx + 4.8 * uy, by - 4.8 * ux)
    if style == "open":
        _el(
            parent,
            "polyline",
            points=f"{left[0]:g},{left[1]:g} {tip_pt[0]:g},{tip_pt[1]:g} {right[0]:g},{right[1]:g}",
            fill="none",
            stroke=color,
            stroke_width="2.1",
            stroke_linecap="round",
            stroke_linejoin="round",
        )
    else:
        _el(
            parent,
            "polygon",
            points=f"{tip_pt[0]:g},{tip_pt[1]:g} {left[0]:g},{left[1]:g} {right[0]:g},{right[1]:g}",
            fill=color,
        )


def _port_coords(box: list[float], side: str, position: float = 0.5) -> tuple[float, float]:
    x, y, w, h = box
    pos = min(max(float(position), 0.08), 0.92)
    return {
        "left": (x, y + h * pos),
        "right": (x + w, y + h * pos),
        "top": (x + w * pos, y),
        "bottom": (x + w * pos, y + h),
    }[side]


def _auto_side_pair(box_a: list[float], box_b: list[float]) -> tuple[str, str]:
    ax, ay, aw, ah = box_a
    bx, by, bw, bh = box_b
    dx = (bx + bw / 2) - (ax + aw / 2)
    dy = (by + bh / 2) - (ay + ah / 2)
    if abs(dx) >= abs(dy):
        return ("right", "left") if dx >= 0 else ("left", "right")
    return ("bottom", "top") if dy >= 0 else ("top", "bottom")


def _detect_needs_cjk(plan: dict) -> bool:
    blob = json.dumps(plan, ensure_ascii=False)
    return contains_cjk(blob)


def _param_rows(params,width):
    lines=[]
    used=0
    for p in params:
        text=str(p)
        span=estimate_text_width_px(text,10.0,bold=True)+12
        if span>width-20:raise ValueError(f"Parameter too wide for component: {text}")
        if not lines or used+span>width-20:
            lines.append([])
            used=0
        lines[-1].append((text,span))
        used+=span+5
    return lines


def _auto_height(step,w):
    if step.get("role")=="decision":
        return max(92,40+26*len(wrap_text_lines(step["label"],w*.62,12.5,bold=True)))
    fs=float(step.get("font_size",13.5))
    reserve=max(50,26+len(str(step.get("step_no","")))*8.5+10)
    titles=wrap_text_lines(step["label"],w-reserve,fs,bold=True)
    detail=wrap_text_lines(step["detail"],w-24,11) if step.get("detail") else []
    return max(92,math.ceil(31+1.22*fs*len(titles)+13.5*len(detail)+21*len(_param_rows(step.get('params',[]),w))))


def _auto_layout_roadmap(plan: dict) -> tuple[list[dict], list[dict], list[float]]:
    """Compute clean phase swimlanes and step boxes when coordinates are omitted."""
    phases = plan.get("phases", [])
    steps = plan.get("steps") or plan.get("components") or []
    orientation = plan.get("orientation", "horizontal")

    phase_map = {p["id"]: idx for idx, p in enumerate(phases)}
    if len(phase_map)!=len(phases) or orientation not in {"horizontal","vertical"}:
        raise ValueError("Duplicate phase ID or invalid roadmap orientation")
    grouped: dict[str, list[dict]] = {p["id"]: [] for p in phases}
    unassigned: list[dict] = []
    for s in steps:
        pid = s.get("phase")
        if pid and pid not in grouped:
            raise ValueError(f"Unknown phase {pid} for {s['id']}")
        if pid in grouped:
            grouped[pid].append(s)
        else:
            unassigned.append(s)
    if unassigned:
        fallback_id = "_default"
        phases = [*phases, {"id": fallback_id, "label": "Workflow", "source": unassigned[0].get("source", "plan")}]
        grouped[fallback_id] = unassigned

    pad_x, pad_y = 28, 76
    col_w, col_gap = 250, 32
    card_w, card_h, card_gap = 216, 92, 26
    auto=not any("box" in step for step in steps)
    if auto and orientation=="horizontal" and phases:
        col_w=max(col_w,(960-2*pad_x-(len(phases)-1)*col_gap)/len(phases))
        card_w=col_w-34
    card_h=max([card_h]+[_auto_height(s,card_w) for s in steps if "box" not in s])
    zone_boxes: list[dict] = []
    placed_steps: list[dict] = []

    if orientation == "horizontal":
        max_rows = max((len(grouped[p["id"]]) for p in phases), default=1)
        lane_h = max(210, 68 + max_rows * (card_h + card_gap) + 34)
        total_w = max(960, pad_x * 2 + len(phases) * col_w + max(0, len(phases) - 1) * col_gap)
        total_h = pad_y + lane_h + 95
        for p_idx, phase in enumerate(phases):
            px = pad_x + p_idx * (col_w + col_gap)
            py = pad_y
            fill, stroke = PHASE_PALETTE[p_idx % len(PHASE_PALETTE)]
            zone_boxes.append({
                "id": phase["id"],
                "label": phase["label"],
                "subtitle": phase.get("subtitle", ""),
                "milestone": phase.get("milestone", ""),
                "box": [px, py, col_w, lane_h],
                "fill": phase.get("fill", fill),
                "stroke": phase.get("stroke", stroke),
                "source": phase.get("source", ""),
            })
            for r_idx, step in enumerate(grouped[phase["id"]]):
                item = dict(step)
                if "box" not in item:
                    sx = px + (col_w - card_w) / 2
                    sy = py + 58 + r_idx * (card_h + card_gap)
                    item["box"] = [sx, sy, card_w, card_h]
                placed_steps.append(item)
        return zone_boxes, placed_steps, [total_w, total_h]

    # Vertical swimlanes (phases stacked top to bottom)
    max_cols = max((len(grouped[p["id"]]) for p in phases), default=1)
    rail=210 if auto else 0
    lane_w=max(760,rail+44+max_cols*card_w+max(0,max_cols-1)*36)
    total_w=pad_x*2+lane_w
    py=pad_y
    for p_idx,phase in enumerate(phases):
        members=grouped[phase["id"]]
        count=max(1,len(members))
        cw=(lane_w-rail-44-(count-1)*36)/count if auto else card_w
        ch=max([92]+[_auto_height(m,cw) for m in members if "box" not in m])
        title=wrap_text_lines(phase["label"],rail-34,15,bold=True) if auto else []
        sub=wrap_text_lines(phase.get("subtitle",""),rail-34,11) if auto and phase.get("subtitle") else []
        milestone=wrap_text_lines(phase.get("milestone",""),rail-34,11,bold=True) if auto and phase.get("milestone") else []
        lane_h=max(ch+46,62+len(title)*20+(len(sub)+len(milestone))*15) if auto else ch+100
        fill,stroke=PHASE_PALETTE[p_idx%len(PHASE_PALETTE)]
        zone_boxes.append(dict(id=phase["id"],label=phase["label"],subtitle=phase.get("subtitle",""),
            milestone=phase.get("milestone",""),box=[pad_x,py,lane_w,lane_h],fill=phase.get("fill",fill),
            stroke=phase.get("stroke",stroke),source=phase.get("source",""),
            rail=rail,rail_lines=[title,sub,milestone]))
        for j,step in enumerate(members):
            item=dict(step)
            item.setdefault("box",[pad_x+rail+22+j*(cw+36),py+((lane_h-ch)/2 if auto else 56),cw,ch])
            placed_steps.append(item)
        py+=lane_h+26
    total_h=py+74
    return zone_boxes, placed_steps, [total_w, total_h]


def _auto_layout_apparatus(components: list[dict], size: list[float]) -> tuple[list[dict], list[float]]:
    """Fill in clean non-overlapping coordinates for any apparatus component missing `box`."""
    placed = []
    missing_idx = 0
    reserved=[c["box"] for c in components if "box" in c]
    cell_h=max([96]+[_auto_height(c,220) for c in components if "box" not in c])
    cols = 3
    for comp in components:
        item = dict(comp)
        if "box" not in item:
            while True:
                row,col=divmod(missing_idx,cols)
                missing_idx+=1
                x,y=52+col*310,92+row*(cell_h+72)
                if y>3200:raise ValueError("Not enough free space for automatic placement")
                if all(x+244<=a or x>=a+b+24 or y+cell_h+24<=v or y>=v+h+24 for a,v,b,h in reserved):
                    item["box"]=[x,y,220,cell_h]
                    reserved.append(item["box"])
                    break
        placed.append(item)
    max_x = max((c["box"][0] + c["box"][2] + 56 for c in placed), default=size[0])
    max_y = max((c["box"][1] + c["box"][3] + 100 for c in placed), default=size[1])
    return placed, [max(size[0], max_x), max(size[1], max_y)]


def build_diagram(plan: dict) -> tuple[ET.Element, dict]:
    """Build layered editable SVG root and structured provenance/IR manifest."""
    mode = plan.get("diagram_type", plan.get("mode", "apparatus"))
    needs_cjk = _detect_needs_cjk(plan)
    font_stack = plan.get("font_family") or recommended_font_stack(needs_cjk=needs_cjk)

    warnings: list[str] = []
    zones: list[dict] = list(plan.get("zones", []))
    raw_items = list(plan.get("components") or plan.get("steps") or [])

    if mode == "roadmap" and plan.get("phases") and not zones:
        auto_zones, items, auto_size = _auto_layout_roadmap(plan)
        zones = auto_zones
        size = list(plan.get("size") or auto_size)
    else:
        size = list(plan.get("size", [1120, 660]))
        items, size = _auto_layout_apparatus(raw_items, size)

    # Expand canvas automatically if zones/insets/components extend beyond initial size
    for z in zones:
        zx, zy, zw, zh = z["box"]
        size[0] = max(size[0], zx + zw + 32)
        size[1] = max(size[1], zy + zh + 92)
    for item in items:
        ix, iy, iw, ih = item["box"]
        size[0] = max(size[0], ix + iw + 36)
        size[1] = max(size[1], iy + ih + 96)

    width, height = float(size[0]), float(size[1])
    if not (360 <= width <= 4200 and 240 <= height <= 3200):
        raise ValueError(f"Canvas size out of supported range: {width}x{height}")

    # Validate components & ports
    comp_map: dict[str, dict] = {}
    port_map: dict[str, tuple[tuple[float, float], dict, str]] = {}
    provenance: dict = {
        "diagram_type": mode,
        "title": plan.get("title", ""),
        "font_family": font_stack,
        "canvas": [width, height],
        "zones": [],
        "components": [],
        "ports": [],
        "connections": [],
        "uncertainties": list(plan.get("uncertainties", [])),
        "warnings": warnings,
    }

    for item in items:
        cid = item["id"]
        if not ID_RE.fullmatch(cid) or cid in comp_map:
            raise ValueError(f"Invalid or duplicate component ID: {cid}")
        src = str(item.get("source", "")).strip()
        if not src:
            raise ValueError(f"Missing source locator for component: {cid}")
        comp_map[cid] = item
        for port in item.get("ports", []):
            pid = port["id"]
            addr = f"{cid}.{pid}"
            direction = port.get("direction", "bidirectional")
            if not ID_RE.fullmatch(pid) or addr in port_map or direction not in {"in", "out", "bidirectional", "undirected"}:
                raise ValueError(f"Invalid or duplicate port: {addr}")
            pt = _port_coords(item["box"], port["side"], port.get("position", 0.5))
            port_map[addr] = (pt, port, cid)
            provenance["ports"].append({
                "id": f"port-{addr}",
                "component": cid,
                "side": port["side"],
                "direction": direction,
                "source": port.get("source", src),
                "coordinates": [round(pt[0], 2), round(pt[1], 2)],
            })

    # Root SVG & layered structure
    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {
            "width": f"{width:g}",
            "height": f"{height:g}",
            "viewBox": f"0 0 {width:g} {height:g}",
            "font-family": font_stack,
        },
    )
    defs = _el(root, "defs")
    # Soft drop shadow filter (optional subtle elevation; degrades cleanly in PyMuPDF)
    bg_layer = _el(root, "g", id="layer-background")
    zones_layer = _el(root, "g", id="layer-zones")
    conn_layer = _el(root, "g", id="layer-connections")
    comp_layer = _el(root, "g", id="layer-components")
    port_layer = _el(root, "g", id="layer-ports")
    edge_label_layer = _el(root, "g", id="layer-edge-labels")
    ann_layer = _el(root, "g", id="layer-annotations")
    legend_layer = _el(root, "g", id="layer-legend")
    footer_layer = _el(root, "g", id="layer-footer")

    # Background & Title Header
    _el(bg_layer, "rect", x="0", y="0", width=f"{width:g}", height=f"{height:g}", fill="#FFFFFF")
    _el(bg_layer, "rect", x="0", y="0", width=f"{width:g}", height="58", fill="#F7FAFC")
    _el(bg_layer, "line", x1="0", y1="58", x2=f"{width:g}", y2="58", stroke="#DCE5EE", stroke_width="1.2")
    _text(bg_layer, 24, 34, plan.get("title", "Scientific Diagram"), size=20, fill="#0F2233", font_weight="bold", id="diagram-title")
    if plan.get("subtitle"):
        _text(bg_layer, 24, 51, plan["subtitle"], size=11.5, fill="#4A6075", id="diagram-subtitle")

    # Draw Zones / Phase Swimlanes
    for idx, zone in enumerate(zones):
        zid = zone.get("id", f"zone-{idx + 1}")
        zx, zy, zw, zh = zone["box"]
        default_fill, default_stroke = PHASE_PALETTE[idx % len(PHASE_PALETTE)]
        zfill = zone.get("fill", default_fill)
        zstroke = zone.get("stroke", default_stroke)
        zg = _el(zones_layer, "g", id=f"zone-{zid}", data_source=zone.get("source", ""))
        if zone.get("source"):
            _el(zg, "desc").text = str(zone["source"])
        dash = "6 4" if zone.get("dashed", mode == "apparatus") else None
        _el(zg, "rect", x=f"{zx:g}", y=f"{zy:g}", width=f"{zw:g}", height=f"{zh:g}", rx="10", fill=zfill, stroke=zstroke, stroke_width="1.4", stroke_dasharray=dash)
        if zone.get("rail"):
            rail=zone["rail"]
            _el(zg,"rect",x=zx,y=zy,width=rail,height=zh,rx=10,fill=zstroke,opacity=.09)
            title,sub,milestone=zone["rail_lines"]
            base=zy+27
            for k,ln in enumerate(title):
                _text(zg,zx+16,base,ln,size=15,fill="#17324F",font_weight="bold",id=f"zone-label-{zid}-{k}")
                base+=20
            for ln in sub:
                _text(zg,zx+16,base,ln,size=11,fill="#395269")
                base+=15
            if milestone:
                base=zy+zh-8-15*len(milestone)
                _el(zg,"line",x1=zx+16,x2=zx+rail-16,y1=base-13,y2=base-13,stroke=zstroke,stroke_width=.75)
                for ln in milestone:
                    _text(zg,zx+16,base+2,ln,size=11,fill="#243D53",font_weight="bold")
                    base+=15
            provenance["zones"].append(dict(id=f"zone-{zid}",label=zone["label"],source=zone.get("source",""),box=zone["box"],milestone=zone.get("milestone","")))
            continue
        # Header band
        _el(zg, "rect", x=f"{zx:g}", y=f"{zy:g}", width=f"{zw:g}", height="30", rx="10", fill=zstroke, opacity="0.14")
        _text(zg, zx + 12, zy + 20, zone["label"], size=13, fill="#13293D", font_weight="bold", id=f"zone-label-{zid}")
        if zone.get("subtitle"):
            _text(zg, zx + 12, zy + 42, zone["subtitle"], size=10.5, fill="#4A6075")
        if zone.get("milestone"):
            my = zy + zh - 26
            _el(zg, "rect", x=f"{zx + 10:g}", y=f"{my:g}", width=f"{zw - 20:g}", height="20", rx="5", fill="#FFFFFF", stroke=zstroke, stroke_width="1")
            _text(zg, zx + zw / 2, my + 14, zone["milestone"], size=10.5, fill=zstroke, font_weight="bold", text_anchor="middle")
        provenance["zones"].append({"id": f"zone-{zid}", "label": zone["label"], "source": zone.get("source", ""), "box": zone["box"]})

    # Draw Connections with obstacle-avoiding orthogonal routing & lane separation
    all_boxes = [tuple(c["box"]) for c in comp_map.values()]
    for zone in zones:
        if zone.get("rail"):
            a,b,_,h=zone["box"]
            all_boxes.append((a,b,zone["rail"],h))
    label_obstacles=list(all_boxes)
    used_segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
    used_kinds: set[str] = set()
    conn_ids: set[str] = set()

    for idx, edge in enumerate(plan.get("connections", []), start=1):
        eid = edge.get("id", f"c{idx}")
        if not ID_RE.fullmatch(eid) or eid in conn_ids:
            raise ValueError(f"Invalid or duplicate connection ID: {eid}")
        conn_ids.add(eid)
        src = str(edge.get("source", "")).strip()
        if not src:
            raise ValueError(f"Missing source locator for connection: {eid}")

        kind = edge.get("kind", "sequence" if mode == "roadmap" else "material")
        if kind not in FLOW_STYLES:
            raise ValueError(f"Unknown connection kind '{kind}' on {eid}; supported: {sorted(FLOW_STYLES)}")
        style = FLOW_STYLES[kind]
        used_kinds.add(kind)

        # Resolve endpoints (port address 'comp.port' OR component ID 'comp')
        frm_ref = edge["from"]
        to_ref = edge["to"]
        if frm_ref in port_map:
            start, origin_port, origin_cid = port_map[frm_ref]
            side_a = origin_port["side"]
            if origin_port.get("direction") == "in" and kind != "undirected" and not edge.get("bidirectional"):
                raise ValueError(f"Connection {eid} exits an 'in'-only port {frm_ref}")
        elif frm_ref in comp_map:
            origin_cid = frm_ref
            target_cid = to_ref.split(".")[0] if to_ref in port_map else to_ref
            if target_cid not in comp_map:
                raise ValueError(f"Unknown destination '{to_ref}' on connection {eid}")
            side_a, _ = _auto_side_pair(comp_map[origin_cid]["box"], comp_map[target_cid]["box"])
            side_a = edge.get("from_side", side_a)
            start = _port_coords(comp_map[origin_cid]["box"], side_a, edge.get("from_pos", 0.5))
        else:
            raise ValueError(f"Unknown origin '{frm_ref}' on connection {eid}")

        if to_ref in port_map:
            end, dest_port, dest_cid = port_map[to_ref]
            side_b = dest_port["side"]
            if dest_port.get("direction") == "out" and kind != "undirected" and not edge.get("bidirectional"):
                raise ValueError(f"Connection {eid} enters an 'out'-only port {to_ref}")
        elif to_ref in comp_map:
            dest_cid = to_ref
            _, side_b = _auto_side_pair(comp_map[origin_cid]["box"], comp_map[dest_cid]["box"])
            side_b = edge.get("to_side", side_b)
            end = _port_coords(comp_map[dest_cid]["box"], side_b, edge.get("to_pos", 0.5))
        else:
            raise ValueError(f"Unknown destination '{to_ref}' on connection {eid}")

        if edge.get("via"):
            points = simplify_points([start, *[tuple(p) for p in edge["via"]], end])
        else:
            points = route_orthogonal(
                start,
                end,
                side_a,
                side_b,
                all_boxes,
                (width, height),
                used_segments=used_segments,
                margin_top=62.0,
                margin_bottom=72.0,
            )

        from routing import _segment_hits_box
        if len(points)<2 or any(not (0<=x<=width and 0<=y<=height) for x,y in points):
            raise ValueError(f"Invalid route for {eid}: empty or outside canvas")
        for p,q in zip(points,points[1:]):
            if p==q or (abs(p[0]-q[0])>1e-6 and abs(p[1]-q[1])>1e-6):
                raise ValueError(f"Route {eid} requires distinct orthogonal waypoints")
            if any(_segment_hits_box(p,q,box) for box in all_boxes):
                raise ValueError(f"Route {eid} crosses a component; reposition the bend or port")
            used_segments.append((p,q))

        color = edge.get("color", style["color"])
        dash = "4 4" if edge.get("uncertain") else style["dash"]
        arrow_style = "none" if kind == "undirected" else style["arrow"]
        eg = _el(
            conn_layer,
            "g",
            id=f"link-{eid}",
            data_from=frm_ref,
            data_to=to_ref,
            data_kind=kind,
            data_source=src,
            data_status=edge.get("status", "uncertain" if edge.get("uncertain") else "supported"),
        )
        _el(eg, "desc").text = src
        _draw_stroked_polyline(eg, points, color, style["width"], dash)
        if len(points) >= 2:
            _draw_arrowhead(eg, points[-2], points[-1], color, arrow_style)
            if edge.get("bidirectional") and arrow_style != "none":
                _draw_arrowhead(eg, points[1], points[0], color, arrow_style)

        # Edge label with clean white halo pill placed above components so it is never clipped
        edge_label = edge.get("label", "")
        if edge.get("uncertain") and edge_label and "?" not in edge_label:
            edge_label = f"{edge_label} (?)"
        if edge_label:
            lw = estimate_text_width_px(edge_label, 11.2, bold=True) + 12
            if edge.get("label_at"):
                lx, ly = float(edge["label_at"][0]), float(edge["label_at"][1])
            else:
                best_seg = max(
                    range(len(points) - 1),
                    key=lambda k: math.hypot(points[k + 1][0] - points[k][0], points[k + 1][1] - points[k][1]),
                )
                seg_len = math.hypot(points[best_seg + 1][0] - points[best_seg][0], points[best_seg + 1][1] - points[best_seg][1])
                lx = (points[best_seg][0] + points[best_seg + 1][0]) / 2.0
                ly = (points[best_seg][1] + points[best_seg + 1][1]) / 2.0
                if seg_len < lw + 6:
                    ly -= 16.0
                else:
                    ly -= 3.0
            def free(cx,cy):
                x0,y0=cx-lw/2,cy-11.5
                return (x0>=5 and x0+lw<=width-5 and y0>=60 and y0+17<=height-68 and
                        all(x0+lw+3<=x or x+w+3<=x0 or y0+20<=y or y+h+3<=y0 for x,y,w,h in label_obstacles))
            leader=None
            if not free(lx,ly) and not edge.get("label_at"):
                candidates=[]
                for u,v in zip(points,points[1:]):
                    for ratio in (.5,.25,.75,.1,.9):
                        for dx,dy in ((0,0),(0,-14),(0,14),(0,-25),(0,25),(0,-38),(0,38),(0,-52),(0,52),(0,-64),(0,64),(lw/2+6,0),(-lw/2-6,0)):
                            cx=u[0]+ratio*(v[0]-u[0])+dx
                            cy=u[1]+ratio*(v[1]-u[1])+dy+3
                            if free(cx,cy):
                                candidates.append((math.hypot(cx-lx,cy-ly),cx,cy,cx-dx,cy-dy-3))
                if candidates:
                    _,lx,ly,tx,ty=min(candidates)
                    if math.hypot(lx-tx,ly-3-ty)>24 and not any(_segment_hits_box((tx,ty),(lx,ly-3),b) for b in all_boxes):
                        leader=(tx,ty)
            if not free(lx,ly):
                warnings.append(f"Check label_at for {eid}: possible overlap or clipping")
            label_obstacles.append((lx-lw/2,ly-11.5,lw,17))
            provenance.setdefault("label_boxes",{})[eid]=label_obstacles[-1]
            elg = _el(edge_label_layer, "g", id=f"link-label-group-{eid}")
            if leader:
                _el(elg,"line",x1=leader[0],y1=leader[1],x2=lx,y2=ly-3,stroke=color,stroke_width=.9,stroke_dasharray="2 3")
            _el(elg, "rect", x=f"{lx - lw / 2:g}", y=f"{ly - 11.5:g}", width=f"{lw:g}", height="17", rx="4", fill="#FFFFFF", fill_opacity="0.95", stroke=color, stroke_width="0.7", stroke_opacity="0.45")
            _text(elg, lx, ly + 1, edge_label, size=11.2, fill=color, font_weight="bold", text_anchor="middle", id=f"link-label-{eid}")

        provenance["connections"].append({
            "id": f"link-{eid}",
            "from": frm_ref,
            "to": to_ref,
            "kind": kind,
            "bidirectional": bool(edge.get("bidirectional")),
            "uncertain": bool(edge.get("uncertain")),
            "source": src,
            "label": edge_label,
            "route": [[round(p[0], 1), round(p[1], 1)] for p in points],
        })

    # Draw Components / Steps
    for cid, item in comp_map.items():
        x, y, w, h = [float(v) for v in item["box"]]
        role = item.get("role", "step" if mode == "roadmap" else "module")
        fill_def, stroke_def, accent_def = ROLE_THEMES.get(role, ROLE_THEMES["module"])
        fill = item.get("fill", fill_def)
        stroke = item.get("stroke", stroke_def)
        accent = item.get("accent", accent_def)
        src = str(item["source"])

        cg = _el(
            comp_layer,
            "g",
            id=f"component-{cid}",
            data_role=role,
            data_source=src,
            data_status=item.get("status", "supported"),
        )
        _el(cg, "desc").text = src

        if role == "decision":
            if item.get("params") or item.get("detail"):
                raise ValueError(f"Place decision details and parameters in a separate annotation for {cid}")
            mx, my = x + w / 2, y + h / 2
            _el(
                cg,
                "polygon",
                points=f"{mx:g},{y:g} {x + w:g},{my:g} {mx:g},{y + h:g} {x:g},{my:g}",
                fill=fill,
                stroke=stroke,
                stroke_width="1.8",
            )
            lines = wrap_text_lines(item["label"], max(40.0, w * 0.62), 12.5, bold=True)
            for li, line in enumerate(lines):
                ty = my + (li - (len(lines) - 1) / 2.0) * 15.5 + 4
                _text(cg, mx, ty, line, size=12.5, fill="#1B2A38", font_weight="bold", text_anchor="middle", id=f"label-{cid}-{li + 1}")
        else:
            rx = "18" if role == "terminal" else "8"
            _el(cg, "rect", x=f"{x:g}", y=f"{y:g}", width=f"{w:g}", height=f"{h:g}", rx=rx, fill=fill, stroke=stroke, stroke_width="1.7")
            # Left accent stripe (clean scientific card styling)
            if role != "terminal":
                _el(cg, "rect", x=f"{x:g}", y=f"{y:g}", width="5.5", height=f"{h:g}", rx="2.5", fill=accent)

            text_left = x + 14
            has_icon = role in {"pump", "valve", "reactor", "tank", "sensor", "detector", "laser", "heater", "cooler", "filter", "controller", "mixer", "sample"}
            if has_icon:
                _draw_role_icon(cg, role, x + 22, y + 20, accent)
                text_left = x + 36
            elif item.get("step_no"):
                # Numbered step badge
                badge_txt = str(item["step_no"])
                bw = max(24.0, len(badge_txt) * 8.5 + 10)
                _el(cg, "rect", x=f"{x + 11:g}", y=f"{y + 9:g}", width=f"{bw:g}", height="20", rx="5", fill=accent)
                _text(cg, x + 11 + bw / 2, y + 23, badge_txt, size=11, fill="#FFFFFF", font_weight="bold", text_anchor="middle")
                text_left = x + 16 + bw

            avail_w = max(48.0, (x + w - 10) - text_left)
            title_size = float(item.get("font_size", 13.5))
            title_lines = wrap_text_lines(item["label"], avail_w, title_size, bold=True)
            params = item.get("params", [])
            sub_text = item.get("detail", "")
            sub_lines = wrap_text_lines(sub_text, w - 24, 11.0) if sub_text else []
            # Guard against long labels overflowing fixed-height boxes
            avail_title_h = max(18.0, h - (10.0 + len(sub_lines) * 14.0 + (22.0 if params else 0.0)))
            while len(title_lines) * (title_size * 1.25) > avail_title_h and title_size > 9.5:
                title_size = round(title_size - 0.8, 1)
                title_lines = wrap_text_lines(item["label"], avail_w, title_size, bold=True)

            # Compute vertical placement cleanly
            if not sub_lines and not params and not has_icon and not item.get("step_no"):
                # Vertically centered clean label
                for li, line in enumerate(title_lines):
                    ty = y + h / 2 + (li - (len(title_lines) - 1) / 2.0) * (title_size * 1.25) + title_size * 0.34
                    _text(cg, x + w / 2, ty, line, size=title_size, fill="#132230", font_weight="bold", text_anchor="middle", id=f"label-{cid}-{li + 1}")
            else:
                cur_y = y + 22
                for li, line in enumerate(title_lines):
                    _text(cg, text_left, cur_y, line, size=title_size, fill="#132230", font_weight="bold", id=f"label-{cid}-{li + 1}")
                    cur_y += title_size * 1.22
                chips=_param_rows(params,w)
                max_sub_y=y+h-8-21*len(chips)
                cur_y+=1
                bottom=cur_y-1-title_size*1.22
                if item.get("step_no") and sub_lines:bottom+=4
                if bottom>max_sub_y:
                    raise ValueError(f"Enlarge component {cid} for title and parameters")
                if sub_lines:
                    available=max_sub_y-bottom
                    pitch=min(13.5,available/len(sub_lines))
                    if pitch<10.8:
                        raise ValueError(f"Enlarge component {cid} to preserve all detail lines")
                    for k,sl in enumerate(sub_lines):
                        _text(cg,x+14,bottom+(k+1)*pitch,sl,size=min(10.6,pitch*.87),fill="#3D5266",id=f"detail-{cid}-{k+1}")
                for row_index,chip_row in enumerate(chips):
                    px_cur=x+12
                    py_chip=y+h-23-(len(chips)-row_index-1)*21
                    for ptxt,pw in chip_row:
                        _el(cg,"rect",x=f"{px_cur:g}",y=f"{py_chip:g}",width=f"{pw:g}",height="17",rx="4",fill="#FFFFFF",stroke=accent,stroke_width="0.9",stroke_opacity="0.55")
                        _text(cg,px_cur+pw/2,py_chip+12,ptxt,size=10,fill=accent,font_weight="bold",text_anchor="middle")
                        px_cur+=pw+5

        provenance["components"].append({
            "id": f"component-{cid}",
            "role": role,
            "label": item["label"],
            "step_no": item.get("step_no"),
            "params": item.get("params", []),
            "detail": item.get("detail",""),
            "box": item["box"],
            "source": src,
            "status": item.get("status", "supported"),
        })

    # Draw Ports
    for addr, (pt, port, cid) in port_map.items():
        pg = _el(port_layer, "g", id=f"port-{addr}", data_source=port.get("source", comp_map[cid]["source"]))
        _el(pg, "desc").text = str(port.get("source", comp_map[cid]["source"]))
        if port.get("visible", True):
            _el(pg, "circle", cx=f"{pt[0]:g}", cy=f"{pt[1]:g}", r="3.6", fill="#FFFFFF", stroke="#1D3D54", stroke_width="1.5")
            if port.get("label"):
                ox = -7 if port["side"] == "left" else (7 if port["side"] == "right" else 0)
                oy = -7 if port["side"] == "top" else (13 if port["side"] == "bottom" else -6)
                anchor = "end" if port["side"] == "left" else ("start" if port["side"] == "right" else "middle")
                _text(pg, pt[0] + ox, pt[1] + oy, port["label"], size=9.8, fill="#3D5266", text_anchor=anchor)

    # Optional Annotations / Callout Notes / Scale Note
    for idx, note in enumerate(plan.get("annotations", []), start=1):
        nx, ny = float(note["at"][0]), float(note["at"][1])
        ntxt = str(note["text"])
        ng = _el(ann_layer, "g", id=f"note-{idx}", data_source=note.get("source", ""))
        if note.get("source"):
            _el(ng, "desc").text = str(note["source"])
        nw = estimate_text_width_px(ntxt, 11.2) + 14
        _el(ng, "rect", x=f"{nx:g}", y=f"{ny - 13:g}", width=f"{nw:g}", height="20", rx="4", fill="#FFFBE6", stroke="#D69E2E", stroke_width="1")
        _text(ng, nx + 7, ny + 1, ntxt, size=11.2, fill="#5C4408")

    # Legend bar at bottom
    legend_y = height - 50
    _el(legend_layer, "line", x1="20", y1=f"{legend_y:g}", x2=f"{width - 20:g}", y2=f"{legend_y:g}", stroke="#D5E0EA", stroke_width="1.1")
    custom_legend = plan.get("legend", {})
    legend_items = []
    for k in sorted(used_kinds):
        st = FLOW_STYLES[k]
        default_lbl = st["label_zh"] if needs_cjk else st["label"]
        legend_items.append((k, st["color"], st["dash"], st["arrow"], custom_legend.get(k, default_lbl)))
    if legend_items:
        x_cur = 24.0
        row_y = legend_y + 20
        for kind, color, dash, arrow_st, lbl in legend_items:
            seg_w = 30.0
            lbl_w = estimate_text_width_px(lbl, 11.5)
            item_w = seg_w + 8 + lbl_w + 22
            if x_cur + item_w > width - 20:
                x_cur = 24.0
                row_y += 18
            _draw_stroked_polyline(legend_layer, [(x_cur, row_y - 4), (x_cur + seg_w, row_y - 4)], color, 2.2, dash)
            _draw_arrowhead(legend_layer, (x_cur, row_y - 4), (x_cur + seg_w, row_y - 4), color, arrow_st)
            _text(legend_layer, x_cur + seg_w + 7, row_y, lbl, size=11.5, fill="#1E2F3F")
            x_cur += item_w

    # Footer / Scale disclaimer
    footer_note = plan.get("scale_note") or ("Schematic / workflow diagram — not to physical scale" if not needs_cjk else "示意图 / 技术路线图（非按物理比例绘制）")
    _text(footer_layer, width - 24, height - 10, footer_note, size=10, fill="#63768A", text_anchor="end", id="diagram-scale-note")

    return root, provenance


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan", type=Path, help="Diagram JSON plan (apparatus or roadmap)")
    ap.add_argument("output", type=Path, help="Output SVG path")
    args = ap.parse_args()

    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    root, provenance = build_diagram(plan)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(args.output, encoding="utf-8", xml_declaration=True)
    sources_path = args.output.with_suffix(".sources.json")
    sources_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"svg": str(args.output), "sources": str(sources_path), "warnings": provenance["warnings"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
