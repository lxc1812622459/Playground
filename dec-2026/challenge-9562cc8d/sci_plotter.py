"""Publication-grade scientific data plotter (CSV/TSV/SQLite -> editable SVG, PDF, 300 DPI PNG, stats & standalone caption.md)."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sqlite3
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import TwoSlopeNorm

from font_utils import contains_cjk, recommended_font_stack

try:
    from scipy import stats as sp_stats
except ImportError:
    sp_stats = None

# Colorblind-safe & grayscale-distinct Okabe-Ito palette + paired markers/linestyles
OKABE_ITO = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#332288", "#000000"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "*"]
LINESTYLES = ["-", "--", "-.", ":", (0, (5, 1)), (0, (3, 1, 1, 1))]

PRESETS = {
    "nature_single": {"width_mm": 89.0, "base_font": 8.0, "title_font": 9.0, "panel_case": "lower"},
    "nature_double": {"width_mm": 183.0, "base_font": 8.5, "title_font": 9.5, "panel_case": "lower"},
    "science_double": {"width_mm": 175.0, "base_font": 9.0, "title_font": 10.0, "panel_case": "upper"},
    "report": {"width_mm": 180.0, "base_font": 9.5, "title_font": 11.0, "panel_case": "upper"},
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_table(source_path: Path, sqlite_table: str | None = None, sqlite_query: str | None = None) -> tuple[list[str], list[dict]]:
    ext = source_path.suffix.lower()
    if ext in {".sqlite", ".db", ".sqlite3"}:
        conn = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)
        try:
            cur = conn.cursor()
            if sqlite_query:
                cur.execute(sqlite_query)
            else:
                tbl = sqlite_table or cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchone()[0]
                cur.execute(f'SELECT * FROM "{tbl}"')
            headers = [d[0] for d in cur.description]
            rows = [dict(zip(headers, r)) for r in cur.fetchall()]
            return headers, rows
        finally:
            conn.close()
    delim = "\t" if ext == ".tsv" else ","
    with source_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=delim)
        headers = list(reader.fieldnames or [])
        rows = list(reader)
    return headers, rows


def _to_float(val) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in {"na", "nan", "null", "none", "n/a"}:
        return None
    try:
        x = float(s)
        return x if math.isfinite(x) else None
    except ValueError:
        return None


def _bh_fdr(pvals: list[float]) -> list[float]:
    m = len(pvals)
    if m == 0:
        return []
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [1.0] * m
    prev = 1.0
    for rank_rev, idx in enumerate(reversed(order)):
        rank = m - rank_rev
        val = min(prev, pvals[idx] * m / rank)
        adj[idx] = min(1.0, val)
        prev = adj[idx]
    return adj


def _stars(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def _plot_panel(ax, fig, rows: list[dict], pcfg: dict, preset: dict) -> dict:
    kind = str(pcfg.get("type", "scatter")).lower()
    stats_out: dict = {"type": kind, "title": pcfg.get("title", "")}
    base_fs = float(preset["base_font"])

    if kind == "scatter":
        xcol, ycol, hue = pcfg["x"], pcfg["y"], pcfg.get("hue")
        groups: dict[str, list[tuple[float, float]]] = {}
        dropped = 0
        for r in rows:
            xv, yv = _to_float(r.get(xcol)), _to_float(r.get(ycol))
            if xv is None or yv is None:
                dropped += 1
                continue
            g = str(r.get(hue, "All")) if hue else "All"
            groups.setdefault(g, []).append((xv, yv))
        all_x, all_y = [], []
        for gi, (gname, pts) in enumerate(groups.items()):
            xs = np.array([p[0] for p in pts])
            ys = np.array([p[1] for p in pts])
            all_x.extend(xs.tolist())
            all_y.extend(ys.tolist())
            col = OKABE_ITO[gi % len(OKABE_ITO)]
            mk = MARKERS[gi % len(MARKERS)]
            lbl = f"{gname} (n={len(pts)})" if hue else f"Observations (n={len(pts)})"
            ax.scatter(xs, ys, s=22, alpha=0.75, color=col, marker=mk, edgecolors="white", linewidths=0.4, label=lbl, zorder=3)
        if pcfg.get("regression", True) and len(all_x) >= 3:
            xa, ya = np.array(all_x), np.array(all_y)
            slope, intercept = np.polyfit(xa, ya, 1)
            xline = np.linspace(xa.min(), xa.max(), 100)
            yline = slope * xline + intercept
            ax.plot(xline, yline, color="#1F2D3D", linewidth=1.6, linestyle="--", zorder=4, label="OLS fit")
            r_val = float(np.corrcoef(xa, ya)[0, 1])
            p_txt = ""
            if sp_stats is not None:
                pr, pp = sp_stats.pearsonr(xa, ya)
                sr, sp_p = sp_stats.spearmanr(xa, ya)
                stats_out.update({"pearson_r": round(float(pr), 4), "pearson_p": float(pp), "spearman_rho": round(float(sr), 4), "spearman_p": float(sp_p)})
                p_txt = f"r = {pr:.3f}, p = {pp:.2e}\nρ = {sr:.3f}, n = {len(xa)}"
            else:
                stats_out["pearson_r"] = round(r_val, 4)
                p_txt = f"r = {r_val:.3f}, n = {len(xa)}"
            ax.text(0.04, 0.96, p_txt, transform=ax.transAxes, va="top", ha="left", fontsize=base_fs - 0.5,
                    bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor="#CBD5E1", alpha=0.9))
        if hue or pcfg.get("legend", True):
            ax.legend(frameon=True, facecolor="white", edgecolor="#DCE5EE", fontsize=base_fs - 1.0, loc="best")
        stats_out.update({"n_plotted": len(all_x), "n_dropped_missing": dropped})

    elif kind in {"box_strip", "violin_strip", "bar_ci"}:
        gcol, ycol = pcfg["x"], pcfg["y"]
        groups_map: dict[str, list[float]] = {}
        dropped = 0
        for r in rows:
            yv = _to_float(r.get(ycol))
            gv = str(r.get(gcol, "")).strip()
            if yv is None or not gv:
                dropped += 1
                continue
            groups_map.setdefault(gv, []).append(yv)
        order = pcfg.get("order") or list(groups_map.keys())
        order = [g for g in order if g in groups_map]
        data = [np.array(groups_map[g]) for g in order]
        pos = np.arange(len(order))
        rng = np.random.default_rng(42)

        if kind == "box_strip":
            bp = ax.boxplot(data, positions=pos, widths=0.46, patch_artist=True, showfliers=False,
                            medianprops=dict(color="#111827", linewidth=1.6),
                            whiskerprops=dict(color="#334155", linewidth=1.1),
                            capprops=dict(color="#334155", linewidth=1.1))
            for i, patch in enumerate(bp["boxes"]):
                patch.set_facecolor(OKABE_ITO[i % len(OKABE_ITO)])
                patch.set_alpha(0.32)
                patch.set_edgecolor(OKABE_ITO[i % len(OKABE_ITO)])
                patch.set_linewidth(1.3)
        elif kind == "violin_strip":
            vp = ax.violinplot(data, positions=pos, widths=0.55, showmedians=True, showextrema=False)
            for i, body in enumerate(vp["bodies"]):
                body.set_facecolor(OKABE_ITO[i % len(OKABE_ITO)])
                body.set_alpha(0.32)
                body.set_edgecolor(OKABE_ITO[i % len(OKABE_ITO)])
        else:  # bar_ci
            err_mode = str(pcfg.get("error_mode", "ci95")).lower()
            means = [float(np.mean(d)) for d in data]
            errs = []
            for d in data:
                sd = float(np.std(d, ddof=1)) if len(d) >= 2 else 0.0
                if err_mode == "sd":
                    errs.append(sd)
                elif err_mode == "sem":
                    errs.append(sd / math.sqrt(max(1, len(d))))
                else:
                    errs.append(1.96 * sd / math.sqrt(max(1, len(d))))
            ax.bar(pos, means, yerr=errs, width=0.52, capsize=4, color=[OKABE_ITO[i % len(OKABE_ITO)] for i in range(len(order))],
                   alpha=0.72, edgecolor="#1F2D3D", linewidth=0.9, error_kw=dict(ecolor="#1F2D3D", elinewidth=1.2))
            stats_out["error_definition"] = {"sd": "Mean ± SD", "sem": "Mean ± SEM", "ci95": "Mean ± 95% CI"}.get(err_mode, "Mean ± 95% CI")

        # Overlay jittered individual points for transparency
        if pcfg.get("show_points", True):
            for i, d in enumerate(data):
                pts_d = d if len(d) <= 250 else rng.choice(d, size=250, replace=False)
                jitter = rng.uniform(-0.14, 0.14, size=len(pts_d))
                ax.scatter(np.full_like(pts_d, pos[i], dtype=float) + jitter, pts_d,
                           s=14, alpha=0.65, color=OKABE_ITO[i % len(OKABE_ITO)], marker=MARKERS[i % len(MARKERS)],
                           edgecolors="white", linewidths=0.3, zorder=3)

        ax.set_xticks(pos)
        ax.set_xticklabels([f"{g}\n(n={len(groups_map[g])})" for g in order])

        # Omnibuses & pairwise tests
        if sp_stats is not None and len(data) >= 2 and pcfg.get("stats", True):
            kw_stat, kw_p = sp_stats.kruskal(*data) if len(data) >= 2 else (0.0, 1.0)
            stats_out["kruskal_H"] = round(float(kw_stat), 4)
            stats_out["kruskal_p"] = float(kw_p)
            pairs = []
            raw_p = []
            if len(data) <= 5:
                for i in range(len(data)):
                    for j in range(i + 1, len(data)):
                        _, pv = sp_stats.mannwhitneyu(data[i], data[j], alternative="two-sided")
                        pairs.append((i, j))
                        raw_p.append(float(pv))
                adj_p = _bh_fdr(raw_p)
                stats_out["pairwise_mannwhitney_fdr"] = [
                    {"g1": order[i], "g2": order[j], "p_raw": round(rp, 6), "p_fdr": round(ap, 6), "sig": _stars(ap)}
                    for (i, j), rp, ap in zip(pairs, raw_p, adj_p)
                ]
                # Draw top significant brackets cleanly
                ymax = max(float(np.max(d)) for d in data)
                ymin = min(float(np.min(d)) for d in data)
                span = max(1e-6, ymax - ymin)
                sig_pairs = [((i, j), ap) for (i, j), ap in zip(pairs, adj_p) if ap < 0.05][:3]
                for b_idx, ((i, j), ap) in enumerate(sig_pairs):
                    by = ymax + span * (0.08 + 0.11 * b_idx)
                    ax.plot([pos[i], pos[i], pos[j], pos[j]], [by - span * 0.025, by, by, by - span * 0.025], color="#1F2D3D", linewidth=1.0)
                    ax.text((pos[i] + pos[j]) / 2.0, by + span * 0.01, f"{_stars(ap)} (FDR={ap:.2g})", ha="center", va="bottom", fontsize=base_fs - 1.2)
                if sig_pairs:
                    ax.set_ylim(top=ymax + span * (0.16 + 0.12 * len(sig_pairs)))
        stats_out["group_summaries"] = {
            g: {"n": len(groups_map[g]), "median": round(float(np.median(groups_map[g])), 4), "mean": round(float(np.mean(groups_map[g])), 4), "sd": round(float(np.std(groups_map[g], ddof=1)), 4) if len(groups_map[g]) > 1 else 0.0}
            for g in order
        }
        stats_out["n_dropped_missing"] = dropped

    elif kind == "corr_heatmap":
        cols = pcfg.get("columns")
        if not cols:
            cols = [k for k in rows[0].keys() if sum(_to_float(r.get(k)) is not None for r in rows) >= 0.85 * len(rows)]
        mat = np.full((len(cols), len(cols)), np.nan)
        col_vecs = {}
        for c in cols:
            col_vecs[c] = [_to_float(r.get(c)) for r in rows]
        for i, c1 in enumerate(cols):
            for j, c2 in enumerate(cols):
                pairs = [(a, b) for a, b in zip(col_vecs[c1], col_vecs[c2]) if a is not None and b is not None]
                if len(pairs) >= 3:
                    a_arr = np.array([p[0] for p in pairs])
                    b_arr = np.array([p[1] for p in pairs])
                    if np.std(a_arr) > 0 and np.std(b_arr) > 0:
                        mat[i, j] = float(np.corrcoef(a_arr, b_arr)[0, 1])
        norm = TwoSlopeNorm(vmin=-1.0, vcenter=0.0, vmax=1.0)
        im = ax.imshow(mat, cmap="RdBu_r", norm=norm, aspect="auto")
        ax.set_xticks(range(len(cols)))
        ax.set_yticks(range(len(cols)))
        ax.set_xticklabels(cols, rotation=38, ha="right", fontsize=max(6.5, base_fs - 1.0))
        ax.set_yticklabels(cols, fontsize=max(6.5, base_fs - 1.0))
        for i in range(len(cols)):
            for j in range(len(cols)):
                v = mat[i, j]
                if math.isfinite(v):
                    txt_col = "white" if abs(v) >= 0.55 else "#132230"
                    ax.text(j, i, f"{v:.2f}", ha="center", va="center", color=txt_col, fontsize=max(6.0, base_fs - 1.5))
        cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        cbar.set_label("Pearson r", fontsize=base_fs - 0.5)
        stats_out["columns"] = cols

    elif kind == "line_ci":
        xcol, ycol, hue = pcfg["x"], pcfg["y"], pcfg.get("hue")
        grouped: dict[str, dict[float, list[float]]] = {}
        for r in rows:
            xv, yv = _to_float(r.get(xcol)), _to_float(r.get(ycol))
            if xv is None or yv is None:
                continue
            g = str(r.get(hue, "Series")) if hue else "Series"
            grouped.setdefault(g, {}).setdefault(xv, []).append(yv)
        for gi, (gname, xmap) in enumerate(grouped.items()):
            xs = sorted(xmap.keys())
            means = np.array([np.mean(xmap[x]) for x in xs])
            sds = np.array([np.std(xmap[x], ddof=1) if len(xmap[x]) > 1 else 0.0 for x in xs])
            col = OKABE_ITO[gi % len(OKABE_ITO)]
            ls = LINESTYLES[gi % len(LINESTYLES)]
            mk = MARKERS[gi % len(MARKERS)]
            ax.plot(xs, means, color=col, linestyle=ls, marker=mk, markersize=4.5, linewidth=1.7, label=gname)
            if np.any(sds > 0):
                ax.fill_between(xs, means - sds, means + sds, color=col, alpha=0.16)
        ax.legend(frameon=True, facecolor="white", edgecolor="#DCE5EE", fontsize=base_fs - 1.0, loc="best")
        stats_out["error_definition"] = "Mean ± SD ribbon"

    if pcfg.get("title"):
        ax.set_title(pcfg["title"], fontweight="bold", pad=6)
    if pcfg.get("xlabel") or (kind != "corr_heatmap" and pcfg.get("x")):
        ax.set_xlabel(pcfg.get("xlabel") or pcfg.get("x", ""))
    if pcfg.get("ylabel") or (kind != "corr_heatmap" and pcfg.get("y")):
        ax.set_ylabel(pcfg.get("ylabel") or pcfg.get("y", ""))
    if pcfg.get("y_scale") == "log":
        ax.set_yscale("log")
    if kind != "corr_heatmap":
        ax.grid(axis="y", linestyle=":", alpha=0.45, color="#94A3B8")
    return stats_out


def build_visualization(source_path: Path, config_path: Path, out_dir: Path) -> dict:
    cfg = json.loads(config_path.read_text(encoding="utf-8-sig"))
    preset = PRESETS.get(cfg.get("preset", "nature_double"), PRESETS["nature_double"])
    needs_cjk = contains_cjk(json.dumps(cfg, ensure_ascii=False))
    fonts = [f.strip().strip("'\"") for f in recommended_font_stack(needs_cjk=needs_cjk).split(",") if f.strip()]
    base_fs = float(cfg.get("font_size", preset["base_font"]))

    matplotlib.rcParams.update({
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.family": "sans-serif",
        "font.sans-serif": fonts,
        "axes.unicode_minus": False,
        "font.size": base_fs,
        "axes.titlesize": float(preset["title_font"]),
        "axes.labelsize": base_fs + 0.5,
        "xtick.labelsize": base_fs - 0.5,
        "ytick.labelsize": base_fs - 0.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
    })

    panels = cfg.get("panels") or [cfg]
    cols = int(cfg.get("cols", min(2, len(panels))))
    rows_n = math.ceil(len(panels) / max(1, cols))
    width_mm = float(cfg.get("width_mm", preset["width_mm"]))
    height_mm = float(cfg.get("height_mm", width_mm * (0.56 * rows_n / max(1, cols)) + 16.0))
    dpi = int(cfg.get("dpi", 300))
    stem = cfg.get("stem", "figure")

    fig, axes = plt.subplots(rows_n, cols, squeeze=False, figsize=(width_mm / 25.4, height_mm / 25.4), layout="constrained")
    panel_stats = []
    for idx, (ax, pcfg) in enumerate(zip(axes.flat, panels)):
        p_src = (config_path.parent / pcfg["source"]) if "source" in pcfg else source_path
        _, rows = load_table(p_src, sqlite_table=pcfg.get("sqlite_table"), sqlite_query=pcfg.get("sqlite_query"))
        st = _plot_panel(ax, fig, rows, pcfg, preset)
        letter = (chr(ord("a") + idx) if preset["panel_case"] == "lower" else chr(ord("A") + idx)) if len(panels) > 1 else ""
        if letter:
            ax.text(-0.14, 1.08, letter, transform=ax.transAxes, fontsize=base_fs + 3.0, fontweight="bold", va="top", ha="left")
            st["panel"] = letter
        panel_stats.append(st)

    for ax in list(axes.flat)[len(panels):]:
        fig.delaxes(ax)
    if cfg.get("title") and len(panels) > 1:
        fig.suptitle(cfg["title"], fontsize=base_fs + 2.0, fontweight="bold")

    out_dir.mkdir(parents=True, exist_ok=True)
    for ext in ("svg", "pdf", "png"):
        fig.savefig(out_dir / f"{stem}.{ext}", dpi=dpi)
    plt.close(fig)

    # Auto-generate standalone publication-ready caption.md
    cap_lines = [f"# Figure Caption — {cfg.get('title') or stem}", ""]
    for st in panel_stats:
        prefix = f"**({st['panel']})** " if st.get("panel") else ""
        desc = f"{prefix}{st.get('title') or st['type']}."
        if st.get("pearson_r") is not None:
            desc += f" Pearson r = {st['pearson_r']}, Spearman ρ = {st.get('spearman_rho')}, n = {st.get('n_plotted')}."
        if st.get("kruskal_p") is not None:
            desc += f" Kruskal-Wallis H = {st['kruskal_H']}, p = {st['kruskal_p']:.2e}; pairwise Mann-Whitney U with BH-FDR correction."
        if st.get("error_definition"):
            desc += f" Error representation: {st['error_definition']}."
        if st.get("n_dropped_missing"):
            desc += f" Excluded {st['n_dropped_missing']} rows with missing values."
        cap_lines.append(desc)
    cap_lines.append(f"\nSource file: `{source_path.name}` (SHA-256 `{sha256_file(source_path)[:12]}...`). Palette: Okabe-Ito colorblind-safe with paired markers/linestyles.")
    (out_dir / "caption.md").write_text("\n\n".join(cap_lines) + "\n", encoding="utf-8")

    report = {
        "source": source_path.name,
        "source_sha256": sha256_file(source_path),
        "preset": cfg.get("preset", "nature_double"),
        "width_mm": width_mm,
        "height_mm": height_mm,
        "dpi": dpi,
        "fonts": fonts,
        "panels": panel_stats,
        "outputs": {
            "svg": f"{stem}.svg",
            "pdf": f"{stem}.pdf",
            "png": f"{stem}.png",
            "caption": "caption.md",
        },
    }
    (out_dir / f"{stem}.provenance.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path, help="Primary CSV/TSV/SQLite data file")
    ap.add_argument("config", type=Path, help="JSON chart config")
    ap.add_argument("out_dir", type=Path, help="Output directory")
    args = ap.parse_args()
    rep = build_visualization(args.source, args.config, args.out_dir)
    print(json.dumps(rep, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
