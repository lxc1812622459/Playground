"""Publication-grade multi-panel scientific schematic SVG builder (stacks, insets, callouts, calibrated scale bars, semantic links)."""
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

LINK_STYLES: dict[str, dict] = {
    "causal": {"color": "#0072B2", "dash": "", "marker": "arrow", "width": 2.3, "label": "Causal / Mechanism", "label_zh": "因果 / 机制作用"},
    "sequence": {"color": "#1F3A52", "dash": "", "marker": "arrow", "width": 2.2, "label": "Temporal sequence", "label_zh": "时间顺序"},
    "transport": {"color": "#D55E00", "dash": "10 4", "marker": "arrow", "width": 2.2, "label": "Energy / Transport", "label_zh": "能量 / 传输"},
    "feedback": {"color": "#009E73", "dash": "8 3 2 3", "marker": "arrow", "width": 2.1, "label": "Feedback loop", "label_zh": "反馈回路"},
    "inhibits": {"color": "#C0392B", "dash": "", "marker": "tbar", "width": 2.3, "label": "Inhibition / Blocking", "label_zh": "抑制 / 阻断"},
    "association": {"color": "#5C6770", "dash": "5 4", "marker": "none", "width": 2.0, "label": "Undirected association", "label_zh": "无向关联"},
    "bidirectional": {"color": "#7A3E9D", "dash": "", "marker": "both", "width": 2.1, "label": "Bidirectional exchange", "label_zh": "双向耦合"},
}

NODE_PALETTE: dict[str, tuple[str, str]] = {
    "primary": ("#EAF4FB", "#0072B2"),
    "secondary": ("#EEF8F3", "#009E73"),
    "accent": ("#FFF4EB", "#D55E00"),
    "neutral": ("#F4F6F9", "#3B5166"),
    "highlight": ("#F5EFFA", "#7A3E9D"),
    "control": ("#F2F4F7", "#52606D"),
}


def _el(parent: ET.Element, tag: str, **attrs) -> ET.Element:
    clean = {k.replace("_", "-"): str(v) for k, v in attrs.items() if v is not None}
    return ET.SubElement(parent, f"{{{SVG_NS}}}{tag}", clean)


def _text(parent: ET.Element, x: float, y: float, content: str, size: float = 12.5, fill: str = "#162433", **attrs) -> ET.Element:
    node = _el(parent, "text", x=f"{x:g}", y=f"{y:g}", fill=fill, font_size=f"{size:g}", **attrs)
    node.text = content
    return node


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
    pi, rem, on = 0, pattern[0], True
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


def _draw_marker(parent: ET.Element, prev_pt: tuple[float, float], tip_pt: tuple[float, float], color: str, marker: str) -> None:
    if marker == "none":
        return
    dx, dy = tip_pt[0] - prev_pt[0], tip_pt[1] - prev_pt[1]
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return
    ux, uy = dx / dist, dy / dist
    if marker == "tbar":
        bx, by = tip_pt[0] - 2.0 * ux, tip_pt[1] - 2.0 * uy
        _el(parent, "line", x1=f"{bx - 7 * uy:g}", y1=f"{by + 7 * ux:g}", x2=f"{bx + 7 * uy:g}", y2=f"{by - 7 * ux:g}", stroke=color, stroke_width="2.8", stroke_linecap="round")
        return
    bx, by = tip_pt[0] - 10.5 * ux, tip_pt[1] - 10.5 * uy
    left = (bx - 4.8 * uy, by + 4.8 * ux)
    right = (bx + 4.8 * uy, by - 4.8 * ux)
    _el(parent, "polygon", points=f"{tip_pt[0]:g},{tip_pt[1]:g} {left[0]:g},{left[1]:g} {right[0]:g},{right[1]:g}", fill=color)


def _anchor(box: list[float], side: str, pos: float = 0.5) -> tuple[float, float]:
    x, y, w, h = box
    return {"top": (x + w * pos, y), "bottom": (x + w * pos, y + h), "left": (x, y + h * pos), "right": (x + w, y + h * pos)}[side]


def _best_sides(a: list[float], b: list[float]) -> tuple[str, str]:
    dx = (b[0] + b[2] / 2) - (a[0] + a[2] / 2)
    dy = (b[1] + b[3] / 2) - (a[1] + a[3] / 2)
    if abs(dx) >= abs(dy):
        return ("right", "left") if dx >= 0 else ("left", "right")
    return ("bottom", "top") if dy >= 0 else ("top", "bottom")


def build_schematic(plan: dict) -> tuple[ET.Element, dict]:
    needs_cjk = contains_cjk(json.dumps(plan, ensure_ascii=False))
    font_stack = plan.get("font_family") or recommended_font_stack(needs_cjk=needs_cjk)
    width, height = [float(v) for v in plan.get("size", [1180, 700])]
    if not (360 <= width <= 4200 and 240 <= height <= 3600):
        raise ValueError(f"Unsupported canvas size: {width}x{height}")

    nodes: dict[str, dict] = {}
    provenance: dict = {
        "title": plan.get("title", ""),
        "font_family": font_stack,
        "canvas": [width, height],
        "panels": [],
        "stacks": [],
        "nodes": [],
        "links": [],
        "insets": [],
        "callouts": [],
        "scale_bars": [],
        "uncertainties": list(plan.get("uncertainties", [])),
    }

    for n in plan.get("nodes", []):
        nid = n["id"]
        if not ID_RE.fullmatch(nid) or nid in nodes:
            raise ValueError(f"Invalid or duplicate node ID: {nid}")
        if not str(n.get("source", "")).strip():
            raise ValueError(f"Missing source locator for node: {nid}")
        nodes[nid] = n

    root = ET.Element(f"{{{SVG_NS}}}svg", {"width": f"{width:g}", "height": f"{height:g}", "viewBox": f"0 0 {width:g} {height:g}", "font-family": font_stack})
    bg_layer = _el(root, "g", id="layer-background")
    panel_layer = _el(root, "g", id="layer-panels")
    stack_layer = _el(root, "g", id="layer-stacks")
    link_layer = _el(root, "g", id="layer-links")
    node_layer = _el(root, "g", id="layer-nodes")
    inset_layer = _el(root, "g", id="layer-insets")
    callout_layer = _el(root, "g", id="layer-callouts")
    edge_lbl_layer = _el(root, "g", id="layer-edge-labels")
    scale_layer = _el(root, "g", id="layer-scale-bars")
    legend_layer = _el(root, "g", id="layer-legend")
    footer_layer = _el(root, "g", id="layer-footer")

    # Background & Title Header
    _el(bg_layer, "rect", x="0", y="0", width=f"{width:g}", height=f"{height:g}", fill="#FFFFFF")
    _el(bg_layer, "rect", x="0", y="0", width=f"{width:g}", height="58", fill="#F6F9FC")
    _el(bg_layer, "line", x1="0", y1="58", x2=f"{width:g}", y2="58", stroke="#DCE5EE", stroke_width="1.2")
    _text(bg_layer, 24, 33, plan.get("title", "Scientific Schematic"), size=19.5, fill="#0F2438", font_weight="bold", id="schematic-title")
    if plan.get("subtitle"):
        _text(bg_layer, 24, 50, plan["subtitle"], size=11.2, fill="#4A6075", id="schematic-subtitle")

    # Multi-Panel Composite Containers (with bold A, B, C badges)
    panel_boxes: dict[str, list[float]] = {}
    for idx, p in enumerate(plan.get("panels", [])):
        pid = p["id"]
        px, py, pw, ph = [float(v) for v in p["box"]]
        panel_boxes[pid] = [px, py, pw, ph]
        pg = _el(panel_layer, "g", id=f"panel-{pid}", data_source=p.get("source", ""))
        if p.get("source"):
            _el(pg, "desc").text = str(p["source"])
        _el(pg, "rect", x=f"{px:g}", y=f"{py:g}", width=f"{pw:g}", height=f"{ph:g}", rx="10", fill=p.get("fill", "#FAFBFD"), stroke=p.get("stroke", "#C4D3E0"), stroke_width="1.5")
        letter = p.get("letter", chr(ord("A") + idx))
        _el(pg, "rect", x=f"{px + 10:g}", y=f"{py + 10:g}", width="24", height="24", rx="6", fill="#1B3A57")
        _text(pg, px + 22, py + 26.5, letter, size=13.5, fill="#FFFFFF", font_weight="bold", text_anchor="middle")
        _text(pg, px + 42, py + 26.5, p["label"], size=13.5, fill="#13293D", font_weight="bold", id=f"panel-label-{pid}")
        provenance["panels"].append({"id": f"panel-{pid}", "letter": letter, "label": p["label"], "box": p["box"], "source": p.get("source", "")})

    # Layered Cross-Section / Device Stacks
    for st in plan.get("stacks", []):
        sid = st["id"]
        sx, sy, sw = float(st["x"]), float(st["y"]), float(st["width"])
        sg = _el(stack_layer, "g", id=f"stack-{sid}", data_source=st.get("source", ""))
        if st.get("source"):
            _el(sg, "desc").text = str(st["source"])
        cur_y = sy
        layer_records = []
        for l_idx, lyr in enumerate(st.get("layers", [])):
            lh = float(lyr.get("height", 44))
            lfill = lyr.get("fill", ["#D6EAF8", "#D5F5E3", "#FCF3CF", "#EBDEF0", "#EAECEE"][l_idx % 5])
            lstroke = lyr.get("stroke", "#2E4053")
            lid = lyr.get("id", f"{sid}-L{l_idx + 1}")
            lg = _el(sg, "g", id=f"strata-{lid}", data_source=lyr.get("source", st.get("source", "")))
            _el(lg, "desc").text = str(lyr.get("source", st.get("source", "")))
            _el(lg, "rect", x=f"{sx:g}", y=f"{cur_y:g}", width=f"{sw:g}", height=f"{lh:g}", fill=lfill, stroke=lstroke, stroke_width="1.4")
            _text(lg, sx + sw / 2.0, cur_y + lh / 2.0 + 4.2, lyr["label"], size=12.0, fill="#132230", font_weight="bold", text_anchor="middle", id=f"label-{lid}")
            if lyr.get("thickness"):
                _text(lg, sx + sw + 10, cur_y + lh / 2.0 + 4, str(lyr["thickness"]), size=10.5, fill="#4A6075", text_anchor="start")
            layer_records.append({"id": f"strata-{lid}", "label": lyr["label"], "thickness": lyr.get("thickness"), "y_span": [cur_y, cur_y + lh], "source": lyr.get("source", st.get("source", ""))})
            cur_y += lh
        provenance["stacks"].append({"id": f"stack-{sid}", "layers": layer_records})

    # Semantic Links between Nodes
    used_kinds: set[str] = set()
    link_ids: set[str] = set()
    for idx, lk in enumerate(plan.get("links", []), start=1):
        lid = lk.get("id", f"l{idx}")
        if not ID_RE.fullmatch(lid) or lid in link_ids:
            raise ValueError(f"Invalid or duplicate link ID: {lid}")
        link_ids.add(lid)
        src = str(lk.get("source", "")).strip()
        if not src:
            raise ValueError(f"Missing source locator for link: {lid}")
        frm, to = lk["from"], lk["to"]
        if frm not in nodes or to not in nodes:
            raise ValueError(f"Link {lid} references unknown node: {frm} -> {to}")
        kind = lk.get("kind", "causal")
        if kind not in LINK_STYLES:
            raise ValueError(f"Unknown link kind '{kind}' on {lid}")
        st = LINK_STYLES[kind]
        used_kinds.add(kind)

        sa, sb = _best_sides(nodes[frm]["box"], nodes[to]["box"])
        side_a, side_b = lk.get("from_side", sa), lk.get("to_side", sb)
        start = _anchor(nodes[frm]["box"], side_a, float(lk.get("from_pos", 0.5)))
        end = _anchor(nodes[to]["box"], side_b, float(lk.get("to_pos", 0.5)))
        if lk.get("via"):
            pts = [start, *[(float(p[0]), float(p[1])) for p in lk["via"]], end]
        elif abs(start[0] - end[0]) < 12 or abs(start[1] - end[1]) < 12:
            pts = [start, end]
        else:
            mx = (start[0] + end[0]) / 2.0
            pts = [start, (mx, start[1]), (mx, end[1]), end] if side_a in {"left", "right"} else [start, (start[0], (start[1] + end[1]) / 2.0), (end[0], (start[1] + end[1]) / 2.0), end]

        color = lk.get("color", st["color"])
        dash = "5 4" if lk.get("uncertain") else st["dash"]
        eg = _el(link_layer, "g", id=f"link-{lid}", data_from=frm, data_to=to, data_kind=kind, data_source=src)
        _el(eg, "desc").text = src
        _draw_stroked_polyline(eg, pts, color, st["width"], dash)
        if st["marker"] == "both":
            _draw_marker(eg, pts[-2], pts[-1], color, "arrow")
            _draw_marker(eg, pts[1], pts[0], color, "arrow")
        else:
            _draw_marker(eg, pts[-2], pts[-1], color, st["marker"])

        lbl = lk.get("label", "")
        if lk.get("uncertain") and lbl and "?" not in lbl:
            lbl = f"{lbl} (?)"
        if lbl:
            if lk.get("label_at"):
                lx, ly = float(lk["label_at"][0]), float(lk["label_at"][1])
            else:
                k = max(range(len(pts) - 1), key=lambda i: math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]))
                lx = (pts[k][0] + pts[k + 1][0]) / 2.0
                ly = (pts[k][1] + pts[k + 1][1]) / 2.0 - 4.0
            pw = estimate_text_width_px(lbl, 10.8, bold=True) + 12
            elg = _el(edge_lbl_layer, "g", id=f"link-label-group-{lid}")
            _el(elg, "rect", x=f"{lx - pw / 2:g}", y=f"{ly - 11:g}", width=f"{pw:g}", height="16.5", rx="4", fill="#FFFFFF", fill_opacity="0.94", stroke=color, stroke_width="0.7", stroke_opacity="0.45")
            _text(elg, lx, ly + 1, lbl, size=10.8, fill=color, font_weight="bold", text_anchor="middle", id=f"link-label-{lid}")
        provenance["links"].append({"id": f"link-{lid}", "from": frm, "to": to, "kind": kind, "label": lbl, "source": src})

    # Conceptual / Structural Nodes
    for nid, n in nodes.items():
        x, y, w, h = [float(v) for v in n["box"]]
        theme = n.get("theme", "primary")
        dfill, dstroke = NODE_PALETTE.get(theme, NODE_PALETTE["primary"])
        fill, stroke = n.get("fill", dfill), n.get("stroke", dstroke)
        shape = n.get("shape", "rect")
        ng = _el(node_layer, "g", id=f"node-{nid}", data_source=n["source"])
        _el(ng, "desc").text = str(n["source"])
        if shape == "pill":
            _el(ng, "rect", x=f"{x:g}", y=f"{y:g}", width=f"{w:g}", height=f"{h:g}", rx=f"{h / 2.0:g}", fill=fill, stroke=stroke, stroke_width="1.8")
        elif shape == "circle":
            _el(ng, "ellipse", cx=f"{x + w / 2:g}", cy=f"{y + h / 2:g}", rx=f"{w / 2:g}", ry=f"{h / 2:g}", fill=fill, stroke=stroke, stroke_width="1.8")
        else:
            _el(ng, "rect", x=f"{x:g}", y=f"{y:g}", width=f"{w:g}", height=f"{h:g}", rx="8", fill=fill, stroke=stroke, stroke_width="1.8")
            _el(ng, "rect", x=f"{x:g}", y=f"{y:g}", width="5", height=f"{h:g}", rx="2.5", fill=stroke)
        fsize = float(n.get("font_size", 12.8))
        lines = wrap_text_lines(n["label"], max(40.0, w - 18), fsize, bold=True)
        for li, ln in enumerate(lines):
            ty = y + h / 2.0 + (li - (len(lines) - 1) / 2.0) * (fsize * 1.22) + fsize * 0.32
            _text(ng, x + w / 2.0, ty, ln, size=fsize, fill="#132230", font_weight="bold", text_anchor="middle", id=f"label-{nid}-{li + 1}")
        provenance["nodes"].append({"id": f"node-{nid}", "label": n["label"], "box": n["box"], "source": n["source"]})

    # Inset Zoom Boxes + Dotted Projection Rays
    for idx, ins in enumerate(plan.get("insets", []), start=1):
        iid = ins.get("id", f"inset-{idx}")
        sx, sy, sw, sh = [float(v) for v in ins["source_box"]]
        tx, ty, tw, th = [float(v) for v in ins["target_box"]]
        col = ins.get("color", "#D55E00")
        ig = _el(inset_layer, "g", id=f"inset-{iid}", data_source=ins.get("source", ""))
        _draw_stroked_polyline(ig, [(sx, sy), (sx + sw, sy), (sx + sw, sy + sh), (sx, sy + sh), (sx, sy)], col, 1.8, "5 3")
        _draw_stroked_polyline(ig, [(sx + sw, sy), (tx, ty)], col, 1.3, "3 4")
        _draw_stroked_polyline(ig, [(sx + sw, sy + sh), (tx, ty + th)], col, 1.3, "3 4")
        provenance["insets"].append({"id": f"inset-{iid}", "source_box": ins["source_box"], "target_box": ins["target_box"], "source": ins.get("source", "")})

    # Callout Leader Lines
    for idx, co in enumerate(plan.get("callouts", []), start=1):
        cid = co.get("id", f"c{idx}")
        tx, ty = float(co["target"][0]), float(co["target"][1])
        lx, ly = float(co["label_at"][0]), float(co["label_at"][1])
        cg = _el(callout_layer, "g", id=f"callout-{cid}", data_source=co.get("source", ""))
        _el(cg, "polyline", points=f"{tx:g},{ty:g} {lx:g},{ly:g}", fill="none", stroke="#3B5166", stroke_width="1.3")
        _el(cg, "circle", cx=f"{tx:g}", cy=f"{ty:g}", r="3.2", fill="#D55E00", stroke="#FFFFFF", stroke_width="0.8")
        anc = "start" if lx >= tx else "end"
        _text(cg, lx + (5 if anc == "start" else -5), ly + 4, co["text"], size=11.0, fill="#1B2A38", font_weight="bold", text_anchor=anc, id=f"callout-label-{cid}")
        provenance["callouts"].append({"id": f"callout-{cid}", "text": co["text"], "source": co.get("source", "")})

    # Calibrated Scale Bars (strictly calibrated with calibration_note & source)
    for idx, sb in enumerate(plan.get("scale_bars", []), start=1):
        val = float(sb["value"])
        cpp = float(sb["canvas_units_per_unit"])
        if val <= 0 or cpp <= 0 or not sb.get("calibration_note") or not sb.get("source"):
            raise ValueError("Calibrated scale_bars require positive value, canvas_units_per_unit, calibration_note, and source")
        bar_len = val * cpp
        sx, sy = float(sb["at"][0]), float(sb["at"][1])
        if not all(math.isfinite(v) for v in (val, cpp, sx, sy, bar_len)) or not (0 <= sx <= width-bar_len and 20 <= sy <= height-5):
            raise ValueError("Scale bar is non-finite or outside the figure")
        if "reference" in sb:
            ref = sb["reference"]
            span, distance, resize = (float(ref[k]) for k in ("pixels","distance","resize"))
            if not all(math.isfinite(v) and v>0 for v in (span,distance,resize)) or ref["units"] != sb["units"]:
                raise ValueError("Invalid calibration values or units")
            if not math.isclose(cpp, span*resize/distance, rel_tol=1e-6):
                raise ValueError("Scale differs from the reference length after resizing")
        sbg = _el(scale_layer, "g", id=f"scale-bar-{idx}", data_source=sb["source"])
        _el(sbg, "desc").text = f"{sb['calibration_note']} | {sb['source']}"
        _el(sbg, "rect", x=f"{sx:g}", y=f"{sy:g}", width=f"{bar_len:g}", height="5", fill="#132230")
        _text(sbg, sx + bar_len / 2.0, sy - 5, f"{val:g} {sb['units']}", size=10.5, fill="#132230", font_weight="bold", text_anchor="middle")
        provenance["scale_bars"].append({**sb, "rendered_px": round(bar_len, 2)})

    # Synchronized Bottom Legend
    leg_y = height - 52
    _el(legend_layer, "line", x1="20", y1=f"{leg_y:g}", x2=f"{width - 20:g}", y2=f"{leg_y:g}", stroke="#D5E0EA", stroke_width="1.1")
    x_cur = 24.0
    row_y = leg_y + 20
    custom_leg = plan.get("legend", {})
    for k in sorted(used_kinds):
        st = LINK_STYLES[k]
        lbl = custom_leg.get(k, st["label_zh"] if needs_cjk else st["label"])
        seg_w = 28.0
        item_w = seg_w + 8 + estimate_text_width_px(lbl, 11.2) + 18
        if x_cur + item_w > width - 20:
            x_cur = 24.0
            row_y += 18
        _draw_stroked_polyline(legend_layer, [(x_cur, row_y - 4), (x_cur + seg_w, row_y - 4)], st["color"], 2.1, st["dash"])
        if st["marker"] == "both":
            _draw_marker(legend_layer, (x_cur, row_y - 4), (x_cur + seg_w, row_y - 4), st["color"], "arrow")
            _draw_marker(legend_layer, (x_cur + seg_w, row_y - 4), (x_cur, row_y - 4), st["color"], "arrow")
        else:
            _draw_marker(legend_layer, (x_cur, row_y - 4), (x_cur + seg_w, row_y - 4), st["color"], st["marker"])
        _text(legend_layer, x_cur + seg_w + 6, row_y, lbl, size=11.2, fill="#1E2F3F")
        x_cur += item_w

    default_footer = (
        ("Scale bar calibrated per source note" if provenance["scale_bars"] else "Conceptual schematic — not to physical scale")
        if not needs_cjk
        else ("比例尺按原始材料标定换算" if provenance["scale_bars"] else "科研概念示意图（非按物理比例绘制）")
    )
    _text(footer_layer, width - 24, height - 10, plan.get("scale_note", default_footer), size=10.0, fill="#607385", text_anchor="end", id="schematic-footer")
    return root, provenance


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    root, prov = build_schematic(plan)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(args.output, encoding="utf-8", xml_declaration=True)
    src_out = args.output.with_suffix(".sources.json")
    src_out.write_text(json.dumps(prov, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"svg": str(args.output), "sources": str(src_out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
