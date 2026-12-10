"""Publication-grade scientific chart engine with 7 chart types, journal presets, CJK font discovery, and exact row-to-SVG provenance."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import is_color_like
from matplotlib.lines import Line2D

from font_utils import contains_cjk, discover_fonts

# Colorblind-safe Okabe-Ito / Nature-inspired scientific palette
OKABE_ITO = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#334E68"]

JOURNAL_PRESETS: dict[str, dict] = {
    "nature": {"width_mm": 183.0, "base_font": 8.5, "title_font": 9.5, "panel_case": "lower", "line_width": 1.3, "palette": OKABE_ITO},
    "nature_single": {"width_mm": 89.0, "base_font": 8.0, "title_font": 9.0, "panel_case": "lower", "line_width": 1.2, "palette": OKABE_ITO},
    "science": {"width_mm": 175.0, "base_font": 9.0, "title_font": 10.0, "panel_case": "upper", "line_width": 1.4, "palette": OKABE_ITO},
    "cell": {"width_mm": 174.0, "base_font": 9.0, "title_font": 10.5, "panel_case": "upper", "line_width": 1.5, "palette": OKABE_ITO},
    "ieee": {"width_mm": 180.0, "base_font": 9.0, "title_font": 10.0, "panel_case": "upper", "line_width": 1.3, "palette": ["#004488", "#BB5566", "#228833", "#DDAA33", "#66CCEE"]},
    "presentation": {"width_mm": 220.0, "base_font": 11.5, "title_font": 13.0, "panel_case": "upper", "line_width": 2.0, "palette": OKABE_ITO},
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite_float(row: dict, field: str, line: int) -> float:
    raw = row.get(field)
    if raw is None or isinstance(raw, bool):
        raise ValueError(f"Expected finite number at source row {line}, field '{field}', got {raw!r}")
    try:
        val = float(raw)
        if math.isfinite(val):
            return val
    except (ValueError, TypeError):
        pass
    raise ValueError(f"Expected finite number at source row {line}, field '{field}', got {raw!r}")


def read_table_rows(path: Path, config: dict, required: set[str]):
    """Yield (row_number, row_dict) with exact source coordinates and uncached-formula protection."""
    ext = path.suffix.lower()
    if ext == ".xlsx":
        from openpyxl import load_workbook
        wb_v = load_workbook(path, read_only=True, data_only=True)
        wb_r = load_workbook(path, read_only=True, data_only=False)
        try:
            sheet_name = config["sheet"]
            ws_v, ws_r = wb_v[sheet_name], wb_r[sheet_name]
            head_row = int(config.get("header_row", 1))
            iter_v = iter(ws_v.iter_rows(min_row=head_row, values_only=True))
            iter_r = iter(ws_r.iter_rows(min_row=head_row, values_only=True))
            fields = next(iter_v, ())
            _ = next(iter_r, ())
            selected = {v: i for i, v in enumerate(fields) if v in required}
            if selected.keys() != required or any(fields.count(f) != 1 for f in required):
                raise ValueError(f"Missing or duplicate headers in XLSX sheet '{sheet_name}': need {sorted(required)}")
            for line, (rv, rr) in enumerate(zip(iter_v, iter_r), start=head_row + 1):
                if all(v is None for v in rv):
                    continue
                out = {}
                for f, idx in selected.items():
                    val = rv[idx]
                    raw_val = rr[idx] if idx < len(rr) else None
                    if val is None and isinstance(raw_val, str) and raw_val.startswith("="):
                        raise ValueError(f"Uncached Excel formula at {sheet_name}!R{line}C{idx+1} ({raw_val}); recalculate or confirm source value")
                    out[f] = val
                yield line, out
        finally:
            wb_v.close()
            wb_r.close()
        return

    delim = config.get("delimiter", "\t" if ext == ".tsv" else ",")
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=delim)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or not required.issubset(fields):
            raise ValueError(f"Missing or duplicate headers in {path.name}: need {sorted(required)}, got {fields}")
        for row in reader:
            if None in row:
                raise ValueError(f"Unexpected extra cells at source row {reader.line_num}")
            yield reader.line_num, row


def _error_span(row: dict, line: int, y: float, sym: str | None, bounds: list[str] | None, mode: str) -> tuple[float, float] | None:
    if bounds:
        lo, hi = _finite_float(row, bounds[0], line), _finite_float(row, bounds[1], line)
        lower, upper = (y - lo, hi - y) if mode == "bounds" else (lo, hi)
    elif sym:
        lower = upper = _finite_float(row, sym, line)
    else:
        return None
    if not (0 <= lower < math.inf and 0 <= upper < math.inf):
        raise ValueError(f"Invalid error interval at source row {line}: lower={lower}, upper={upper}")
    return lower, upper


def _draw_annotations(ax, annotations: list[dict]) -> None:
    for ann in annotations or []:
        atype = ann.get("type", "text")
        if atype == "bracket":
            x1, x2, y = float(ann["x1"]), float(ann["x2"]), float(ann["y"])
            h = float(ann.get("height", (ax.get_ylim()[1] - ax.get_ylim()[0]) * 0.03))
            ax.plot([x1, x1, x2, x2], [y, y + h, y + h, y], color="#1F2933", lw=1.1, clip_on=False)
            ax.text((x1 + x2) / 2.0, y + h * 1.15, str(ann["label"]), ha="center", va="bottom", fontsize=ann.get("fontsize", 8.5), fontweight="bold", color="#1F2933")
        elif atype == "hline":
            ax.axhline(float(ann["y"]), color=ann.get("color", "#64748B"), linestyle=ann.get("linestyle", "--"), lw=1.0, label=ann.get("label"))
        elif atype == "vline":
            ax.axvline(float(ann["x"]), color=ann.get("color", "#64748B"), linestyle=ann.get("linestyle", "--"), lw=1.0, label=ann.get("label"))
        else:
            ax.text(float(ann["x"]), float(ann["y"]), str(ann["label"]), fontsize=ann.get("fontsize", 8.5), color=ann.get("color", "#1F2933"), ha=ann.get("ha", "left"))


def _plot_heatmap(ax, fig, table: Path, config: dict, prefix: str) -> list[dict]:
    x_field, y_field, val_field = config["x"], config["y"], config["value"]
    required = {x_field, y_field, val_field}
    raw_cells = []
    xs_order, ys_order = [], []
    for line, row in read_table_rows(table, config, required):
        xv, yv = str(row[x_field]), str(row[y_field])
        vv = _finite_float(row, val_field, line)
        if xv not in xs_order:
            xs_order.append(xv)
        if yv not in ys_order:
            ys_order.append(yv)
        raw_cells.append((line, xv, yv, vv))
    xs = config.get("category_order", xs_order)
    ys = config.get("y_order", ys_order)
    grid = [[float("nan") for _ in xs] for _ in ys]
    xi = {v: i for i, v in enumerate(xs)}
    yi = {v: i for i, v in enumerate(ys)}
    trace = []
    for line, xv, yv, vv in raw_cells:
        grid[yi[yv]][xi[xv]] = vv
    im = ax.imshow(grid, cmap=config.get("cmap", "RdBu_r"), aspect="auto", vmin=config.get("vmin"), vmax=config.get("vmax"))
    im.set_gid(f"{prefix}heatmap-image")
    ax.set_xticks(range(len(xs)), xs, rotation=config.get("x_rotation", 0))
    ax.set_yticks(range(len(ys)), ys)
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    if config.get("colorbar_label"):
        cbar.set_label(config["colorbar_label"])
    vals = [c[3] for c in raw_cells]
    vmin_eff = float(config["vmin"]) if config.get("vmin") is not None else min(vals)
    vmax_eff = float(config["vmax"]) if config.get("vmax") is not None else max(vals)
    mid_v = (vmin_eff + vmax_eff) / 2.0
    half_v = max(1e-9, (vmax_eff - vmin_eff) / 2.0)
    for line, xv, yv, vv in raw_cells:
        r, c = yi[yv], xi[xv]
        txt_col = "#FFFFFF" if abs(vv - mid_v) / half_v > 0.58 else "#111827"
        txt = ax.text(c, r, f"{vv:{config.get('value_fmt', '.2f')}}", ha="center", va="center", fontsize=8.0, color=txt_col, fontweight="bold" if txt_col == "#FFFFFF" else "normal")
        txt.set_gid(f"{prefix}row-{line}")
        trace.append({"svg_element": f"{prefix}row-{line}", "error_elements": [], "row": line, "x": xv, "y": vv, "series": yv, "fields": {"x": x_field, "y": y_field, "value": val_field}})
    return trace


def _plot_distribution(ax, table: Path, config: dict, prefix: str, palette: list[str]) -> list[dict]:
    kind = config["kind"]
    x_field, y_field = config["x"], config["y"]
    required = {x_field, y_field}
    groups: dict[str, list[tuple[int, float]]] = {}
    for line, row in read_table_rows(table, config, required):
        g = str(row[x_field])
        v = _finite_float(row, y_field, line)
        groups.setdefault(g, []).append((line, v))
    order = config.get("category_order", list(groups.keys()))
    data = [[v for _, v in groups[g]] for g in order]
    positions = list(range(len(order)))

    if kind == "box":
        bp = ax.boxplot(data, positions=positions, widths=0.52, patch_artist=True, medianprops={"color": "#111827", "lw": 1.6})
        for idx, patch in enumerate(bp["boxes"]):
            patch.set_facecolor(palette[idx % len(palette)])
            patch.set_alpha(0.55)
            patch.set_gid(f"{prefix}box-{idx + 1}")
    else:
        vp = ax.violinplot(data, positions=positions, showmedians=True, showextrema=True)
        for idx, body in enumerate(vp["bodies"]):
            body.set_facecolor(palette[idx % len(palette)])
            body.set_alpha(0.55)
            body.set_gid(f"{prefix}violin-{idx + 1}")

    trace = []
    for idx, g in enumerate(order):
        entries = groups[g]
        n = len(entries)
        for j, (line, val) in enumerate(entries):
            jitter = ((j / max(1, n - 1)) - 0.5) * 0.22 if n > 1 else 0.0
            pt = ax.plot(idx + jitter, val, marker="o", linestyle="none", markersize=4.2, color=palette[idx % len(palette)], markeredgecolor="#FFFFFF", markeredgewidth=0.5, zorder=4)[0]
            pt.set_gid(f"{prefix}row-{line}")
            trace.append({"svg_element": f"{prefix}row-{line}", "error_elements": [], "row": line, "x": g, "y": val, "series": g, "fields": {"x": x_field, "y": y_field}})
    ax.set_xticks(positions, order, rotation=config.get("x_rotation", 0))
    return trace


def plot_panel(ax, fig, table: Path, config: dict, panel_label: str, preset: dict) -> list[dict]:
    kind = config["kind"]
    prefix = f"{panel_label}-" if panel_label else ""
    palette = preset["palette"]

    if kind == "heatmap":
        trace = _plot_heatmap(ax, fig, table, config, prefix)
        ax.set(xlabel=config.get("xlabel", ""), ylabel=config.get("ylabel", ""), title=config.get("title", ""))
        return trace
    if kind in {"box", "violin"}:
        trace = _plot_distribution(ax, table, config, prefix, palette)
        ax.set(xlabel=config["xlabel"], ylabel=config["ylabel"], title=config.get("title", ""))
        ax.grid(axis="y", alpha=0.22, linestyle="--")
        ax.set_axisbelow(True)
        _draw_annotations(ax, config.get("annotations", []))
        return trace

    if kind not in {"line", "scatter", "bar", "barh"}:
        raise ValueError(f"Unsupported chart kind '{kind}'; supported: line, scatter, bar, barh, box, violin, heatmap")

    x_field, y_field = config["x"], config["y"]
    category = config.get("x_categorical", kind in {"bar", "barh"})
    group = config.get("series")
    err_sym = config.get("error")
    err_bounds = config.get("error_fields")
    err_mode = config.get("error_mode", "bounds")
    count_field = config.get("sample_count")

    if err_bounds is not None and (err_sym or not isinstance(err_bounds, list) or len(err_bounds) != 2 or err_mode not in {"bounds", "magnitudes"}):
        raise ValueError("Use either 'error' or two 'error_fields' with error_mode='bounds'|'magnitudes'")
    if (err_sym or err_bounds) and not config.get("error_definition"):
        raise ValueError("error_definition is required whenever error bars or CI ribbons are plotted")

    required = {f for f in (x_field, y_field, group, err_sym, count_field, *(err_bounds or [])) if f}
    series: dict[str | None, list] = {}
    labels: dict[str, int] = {}
    trace: list[dict] = []

    for line, row in read_table_rows(table, config, required):
        if any(row[f] is None or not str(row[f]).strip() for f in required):
            raise ValueError(f"Missing required value at source row {line}")
        x_raw = str(row[x_field]) if category else _finite_float(row, x_field, line)
        x_pos = labels.setdefault(x_raw, len(labels)) if category else x_raw
        y_val = _finite_float(row, y_field, line)
        n_val = _finite_float(row, count_field, line) if count_field else None
        if n_val is not None and (n_val < 1 or not n_val.is_integer()):
            raise ValueError(f"Invalid sample_count at source row {line}: {n_val}")
        s_name = str(row[group]) if group else None
        span = _error_span(row, line, y_val, err_sym, err_bounds, err_mode)
        series.setdefault(s_name, []).append((x_pos, y_val, span, line, x_raw, n_val))

    if not series:
        raise ValueError("Source table produced 0 data rows")

    order = config.get("series_order", list(series.keys()))
    if len(order) != len(series) or set(order) != set(series):
        raise ValueError("series_order must match input series exactly")

    if "category_order" in config:
        ord_x = config["category_order"]
        if not category or len(ord_x) != len(labels) or set(ord_x) != set(labels):
            raise ValueError("category_order must match all categorical values exactly")
        labels = {v: i for i, v in enumerate(ord_x)}
        series = {k: [(labels[rx], y, e, ln, rx, n) for _, y, e, ln, rx, n in ents] for k, ents in series.items()}

    styles = config.get("series_styles", {})
    if set(styles) - set(series):
        raise ValueError("series_styles references an unknown series")

    extent = [(y - e[0], y + e[1]) if e else (y, y) for ents in series.values() for _, y, e, _, _, _ in ents]
    yscale = config.get("yscale", "linear")
    if yscale not in {"linear", "log"}:
        raise ValueError("yscale must be 'linear' or 'log'")
    if yscale == "log":
        if kind in {"bar", "barh"} or any(lo <= 0 for lo, _ in extent):
            raise ValueError("Log scale requires positive values/errors and a non-bar chart")
        ax.set_xscale("log") if kind == "barh" else ax.set_yscale("log")

    ylim = config.get("ylim")
    if ylim:
        lo, hi = float(ylim[0]), float(ylim[1])
        if not lo < hi or any(a < lo or b > hi for a, b in extent) or (kind in {"bar", "barh"} and not lo <= 0 <= hi):
            raise ValueError("Requested axis limits clip data/error bars or truncate bar zero baseline")
        ax.set_xlim(lo, hi) if kind == "barh" else ax.set_ylim(lo, hi)

    x_positions = sorted({e[0] for ents in series.values() for e in ents})
    spacing = min((b - a for a, b in zip(x_positions, x_positions[1:])), default=1.0)
    bar_w = config.get("bar_width", 0.74 * spacing) / max(1, len(series))
    legend_handles = []
    lw = float(preset["line_width"])

    for idx, s_name in enumerate(order):
        entries = series[s_name]
        if kind == "line" and not category:
            entries = sorted(entries, key=lambda t: t[0])
        xs, ys, errs, lines, raw_xs, counts = zip(*entries)
        st = styles.get(s_name, {})
        color = st.get("color", palette[idx % len(palette)])
        if not is_color_like(color):
            raise ValueError(f"Invalid color for series '{s_name}': {color}")

        if kind in {"bar", "barh"}:
            if len(xs) != len(set(xs)):
                raise ValueError(f"Multiple observations map to the same bar category in series '{s_name}'")
            shifted = [v + (idx - (len(series) - 1) / 2.0) * bar_w for v in xs]
            hatch = st.get("hatch", ("", "//", "..", "xx", "\\\\")[idx % 5])
            if kind == "bar":
                bars = ax.bar(shifted, ys, width=bar_w, color=color, edgecolor="#1F2933", linewidth=0.6, label=s_name, hatch=hatch)
            else:
                bars = ax.barh(shifted, ys, height=bar_w, color=color, edgecolor="#1F2933", linewidth=0.6, label=s_name, hatch=hatch)
            legend_handles.append(bars)
            for patch, ln in zip(bars, lines):
                patch.set_gid(f"{prefix}row-{ln}")
            plot_xs = shifted
        else:
            marker = st.get("marker", ("o", "s", "^", "D", "v")[idx % 5])
            lstyle = st.get("line", ("-", "--", "-.", ":")[idx % 4]) if kind == "line" else "none"
            legend_handles.append(Line2D([], [], color=color, marker=marker, linestyle=lstyle, linewidth=lw, label=s_name))
            if kind == "line":
                ax.plot(xs, ys, color=color, linestyle=lstyle, linewidth=lw, zorder=2)[0].set_gid(f"{prefix}series-{idx + 1}")
                if config.get("shaded_error") and all(e is not None for e in errs):
                    lo_curve = [y - e[0] for y, e in zip(ys, errs)]
                    hi_curve = [y + e[1] for y, e in zip(ys, errs)]
                    band = ax.fill_between(xs, lo_curve, hi_curve, color=color, alpha=0.16, zorder=1)
                    band.set_gid(f"{prefix}series-{idx + 1}-band")
            for xx, yy, ln in zip(xs, ys, lines):
                pt = ax.plot(xx, yy, linestyle="none", marker=marker, color=color, markersize=5.5, markeredgecolor="#FFFFFF", markeredgewidth=0.6, zorder=4)[0]
                pt.set_gid(f"{prefix}row-{ln}")
            plot_xs = xs

        for xx, yy, span, ln, rx, cnt in zip(plot_xs, ys, errs, lines, raw_xs, counts):
            err_ids = []
            if span and not (kind == "line" and config.get("shaded_error")):
                if kind == "barh":
                    eb = ax.errorbar(yy, xx, xerr=[[span[0]], [span[1]]], fmt="none", ecolor="#1F2933", elinewidth=1.0, capsize=2.8, zorder=5)
                else:
                    eb = ax.errorbar(xx, yy, yerr=[[span[0]], [span[1]]], fmt="none", ecolor=color if kind != "bar" else "#1F2933", elinewidth=1.0, capsize=2.8, zorder=5)
                for ci, art in enumerate((*eb.lines[1], *eb.lines[2]), start=1):
                    eid = f"{prefix}row-{ln}-error-{ci}"
                    art.set_gid(eid)
                    err_ids.append(eid)
            trace.append({
                "svg_element": f"{prefix}row-{ln}",
                "error_elements": err_ids,
                "row": ln,
                "sheet": config.get("sheet"),
                "series": s_name,
                "fields": {"x": x_field, "y": y_field, "series": group, "error": err_bounds or err_sym, "sample_count": count_field},
                "x": rx,
                "y": yy,
                "sample_count": cnt,
                "error": span[0] if err_sym else span,
                "error_interval": [yy - span[0], yy + span[1]] if span else None,
            })

    if kind == "barh":
        ax.set(xlabel=config["ylabel"], ylabel=config["xlabel"], title=config.get("title", ""))
        if category:
            ax.set_yticks(list(labels.values()), list(labels.keys()))
        ax.grid(axis="x", alpha=0.22, linestyle="--")
    else:
        ax.set(xlabel=config["xlabel"], ylabel=config["ylabel"], title=config.get("title", ""))
        if category:
            ax.set_xticks(list(labels.values()), list(labels.keys()), rotation=config.get("x_rotation", 0))
        ax.grid(axis="y", alpha=0.22, linestyle="--")
    ax.set_axisbelow(True)
    if group:
        ax.legend(handles=legend_handles, loc=config.get("legend_location", "best"), frameon=False)
    _draw_annotations(ax, config.get("annotations", []))
    return trace


def build_chart(table_path: Path, config_path: Path, out_dir: Path) -> dict:
    config = json.loads(config_path.read_text(encoding="utf-8-sig"))
    preset = JOURNAL_PRESETS.get(config.get("style_preset", "nature"), JOURNAL_PRESETS["nature"])
    panels = config.get("panels", [config])
    if not (1 <= len(panels) <= 12):
        raise ValueError("Chart figure supports 1 to 12 panels")
    cols = int(config.get("columns", min(2, len(panels))))
    rows_n = math.ceil(len(panels) / cols)

    needs_cjk = contains_cjk(json.dumps(config, ensure_ascii=False))
    finfo = discover_fonts()
    font_chain = []
    if needs_cjk:
        font_chain.extend(finfo["cjk"][:2])
    font_chain.extend(finfo["latin"][:2])
    for fb in ("DejaVu Sans", "Noto Sans CJK SC", "Arial"):
        if fb not in font_chain:
            font_chain.append(fb)

    base_font = float(config.get("font_size", preset["base_font"]))
    matplotlib.rcParams.update({
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.family": "sans-serif",
        "font.sans-serif": font_chain,
        "axes.unicode_minus": False,
        "font.size": base_font,
        "axes.titlesize": float(preset["title_font"]),
        "axes.labelsize": base_font + 0.5,
        "xtick.labelsize": base_font - 0.5,
        "ytick.labelsize": base_font - 0.5,
        "legend.fontsize": base_font - 0.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "xtick.direction": "out",
        "ytick.direction": "out",
    })

    width_mm = float(config.get("width_mm", preset["width_mm"]))
    height_mm = float(config.get("height_mm", width_mm * (0.58 * rows_n / max(1, cols)) + (14.0 if rows_n > 1 else 6.0)))
    figsize = config.get("inches") or [width_mm / 25.4, height_mm / 25.4]

    fig, axes = plt.subplots(rows_n, cols, squeeze=False, figsize=figsize, layout="constrained")
    trace, panel_maps, footnotes = [], [], []

    for idx, (ax, pcfg) in enumerate(zip(axes.flat, panels)):
        letter = (chr(ord("a") + idx) if preset["panel_case"] == "lower" else chr(ord("A") + idx)) if len(panels) > 1 else ""
        ptable = (config_path.parent / pcfg["table"]) if "table" in pcfg else table_path
        marks = plot_panel(ax, fig, ptable, pcfg, letter, preset)
        trace.extend(marks)
        if letter:
            ax.text(-0.14, 1.07, letter, transform=ax.transAxes, fontsize=base_font + 3.0, fontweight="bold", va="top", ha="left")
        panel_maps.append({
            "panel": letter or None,
            "dataset": ptable.name,
            "source_path": pcfg.get("table", ptable.name),
            "sha256": sha256_file(ptable),
            "field_map": pcfg,
            "marks": len(marks),
        })
        if pcfg.get("error_definition"):
            footnotes.append(f"({letter}) {pcfg['error_definition']}" if letter else pcfg["error_definition"])

    for ax in list(axes.flat)[len(panels):]:
        fig.delaxes(ax)
    if len(panels) > 1 and config.get("title"):
        fig.suptitle(config["title"], fontsize=base_font + 2.0, fontweight="bold")
    if footnotes:
        fig.supxlabel("Error bars: " + " | ".join(footnotes), fontsize=max(7.5, base_font - 1.0))

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = config.get("stem", "chart")
    dpi = int(config.get("dpi", 300))
    transparent = bool(config.get("transparent", False))
    for ext in ("svg", "pdf", "png"):
        fig.savefig(out_dir / f"{stem}.{ext}", dpi=dpi, transparent=transparent)
    plt.close(fig)

    provenance = {
        "style_preset": config.get("style_preset", "nature"),
        "width_mm": width_mm,
        "dpi": dpi,
        "font_chain": font_chain,
        "panels": panel_maps,
        "field_map": config,
        "marks": trace,
        "outputs": {f"{stem}.{ext}": sha256_file(out_dir / f"{stem}.{ext}") for ext in ("svg", "pdf", "png")},
    }
    if len(panels) == 1:
        provenance.update({"dataset": panel_maps[0]["dataset"], "sha256": panel_maps[0]["sha256"]})
    (out_dir / f"{stem}-sources.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
    return provenance


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("table", type=Path)
    ap.add_argument("config", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    prov = build_chart(args.table, args.config, args.output)
    print(json.dumps({"panels": len(prov["panels"]), "marks": len(prov["marks"]), "outputs": prov["outputs"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
