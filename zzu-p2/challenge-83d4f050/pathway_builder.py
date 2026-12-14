"""SBGN-aligned biological mechanism and signaling pathway SVG generator with subcellular compartments and data encoding."""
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

# SBGN-aligned interaction semantics with colorblind-safe dual encoding
INTERACTION_STYLES: dict[str, dict] = {
    "activation": {"color": "#0072B2", "dash": "", "marker": "arrow", "width": 2.4, "label": "Activation", "label_zh": "激活 / 促进"},
    "inhibition": {"color": "#C0392B", "dash": "", "marker": "tbar", "width": 2.4, "label": "Inhibition", "label_zh": "抑制 / 阻断"},
    "phosphorylation": {"color": "#D55E00", "dash": "", "marker": "arrow", "width": 2.3, "label": "Phosphorylation (+P)", "label_zh": "磷酸化 (+P)", "badge": "P"},
    "ubiquitination": {"color": "#7A3E9D", "dash": "7 4", "marker": "arrow", "width": 2.1, "label": "Ubiquitination (+Ub)", "label_zh": "泛素化 (+Ub)", "badge": "Ub"},
    "binding": {"color": "#1B6B56", "dash": "", "marker": "circle", "width": 2.1, "label": "Binding / Complex", "label_zh": "结合 / 复合物"},
    "translocation": {"color": "#008080", "dash": "10 4", "marker": "open", "width": 2.2, "label": "Translocation", "label_zh": "转运 / 入核"},
    "transcription": {"color": "#1E354D", "dash": "", "marker": "open_tri", "width": 2.2, "label": "Transcription", "label_zh": "转录调控"},
    "catalysis": {"color": "#A66A12", "dash": "", "marker": "hollow_circle", "width": 2.1, "label": "Catalysis", "label_zh": "催化反应"},
    "indirect": {"color": "#5C6770", "dash": "5 4", "marker": "open", "width": 1.9, "label": "Indirect / Putative", "label_zh": "间接 / 待证实"},
    "undirected": {"color": "#4A6572", "dash": "4 4", "marker": "none", "width": 1.9, "label": "Undirected association", "label_zh": "无向关联"},
}

ENTITY_THEMES: dict[str, tuple[str, str]] = {
    # type -> (fill, stroke)
    "protein": ("#EBF5FB", "#1F618D"),
    "receptor": ("#E8F4FA", "#154360"),
    "complex": ("#F2F4F8", "#34495E"),
    "gene": ("#FEF9E7", "#9A7D0A"),
    "mrna": ("#FDF2E9", "#B9770E"),
    "ligand": ("#E8F8F5", "#117864"),
    "metabolite": ("#E8F8F5", "#117864"),
    "drug": ("#FDEDEC", "#A93226"),
    "process": ("#F4ECF7", "#6C3483"),
    "organelle": ("#F5F7FA", "#566573"),
}

PTM_COLORS: dict[str, tuple[str, str]] = {
    "P": ("#D55E00", "#FFFFFF"),
    "Ub": ("#7A3E9D", "#FFFFFF"),
    "Ac": ("#009E73", "#FFFFFF"),
    "Me": ("#0072B2", "#FFFFFF"),
    "GTP": ("#1E8449", "#FFFFFF"),
    "GDP": ("#7F8C8D", "#FFFFFF"),
    "SUMO": ("#8E44AD", "#FFFFFF"),
    "*": ("#D4AC0D", "#1A252F"),
}


def _el(parent: ET.Element, tag: str, **attrs) -> ET.Element:
    clean = {k.replace("_", "-"): str(v) for k, v in attrs.items() if v is not None}
    return ET.SubElement(parent, f"{{{SVG_NS}}}{tag}", clean)


def _text(parent: ET.Element, x: float, y: float, content: str, size: float = 12.5, fill: str = "#162433", **attrs) -> ET.Element:
    node = _el(parent, "text", x=f"{x:g}", y=f"{y:g}", fill=fill, font_size=f"{size:g}", **attrs)
    node.text = content
    return node


def _diverging_color(value: float, vmin: float = -2.0, vmax: float = 2.0) -> str:
    """Colorblind-safe blue-white-red diverging ramp for expression log2FC mapping."""
    if not all(math.isfinite(x) for x in (value,vmin,vmax)) or not vmin < 0 < vmax:
        raise ValueError("Diverging scale requires finite values and min < 0 < max")
    t=max(-1.,min(1.,value/(vmax if value>=0 else -vmin)))
    if t < 0:
        a = -t
        r = round(247 + (58 - 247) * a)
        g = round(249 + (124 - 249) * a)
        b = round(252 + (189 - 252) * a)
    else:
        a = t
        r = round(247 + (214 - 247) * a)
        g = round(249 + (96 - 249) * a)
        b = round(252 + (77 - 252) * a)
    return f"#{r:02X}{g:02X}{b:02X}"


def _sequential_color(value: float, vmin: float = 0.0, vmax: float = 1.0) -> str:
    """Colorblind-safe light-ice to deep-blue sequential ramp for unidirectional metrics."""
    if not all(math.isfinite(x) for x in (value, vmin, vmax)) or not vmin < vmax:
        raise ValueError("Sequential scale requires finite values and min < max")
    a = max(0.0, min(1.0, (value - vmin) / (vmax - vmin)))
    r = round(247 + (27 - 247) * a)
    g = round(249 + (79 - 249) * a)
    b = round(252 + (138 - 252) * a)
    return f"#{r:02X}{g:02X}{b:02X}"


def _ink_for_fill(hex_color: str) -> str:
    """Return high-contrast ink (#FFFFFF on dark fills, #132230 on light fills)."""
    s = (hex_color or "").strip().lstrip("#")
    if len(s) != 6:
        return "#132230"
    try:
        r, g, b = int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0
    except ValueError:
        return "#132230"
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#FFFFFF" if lum < 0.42 else "#132230"


def _draw_stroked_polyline(parent: ET.Element, points: list[tuple[float, float]], color: str, width: float, dash: str) -> None:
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
    cmds: list[str] = []
    pi = 0
    rem = pattern[0]
    on = True
    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        seg = math.hypot(x2 - x1, y2 - y1)
        if seg < 1e-6:
            continue
        ux, uy = (x2 - x1) / seg, (y2 - y1) / seg
        pos = 0.0
        while pos < seg - 1e-6:
            step = min(rem, seg - pos)
            if on and step > 0.2:
                cmds.append(f"M{x1 + ux * pos:g} {y1 + uy * pos:g} L{x1 + ux * (pos + step):g} {y1 + uy * (pos + step):g}")
            pos += step
            rem -= step
            if rem <= 1e-6:
                pi = (pi + 1) % len(pattern)
                rem = pattern[pi]
                on = not on
    _el(parent, "path", d=" ".join(cmds), fill="none", stroke=color, stroke_width=f"{width:g}", stroke_linecap="round", data_dasharray=dash)


def _draw_bio_marker(parent: ET.Element, p_prev: tuple[float, float], p_tip: tuple[float, float], color: str, marker: str) -> None:
    if marker == "none":
        return
    dx, dy = p_tip[0] - p_prev[0], p_tip[1] - p_prev[1]
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return
    ux, uy = dx / dist, dy / dist
    if marker == "tbar":
        bx, by = p_tip[0] - 2.0 * ux, p_tip[1] - 2.0 * uy
        _el(parent, "line", x1=f"{bx - 7.5 * uy:g}", y1=f"{by + 7.5 * ux:g}", x2=f"{bx + 7.5 * uy:g}", y2=f"{by - 7.5 * ux:g}", stroke=color, stroke_width="3.0", stroke_linecap="round")
        return
    if marker in {"circle", "hollow_circle"}:
        cx, cy = p_tip[0] - 5.0 * ux, p_tip[1] - 5.0 * uy
        fill = color if marker == "circle" else "#FFFFFF"
        _el(parent, "circle", cx=f"{cx:g}", cy=f"{cy:g}", r="4.6", fill=fill, stroke=color, stroke_width="2.0")
        return
    bx, by = p_tip[0] - 11.0 * ux, p_tip[1] - 11.0 * uy
    left = (bx - 5.0 * uy, by + 5.0 * ux)
    right = (bx + 5.0 * uy, by - 5.0 * ux)
    if marker == "open":
        _el(parent, "polyline", points=f"{left[0]:g},{left[1]:g} {p_tip[0]:g},{p_tip[1]:g} {right[0]:g},{right[1]:g}", fill="none", stroke=color, stroke_width="2.2", stroke_linecap="round", stroke_linejoin="round")
    elif marker == "open_tri":
        _el(parent, "polygon", points=f"{p_tip[0]:g},{p_tip[1]:g} {left[0]:g},{left[1]:g} {right[0]:g},{right[1]:g}", fill="#FFFFFF", stroke=color, stroke_width="1.9")
    else:
        _el(parent, "polygon", points=f"{p_tip[0]:g},{p_tip[1]:g} {left[0]:g},{left[1]:g} {right[0]:g},{right[1]:g}", fill=color)


def _draw_lipid_bilayer(parent: ET.Element, x0: float, x1: float, y_center: float, thickness: float = 16.0, color: str = "#B98A42", fill: str = "#FAF0DC", pores: list[tuple[float, float]] | None = None) -> None:
    """Render an authentic vector phospholipid bilayer band with optional nuclear pore gaps."""
    segments: list[tuple[float, float]] = [(x0, x1)]
    for px0, px1 in sorted(pores or []):
        next_segs = []
        for a, b in segments:
            if px1 <= a or px0 >= b:
                next_segs.append((a, b))
            else:
                if px0 > a + 8:
                    next_segs.append((a, px0))
                if px1 < b - 8:
                    next_segs.append((px1, b))
        segments = next_segs

    y_top = y_center - thickness / 2.0
    y_bot = y_center + thickness / 2.0
    for a, b in segments:
        _el(parent, "rect", x=f"{a:g}", y=f"{y_top:g}", width=f"{b - a:g}", height=f"{thickness:g}", rx="4", fill=fill, stroke=color, stroke_width="1.4")
        # Lipid headgroup beads along top and bottom leaflets
        step = 11.0
        cx = a + 6.0
        while cx <= b - 6.0:
            _el(parent, "circle", cx=f"{cx:g}", cy=f"{y_top + 2.5:g}", r="2.2", fill=color, opacity="0.72")
            _el(parent, "circle", cx=f"{cx:g}", cy=f"{y_bot - 2.5:g}", r="2.2", fill=color, opacity="0.72")
            cx += step


def _entity_anchor(box: list[float], side: str, pos: float = 0.5) -> tuple[float, float]:
    x, y, w, h = box
    return {
        "top": (x + w * pos, y),
        "bottom": (x + w * pos, y + h),
        "left": (x, y + h * pos),
        "right": (x + w, y + h * pos),
    }[side]


def _best_sides(a: list[float], b: list[float]) -> tuple[str, str]:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    dx = (bx + bw / 2) - (ax + aw / 2)
    dy = (by + bh / 2) - (ay + ah / 2)
    if abs(dy) * 1.15 >= abs(dx):
        return ("bottom", "top") if dy >= 0 else ("top", "bottom")
    return ("right", "left") if dx >= 0 else ("left", "right")


def build_pathway(plan: dict) -> tuple[ET.Element, dict]:
    """Build layered SBGN-aligned biological pathway SVG and provenance manifest."""
    needs_cjk = contains_cjk(json.dumps(plan, ensure_ascii=False))
    font_stack = plan.get("font_family") or recommended_font_stack(needs_cjk=needs_cjk)
    width, height = [float(v) for v in plan.get("size", [1180, 760])]
    if not (420 <= width <= 4200 and 300 <= height <= 3600):
        raise ValueError(f"Unsupported canvas size: {width}x{height}")

    data_enc = plan.get("data_encoding") or {}
    vmin = float(data_enc.get("min", -2.0))
    vmax = float(data_enc.get("max", 2.0))

    entities: dict[str, dict] = {}
    warnings: list[str] = []
    provenance: dict = {
        "title": plan.get("title", ""),
        "font_family": font_stack,
        "canvas": [width, height],
        "compartments": [],
        "entities": [],
        "interactions": [],
        "data_encoding": data_enc,
        "uncertainties": list(plan.get("uncertainties", [])),
        "warnings": warnings,
    }

    # Compartment y-band map for scientific placement validation & optional auto-box placement
    compartments = plan.get("compartments", [])
    comp_bands: dict[str, tuple[float, float]] = {}
    comp_boxes: dict[str, tuple[float, float, float, float]] = {}
    for c in compartments:
        bx = c["box"]
        comp_bands[c["id"]] = (float(bx[1]), float(bx[1] + bx[3]))
        comp_boxes[c["id"]] = (float(bx[0]), float(bx[1]), float(bx[2]), float(bx[3]))

    comp_counts: dict[str, int] = {}
    for item in plan.get("entities", []):
        eid = item["id"]
        if not ID_RE.fullmatch(eid) or eid in entities:
            raise ValueError(f"Invalid or duplicate entity ID: {eid}")
        src = item.get("source")
        if not src and item.get("sources"):
            src = "; ".join(str(s) for s in item["sources"]) if isinstance(item["sources"], list) else str(item["sources"])
        if not src and item.get("evidence"):
            src = str(item["evidence"])
        item["source"] = str(src or "").strip()
        if not item["source"]:
            raise ValueError(f"Missing source locator for entity: {eid}")
        if "box" not in item:
            cid = item.get("compartment", "")
            idx_in_comp = comp_counts.get(cid, 0)
            comp_counts[cid] = idx_in_comp + 1
            cx, cy, cw, ch = comp_boxes.get(cid, (40.0, 90.0, width - 80.0, height - 180.0))
            col = idx_in_comp % 4
            row = idx_in_comp // 4
            ew, eh = (100.0, 82.0) if item.get("type") == "receptor" else (130.0, 48.0)
            ex = min(cx + cw - ew - 12.0, cx + 36.0 + col * (ew + 44.0))
            ey = min(cy + ch - eh - 10.0, cy + 28.0 + row * (eh + 26.0))
            item["box"] = [round(ex, 1), round(ey, 1), ew, eh]
            warnings.append(f"{eid}: auto-placed inside '{cid or 'canvas'}' (omit 'box' fallback)")
        entities[eid] = item

    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {
            "width": f"{width:g}",
            "height": f"{height:g}",
            "viewBox": f"0 0 {width:g} {height:g}",
            "font-family": font_stack,
        },
    )
    bg_layer = _el(root, "g", id="layer-background")
    compart_layer = _el(root, "g", id="layer-compartments")
    membrane_layer = _el(root, "g", id="layer-membranes")
    edge_layer = _el(root, "g", id="layer-interactions")
    entity_layer = _el(root, "g", id="layer-entities")
    ptm_layer = _el(root, "g", id="layer-ptms")
    edge_lbl_layer = _el(root, "g", id="layer-edge-labels")
    legend_layer = _el(root, "g", id="layer-legend")
    footer_layer = _el(root, "g", id="layer-footer")

    # Background & Title Header
    _el(bg_layer, "rect", x="0", y="0", width=f"{width:g}", height=f"{height:g}", fill="#FFFFFF")
    _el(bg_layer, "rect", x="0", y="0", width=f"{width:g}", height="58", fill="#F6F9FC")
    _el(bg_layer, "line", x1="0", y1="58", x2=f"{width:g}", y2="58", stroke="#DCE5EE", stroke_width="1.2")
    _text(bg_layer, 24, 33, plan.get("title", "Biological Mechanism & Pathway"), size=19.5, fill="#0F2438", font_weight="bold", id="pathway-title")
    if plan.get("subtitle"):
        _text(bg_layer, 24, 50, plan["subtitle"], size=11.2, fill="#4A6075", id="pathway-subtitle")

    # Subcellular Compartments
    default_comp_fills = {
        "extracellular": ("#F5FAFD", "#BFD8EB"),
        "cytoplasm": ("#FFFDF8", "#E6D8BE"),
        "nucleus": ("#F5F2FA", "#C4B5DC"),
        "mitochondria": ("#FDF5F2", "#E2B6A6"),
        "er": ("#F2F9F6", "#B3D9C9"),
        "lysosome": ("#FEF9EC", "#E5CA84"),
    }
    for c in compartments:
        cid = c["id"]
        cx, cy, cw, ch = [float(v) for v in c["box"]]
        ckind = c.get("kind", cid).lower()
        dfill, dstroke = default_comp_fills.get(ckind, ("#F7F9FB", "#CBD5E1"))
        cg = _el(compart_layer, "g", id=f"compartment-{cid}", data_kind=ckind, data_source=c.get("source", ""))
        if c.get("source"):
            _el(cg, "desc").text = str(c["source"])
        rx = "26" if ckind in {"nucleus", "mitochondria", "lysosome"} else "10"
        _el(cg, "rect", x=f"{cx:g}", y=f"{cy:g}", width=f"{cw:g}", height=f"{ch:g}", rx=rx, fill=c.get("fill", dfill), stroke=c.get("stroke", dstroke), stroke_width="1.5")
        _text(cg, cx + 14, cy + 20, c["label"], size=12.5, fill="#2A4054", font_weight="bold", id=f"compartment-label-{cid}")
        provenance["compartments"].append({"id": f"compartment-{cid}", "kind": ckind, "label": c["label"], "box": c["box"], "source": c.get("source", "")})

    # Phospholipid Bilayer Membranes (Plasma Membrane & Nuclear Envelope)
    plasma_y: float | None = None
    for m in plan.get("membranes", []):
        mid = m["id"]
        mx0, mx1, my = float(m["x0"]), float(m["x1"]), float(m["y"])
        mkind = m.get("kind", "plasma")
        if mkind == "plasma":
            plasma_y = my
        mg = _el(membrane_layer, "g", id=f"membrane-{mid}", data_kind=mkind, data_source=m.get("source", ""))
        if m.get("source"):
            _el(mg, "desc").text = str(m["source"])
        color = m.get("color", "#7E5CA8" if mkind == "nuclear" else "#B8843B")
        fill = m.get("fill", "#EDE6F7" if mkind == "nuclear" else "#FBF0DA")
        pores = [(float(p[0]), float(p[1])) for p in m.get("pores", [])]
        _draw_lipid_bilayer(mg, mx0, mx1, my, thickness=float(m.get("thickness", 16.0)), color=color, fill=fill, pores=pores)
        if m.get("label"):
            _text(mg, mx1 - 10, my - 12, m["label"], size=10.5, fill=color, font_weight="bold", text_anchor="end")

    # Validate compartment constraints (e.g., transmembrane receptor must straddle plasma membrane)
    for eid, ent in entities.items():
        etype = ent.get("type", "protein")
        bx, by, bw, bh = [float(v) for v in ent["box"]]
        if etype == "receptor" and plasma_y is not None:
            if not (by - 6 <= plasma_y <= by + bh + 6):
                warnings.append(f"Transmembrane receptor '{eid}' (y={by}..{by+bh}) does not straddle plasma membrane at y={plasma_y}")
        comp_id = ent.get("compartment")
        if comp_id and comp_id in comp_bands and etype != "receptor":
            cy0, cy1 = comp_bands[comp_id]
            mid_y = by + bh / 2.0
            if not (cy0 - 6 <= mid_y <= cy1 + 6):
                warnings.append(f"Entity '{eid}' center y={mid_y:.0f} falls outside declared compartment '{comp_id}' ({cy0:.0f}..{cy1:.0f})")

    # Draw Interactions
    used_interactions: set[str] = set()
    used_entity_types: set[str] = set()
    used_ptms: set[str] = set()
    edge_ids: set[str] = set()

    occupied=[tuple(map(float,e['box'])) for e in entities.values()]
    for idx, edge in enumerate(plan.get("interactions", []), start=1):
        iid = edge.get("id", f"i{idx}")
        if not ID_RE.fullmatch(iid) or iid in edge_ids:
            raise ValueError(f"Invalid or duplicate interaction ID: {iid}")
        edge_ids.add(iid)
        esrc = edge.get("source")
        if not esrc and edge.get("sources"):
            esrc = "; ".join(str(s) for s in edge["sources"]) if isinstance(edge["sources"], list) else str(edge["sources"])
        if not esrc and edge.get("evidence"):
            esrc = str(edge["evidence"])
        src_loc = str(esrc or "").strip()
        if not src_loc:
            raise ValueError(f"Missing source locator for interaction: {iid}")
        frm, to = edge["from"], edge["to"]
        if frm not in entities or to not in entities:
            raise ValueError(f"Interaction {iid} references unknown entity: {frm} -> {to}")
        kind = edge.get("kind", "activation")
        if kind not in INTERACTION_STYLES:
            raise ValueError(f"Unsupported interaction kind '{kind}' on {iid}")
        st = INTERACTION_STYLES[kind]
        used_interactions.add(kind)

        box_a = entities[frm]["box"]
        box_b = entities[to]["box"]
        auto_a, auto_b = _best_sides(box_a, box_b)
        side_a = edge.get("from_side", auto_a)
        side_b = edge.get("to_side", auto_b)
        start = _entity_anchor(box_a, side_a, float(edge.get("from_pos", 0.5)))
        end = _entity_anchor(box_b, side_b, float(edge.get("to_pos", 0.5)))

        if edge.get("via"):
            pts = [start, *[(float(p[0]), float(p[1])) for p in edge["via"]], end]
        else:
            # Clean orthogonal/direct routing
            if abs(start[0] - end[0]) < 14 or abs(start[1] - end[1]) < 14:
                pts = [start, end]
            elif side_a in {"top", "bottom"} and side_b in {"top", "bottom"}:
                my = (start[1] + end[1]) / 2.0
                pts = [start, (start[0], my), (end[0], my), end]
            elif side_a in {"left", "right"} and side_b in {"left", "right"}:
                mx = (start[0] + end[0]) / 2.0
                pts = [start, (mx, start[1]), (mx, end[1]), end]
            else:
                pts = [start, (end[0], start[1]) if side_a in {"left", "right"} else (start[0], end[1]), end]

        color = edge.get("color", st["color"])
        dash = "5 4" if edge.get("uncertain") else st["dash"]
        lw = float(edge.get("stroke_width", st["width"]))
        eg = _el(
            edge_layer,
            "g",
            id=f"interaction-{iid}",
            data_from=frm,
            data_to=to,
            data_kind=kind,
            data_source=src_loc,
            data_status=edge.get("status", "uncertain" if edge.get("uncertain") else "supported"),
        )
        _el(eg, "desc").text = src_loc
        _draw_stroked_polyline(eg, pts, color, lw, dash)
        _draw_bio_marker(eg, pts[-2], pts[-1], color, st["marker"])
        if edge.get("bidirectional") and st["marker"] != "none":
            _draw_bio_marker(eg, pts[1], pts[0], color, st["marker"])

        lbl = edge.get("label", "")
        if not lbl and st.get("badge"):
            lbl = f"+{st['badge']}"
        if edge.get("uncertain") and lbl and "?" not in lbl:
            lbl = f"{lbl} (?)"
        elif edge.get("uncertain") and not lbl:
            lbl = "?"

        if lbl:
            if edge.get("label_at"):
                lx, ly = float(edge["label_at"][0]), float(edge["label_at"][1])
            else:
                best_k = max(range(len(pts) - 1), key=lambda k: math.hypot(pts[k + 1][0] - pts[k][0], pts[k + 1][1] - pts[k][1]))
                lx = (pts[best_k][0] + pts[best_k + 1][0]) / 2.0
                ly = (pts[best_k][1] + pts[best_k + 1][1]) / 2.0 - 4.0
            pw = estimate_text_width_px(lbl, 10.6, bold=True) + 10
            def clear(cx,cy):
                left,top=cx-pw/2,cy-10.5
                return (left>=4 and left+pw<=width-4 and top>=56 and top+16<=height-62
                        and all(left+pw+2<=x or left>=x+w+2 or top+18<=y or top>=y+h+2 for x,y,w,h in occupied))
            if not clear(lx,ly) and not edge.get("label_at"):
                choices=[]
                for a,b in zip(pts,pts[1:]):
                    for fraction in (.5,.35,.65,.2,.8):
                        for dx,dy in [(0,0),(0,-14),(0,14),(-pw/2-5,0),(pw/2+5,0)]:
                            cx=a[0]+(b[0]-a[0])*fraction+dx
                            cy=a[1]+(b[1]-a[1])*fraction+dy+2.5
                            if clear(cx,cy):
                                choices.append((math.hypot(cx-lx,cy-ly),cx,cy))
                if choices:
                    _,lx,ly=min(choices)
            if not clear(lx,ly):
                warnings.append(f"{iid}: check label_at for collision or canvas overflow")
            occupied.append((lx-pw/2,ly-10.5,pw,16))
            provenance.setdefault("label_positions",{})[iid]=[lx,ly]
            elg = _el(edge_lbl_layer, "g", id=f"interaction-label-group-{iid}")
            _el(elg, "rect", x=f"{lx - pw / 2:g}", y=f"{ly - 10.5:g}", width=f"{pw:g}", height="16", rx="4", fill="#FFFFFF", fill_opacity="0.94", stroke=color, stroke_width="0.7", stroke_opacity="0.45")
            _text(elg, lx, ly + 1, lbl, size=10.6, fill=color, font_weight="bold", text_anchor="middle", id=f"interaction-label-{iid}")

        provenance["interactions"].append({
            "id": f"interaction-{iid}",
            "from": frm,
            "to": to,
            "kind": kind,
            "uncertain": bool(edge.get("uncertain")),
            "source": src_loc,
            "label": lbl,
        })

    # Draw Biological Entities with SBGN shapes & PTM badges
    has_data_color = False
    for eid, ent in entities.items():
        x, y, w, h = [float(v) for v in ent["box"]]
        etype = ent.get("type", "protein").lower()
        used_entity_types.add(etype)
        dfill, dstroke = ENTITY_THEMES.get(etype, ENTITY_THEMES["protein"])
        fill = ent.get("fill", dfill)
        stroke = ent.get("stroke", dstroke)

        # Data-driven color encoding (diverging when min < 0 < max; auto-sequential for unidirectional data)
        if "value" in ent and data_enc:
            explicit_scale = str(data_enc.get("scale", "")).lower()
            is_seq = (explicit_scale == "sequential") or (explicit_scale != "diverging" and not (vmin < 0 < vmax))
            fill = _sequential_color(float(ent["value"]), vmin, vmax) if is_seq else _diverging_color(float(ent["value"]), vmin, vmax)
            if not vmin<=float(ent["value"])<=vmax:
                warnings.append(f"{eid}: value {ent['value']} outside legend limits, color clipped")
            has_data_color = True

        eg = _el(
            entity_layer,
            "g",
            id=f"entity-{eid}",
            data_type=etype,
            data_compartment=ent.get("compartment", ""),
            data_canonical=ent.get("canonical_id", ""),
            data_source=ent["source"],
        )
        _el(eg, "desc").text = str(ent["source"])

        if etype == "receptor":
            # Transmembrane receptor: extracellular cup + transmembrane barrel + intracellular kinase lobe
            cx = x + w / 2.0
            _el(eg, "rect", x=f"{x + w * 0.22:g}", y=f"{y + h * 0.22:g}", width=f"{w * 0.56:g}", height=f"{h * 0.56:g}", rx="8", fill=fill, stroke=stroke, stroke_width="1.8")
            _el(eg, "path", d=f"M {x + 6:g} {y + 4:g} Q {cx:g} {y + h * 0.34:g} {x + w - 6:g} {y + 4:g} L {x + w - 12:g} {y + h * 0.30:g} L {x + 12:g} {y + h * 0.30:g} Z", fill=fill, stroke=stroke, stroke_width="1.6")
            _el(eg, "rect", x=f"{x + 4:g}", y=f"{y + h * 0.62:g}", width=f"{w - 8:g}", height=f"{h * 0.36:g}", rx="10", fill=fill, stroke=stroke, stroke_width="1.8")
        elif etype == "gene":
            # DNA locus rectangle + bent transcription promoter arrow
            _el(eg, "rect", x=f"{x:g}", y=f"{y + 10:g}", width=f"{w:g}", height=f"{h - 10:g}", rx="3", fill=fill, stroke=stroke, stroke_width="1.7")
            _el(eg, "polyline", points=f"{x + 10:g},{y + 10:g} {x + 10:g},{y:g} {x + 30:g},{y:g}", fill="none", stroke=stroke, stroke_width="1.7")
            _el(eg, "polygon", points=f"{x + 34:g},{y:g} {x + 27:g},{y - 3.5:g} {x + 27:g},{y + 3.5:g}", fill=stroke)
        elif etype == "drug":
            # Hexagonal compound / inhibitor badge
            dx = min(14.0, w * 0.16)
            my = y + h / 2.0
            pts = f"{x + dx:g},{y:g} {x + w - dx:g},{y:g} {x + w:g},{my:g} {x + w - dx:g},{y + h:g} {x + dx:g},{y + h:g} {x:g},{my:g}"
            _el(eg, "polygon", points=pts, fill=fill, stroke=stroke, stroke_width="2.0")
        elif etype in {"ligand", "metabolite"}:
            _el(eg, "rect", x=f"{x:g}", y=f"{y:g}", width=f"{w:g}", height=f"{h:g}", rx=f"{h / 2.0:g}", fill=fill, stroke=stroke, stroke_width="1.7")
        elif etype == "process":
            dx = 10.0
            pts = f"{x + dx:g},{y:g} {x + w - dx:g},{y:g} {x + w:g},{y + dx:g} {x + w:g},{y + h - dx:g} {x + w - dx:g},{y + h:g} {x + dx:g},{y + h:g} {x:g},{y + h - dx:g} {x:g},{y + dx:g}"
            _el(eg, "polygon", points=pts, fill=fill, stroke=stroke, stroke_width="1.7")
        elif etype == "complex":
            _el(eg, "rect", x=f"{x:g}", y=f"{y:g}", width=f"{w:g}", height=f"{h:g}", rx="12", fill=fill, stroke=stroke, stroke_width="1.9")
            subunits = ent.get("subunits", [])
            if subunits:
                sub_w = (w - 16 - 6 * max(0, len(subunits) - 1)) / max(1, len(subunits))
                for si, sub in enumerate(subunits):
                    sx = x + 8 + si * (sub_w + 6)
                    _el(eg, "rect", x=f"{sx:g}", y=f"{y + h - 26:g}", width=f"{sub_w:g}", height="20", rx="8", fill="#FFFFFF", stroke=stroke, stroke_width="1.1")
                    _text(eg, sx + sub_w / 2.0, y + h - 12, str(sub), size=10.2, fill="#1E2F3F", font_weight="bold", text_anchor="middle")
        else:
            # Standard protein capsule
            _el(eg, "rect", x=f"{x:g}", y=f"{y:g}", width=f"{w:g}", height=f"{h:g}", rx="14", fill=fill, stroke=stroke, stroke_width="1.8")

        # Typography (strict italic for genes, upright for proteins/complexes; WCAG auto-contrast & height auto-fit)
        font_style = "italic" if etype == "gene" else "normal"
        ink = _ink_for_fill(fill)
        fsize = float(ent.get("font_size", 12.8))
        has_subunits = etype == "complex" and bool(ent.get("subunits"))
        avail_h = 26.0 if has_subunits else (h * 0.34 if etype == "receptor" else (max(20.0, h - 14.0) if etype == "gene" else max(20.0, h - 8.0)))
        lbl_lines = wrap_text_lines(ent["label"], max(40.0, w - 16), fsize, bold=True)
        while len(lbl_lines) * (fsize * 1.2) > avail_h and fsize > 9.5:
            fsize = round(fsize - 0.8, 1)
            lbl_lines = wrap_text_lines(ent["label"], max(40.0, w - 14), fsize, bold=True)
        cy_base = (y + 22) if has_subunits else (y + h * 0.78 if etype == "receptor" else (y + 10 + (h - 10) / 2.0 if etype == "gene" else y + h / 2.0))
        for li, line in enumerate(lbl_lines):
            ty = cy_base + (li - (len(lbl_lines) - 1) / 2.0) * (fsize * 1.2) + fsize * 0.32
            _text(eg, x + w / 2.0, ty, line, size=fsize, fill=ink, font_weight="bold", font_style=font_style, text_anchor="middle", id=f"label-{eid}-{li + 1}")

        # Significance star or sub-annotation badge (placed top-left to stay clear of top-right PTM badges)
        if ent.get("significance"):
            sig_color = ink if "value" in ent else "#B83A2D"
            _text(eg, x + 10, y + 14, str(ent["significance"]), size=10.5, fill=sig_color, font_weight="bold", text_anchor="start")

        # PTM Badges (P, Ub, Ac, Me, GTP...)
        for p_idx, ptm in enumerate(ent.get("ptms", [])):
            tag = str(ptm)
            used_ptms.add(tag)
            pbg, pfg = PTM_COLORS.get(tag, ("#2C3E50", "#FFFFFF"))
            px = x + w - 6 - p_idx * 22
            py = y - 2 if etype != "receptor" else y + h - 4
            pg = _el(ptm_layer, "g", id=f"ptm-{eid}-{p_idx + 1}")
            r = 9.5 if len(tag) <= 2 else 11.5
            _el(pg, "circle", cx=f"{px:g}", cy=f"{py:g}", r=f"{r:g}", fill=pbg, stroke="#FFFFFF", stroke_width="1.4")
            _text(pg, px, py + 3.5, tag, size=8.8 if len(tag) <= 2 else 7.6, fill=pfg, font_weight="bold", text_anchor="middle")

        provenance["entities"].append({
            "id": f"entity-{eid}",
            "label": ent["label"],
            "type": etype,
            "canonical_id": ent.get("canonical_id", ""),
            "species": ent.get("species", ""),
            "compartment": ent.get("compartment", ""),
            "ptms": ent.get("ptms", []),
            "value": ent.get("value"),
            "significance": ent.get("significance"),
            "source": ent["source"],
        })

    # Synchronized Bottom Legend (Interactions + PTM badges + Data Colorbar)
    leg_y = height - 62
    _el(legend_layer, "line", x1="20", y1=f"{leg_y:g}", x2=f"{width - 20:g}", y2=f"{leg_y:g}", stroke="#D5E0EA", stroke_width="1.1")
    x_cur = 24.0
    row_y = leg_y + 20
    custom_leg = plan.get("legend", {})
    for kind in sorted(used_interactions):
        st = INTERACTION_STYLES[kind]
        lbl = custom_leg.get(kind, st["label_zh"] if needs_cjk else st["label"])
        seg_w = 28.0
        item_w = seg_w + 8 + estimate_text_width_px(lbl, 11.0) + 18
        if x_cur + item_w > width - (210 if has_data_color else 20):
            x_cur = 24.0
            row_y += 18
        _draw_stroked_polyline(legend_layer, [(x_cur, row_y - 4), (x_cur + seg_w, row_y - 4)], st["color"], 2.1, st["dash"])
        _draw_bio_marker(legend_layer, (x_cur, row_y - 4), (x_cur + seg_w, row_y - 4), st["color"], st["marker"])
        _text(legend_layer, x_cur + seg_w + 6, row_y, lbl, size=11.0, fill="#1E2F3F")
        x_cur += item_w

    for ptm in sorted(used_ptms):
        pbg, pfg = PTM_COLORS.get(ptm, ("#2C3E50", "#FFFFFF"))
        if x_cur + 72 > width - (210 if has_data_color else 20):
            x_cur = 24.0
            row_y += 18
        _el(legend_layer, "circle", cx=f"{x_cur + 8:g}", cy=f"{row_y - 4:g}", r="7.5", fill=pbg)
        _text(legend_layer, x_cur + 8, row_y - 1, ptm, size=7.8, fill=pfg, font_weight="bold", text_anchor="middle")
        _text(legend_layer, x_cur + 20, row_y, f"PTM:{ptm}", size=10.5, fill="#1E2F3F")
        x_cur += 72

    if has_data_color:
        # Synchronized diverging colorbar on bottom-right
        cb_x = width - 196
        cb_y = leg_y + 12
        cb_w = 156
        steps = 81
        sw = cb_w / steps
        explicit_scale = str(data_enc.get("scale", "")).lower()
        is_seq = (explicit_scale == "sequential") or (explicit_scale != "diverging" and not (vmin < 0 < vmax))
        for i in range(steps):
            val = vmin + (vmax - vmin) * (i / (steps - 1))
            c = _sequential_color(val, vmin, vmax) if is_seq else _diverging_color(val, vmin, vmax)
            _el(legend_layer, "rect", x=f"{cb_x + i * sw:g}", y=f"{cb_y:g}", width=f"{sw + 0.5:g}", height="11", fill=c)
        _el(legend_layer, "rect", x=f"{cb_x:g}", y=f"{cb_y:g}", width=f"{cb_w:g}", height="11", fill="none", stroke="#8A9BA8", stroke_width="0.8")
        cb_title = data_enc.get("label", "log2FC")
        _text(legend_layer, cb_x + cb_w / 2.0, cb_y - 3, cb_title, size=9.8, fill="#2A4054", font_weight="bold", text_anchor="middle")
        _text(legend_layer, cb_x, cb_y + 22, f"{vmin:g}", size=9.2, fill="#4A6075", text_anchor="start")
        if not is_seq:
            zero_x=cb_x+cb_w*(-vmin)/(vmax-vmin)
            provenance["zero_x"]=zero_x
            _el(legend_layer,"line",x1=zero_x,x2=zero_x,y1=cb_y,y2=cb_y+13,stroke="#263849",stroke_width=.85)
            _text(legend_layer, zero_x, cb_y + (33 if min(zero_x-cb_x,cb_x+cb_w-zero_x)<25 else 22), "0", size=9.2, fill="#4A6075", text_anchor="middle")
        _text(legend_layer, cb_x + cb_w, cb_y + 22, f"+{vmax:g}" if (vmax > 0 and not is_seq) else f"{vmax:g}", size=9.2, fill="#4A6075", text_anchor="end")

    footer = plan.get("scale_note") or ("Schematic biological pathway — italic: gene, upright: protein" if not needs_cjk else "生物机制示意图（斜体：基因，正体：蛋白/复合物；非物理比例）")
    _text(footer_layer, 24, height - 8, footer, size=9.8, fill="#607385", id="pathway-footer")

    return root, provenance


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan", type=Path, help="Pathway JSON plan")
    ap.add_argument("output", type=Path, help="Output SVG path")
    args = ap.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    root, prov = build_pathway(plan)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(args.output, encoding="utf-8", xml_declaration=True)
    src_out = args.output.with_suffix(".sources.json")
    src_out.write_text(json.dumps(prov, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"svg": str(args.output), "sources": str(src_out), "warnings": prov["warnings"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
