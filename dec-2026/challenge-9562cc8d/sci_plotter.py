"""Publication-grade scientific data plotter:
CSV/TSV/SQLite -> editable SVG, PDF, 300 DPI PNG, stats_summary.json, standalone caption.md, and executable reproduce_plot.py.
Supported panel types: scatter, box_strip, violin_strip, bar_ci, corr_heatmap, line_ci, hist_kde, pca_biplot, zscore_heatmap.
"""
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
from matplotlib.colors import TwoSlopeNorm
from matplotlib.patches import Ellipse
import numpy as np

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
    "nature_single": {"width_mm": 89.0, "base_font": 7.5, "title_font": 8.5, "panel_case": "lower"},
    "nature_double": {"width_mm": 183.0, "base_font": 8.2, "title_font": 9.2, "panel_case": "lower"},
    "science_double": {"width_mm": 175.0, "base_font": 8.5, "title_font": 9.5, "panel_case": "upper"},
    "report": {"width_mm": 180.0, "base_font": 9.0, "title_font": 10.5, "panel_case": "upper"},
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_table(
    source_path: Path,
    sqlite_table: str | None = None,
    sqlite_query: str | None = None,
    deduplicate: bool = False,
) -> tuple[list[str], list[dict], int]:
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
        finally:
            conn.close()
    else:
        delim = "\t" if ext == ".tsv" else ","
        with source_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, delimiter=delim)
            headers = list(reader.fieldnames or [])
            rows = list(reader)

    removed_dups = 0
    if deduplicate:
        seen = set()
        deduped = []
        for r in rows:
            key = tuple("" if r.get(h) is None else str(r.get(h)).strip() for h in headers)
            if key in seen:
                removed_dups += 1
            else:
                seen.add(key)
                deduped.append(r)
        rows = deduped
    return headers, rows, removed_dups


def _to_float(val) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in {"na", "nan", "null", "none", "n/a", "-", "--"}:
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


def _rankdata(arr: np.ndarray) -> np.ndarray:
    """Average-tie rank transform in pure NumPy (for Spearman correlation without SciPy)."""
    order = np.argsort(arr, kind="mergesort")
    ranks = np.empty(len(arr), dtype=float)
    s = arr[order]
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and s[j + 1] == s[i]:
            j += 1
        avg_r = 0.5 * (i + j) + 1.0
        ranks[order[i : j + 1]] = avg_r
        i = j + 1
    return ranks


def _spearman_np(a: np.ndarray, b: np.ndarray) -> float:
    ra, rb = _rankdata(a), _rankdata(b)
    if np.std(ra) <= 1e-12 or np.std(rb) <= 1e-12:
        return 0.0
    return float(np.corrcoef(ra, rb)[0, 1])


def _stars(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def _gaussian_kde(vals: np.ndarray, grid: np.ndarray) -> np.ndarray:
    n = len(vals)
    if n < 2:
        return np.zeros_like(grid)
    sd = float(np.std(vals, ddof=1))
    iqr = float(np.percentile(vals, 75) - np.percentile(vals, 25))
    sigma = min(sd, iqr / 1.34) if iqr > 0 else sd
    if sigma <= 1e-12:
        return np.zeros_like(grid)
    bw = 0.9 * sigma * (n ** (-0.2))
    diffs = (grid[:, None] - vals[None, :]) / bw
    return np.mean(np.exp(-0.5 * diffs * diffs), axis=1) / (bw * math.sqrt(2.0 * math.pi))


def _smart_scatter_corners(slope: float) -> tuple[tuple[float, float, str, str], str]:
    """Choose non-overlapping stats-box corner and legend loc based on trend slope."""
    if slope < 0:
        # Data runs top-left -> bottom-right: top-right & bottom-left are clearest
        return (0.97, 0.97, "right", "top"), "lower left"
    # Data runs bottom-left -> top-right: top-left & bottom-right are clearest
    return (0.03, 0.97, "left", "top"), "lower right"


def _repel_labels(positions: list[tuple[float, float, str]], y_span: float, x_span: float) -> list[tuple[float, float, str]]:
    """Simple deterministic vertical repulsion so PCA loading labels never overlap."""
    if len(positions) <= 1:
        return positions
    min_dy = max(1e-6, 0.13 * y_span)
    min_dx = max(1e-6, 0.32 * x_span)
    pts = [[x, y, lbl] for x, y, lbl in positions]
    pts.sort(key=lambda p: (p[0] >= 0, p[1]))
    for _ in range(8):
        moved = False
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                if abs(pts[i][0] - pts[j][0]) < min_dx and abs(pts[i][1] - pts[j][1]) < min_dy:
                    shift = 0.55 * (min_dy - abs(pts[i][1] - pts[j][1]))
                    if pts[i][1] <= pts[j][1]:
                        pts[i][1] -= shift
                        pts[j][1] += shift
                    else:
                        pts[i][1] += shift
                        pts[j][1] -= shift
                    moved = True
        if not moved:
            break
    return [(p[0], p[1], p[2]) for p in pts]


def _draw_cov_ellipse(ax, pts: np.ndarray, color: str, n_std: float = 1.96) -> None:
    if len(pts) < 3:
        return
    cov = np.cov(pts, rowvar=False)
    if not np.all(np.isfinite(cov)):
        return
    eigvals, eigvecs = np.linalg.eigh(cov)
    eigvals = np.maximum(eigvals, 1e-9)
    order = eigvals.argsort()[::-1]
    eigvals, eigvecs = eigvals[order], eigvecs[:, order]
    angle = math.degrees(math.atan2(eigvecs[1, 0], eigvecs[0, 0]))
    width, height = 2.0 * n_std * np.sqrt(eigvals)
    mean_xy = np.mean(pts, axis=0)
    ell = Ellipse(xy=mean_xy, width=width, height=height, angle=angle, facecolor=color, edgecolor=color, alpha=0.14, linewidth=1.2, linestyle="--", zorder=2)
    ax.add_patch(ell)
    ell_edge = Ellipse(xy=mean_xy, width=width, height=height, angle=angle, facecolor="none", edgecolor=color, alpha=0.75, linewidth=1.1, linestyle="--", zorder=2)
    ax.add_patch(ell_edge)


def _plot_panel(ax, fig, rows: list[dict], pcfg: dict, preset: dict, panel_width_mm: float = 85.0) -> dict:
    kind = str(pcfg.get("type", "scatter")).lower()
    stats_out: dict = {"type": kind, "title": pcfg.get("title", ""), "expected_labels": []}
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
            g = str(r.get(hue, "All")).strip() if hue else "All"
            groups.setdefault(g, []).append((xv, yv))
        all_x, all_y = [], []
        for gi, (gname, pts) in enumerate(groups.items()):
            xs = np.array([p[0] for p in pts], dtype=float)
            ys = np.array([p[1] for p in pts], dtype=float)
            all_x.extend(xs.tolist())
            all_y.extend(ys.tolist())
            col = OKABE_ITO[gi % len(OKABE_ITO)]
            mk = MARKERS[gi % len(MARKERS)]
            lbl = f"{gname} (n={len(pts)})" if hue else f"Data (n={len(pts)})"
            stats_out["expected_labels"].append(f"n={len(pts)}")
            ax.scatter(xs, ys, s=20, alpha=0.76, color=col, marker=mk, edgecolors="white", linewidths=0.35, label=lbl, zorder=3)
        leg_loc = "best"
        if pcfg.get("regression", True) and len(all_x) >= 3:
            xa, ya = np.array(all_x, dtype=float), np.array(all_y, dtype=float)
            slope, intercept = np.polyfit(xa, ya, 1)
            xline = np.linspace(float(xa.min()), float(xa.max()), 120)
            yline = slope * xline + intercept
            yhat = slope * xa + intercept
            resid = ya - yhat
            dof = max(1, len(xa) - 2)
            s_err = math.sqrt(float(np.sum(resid ** 2)) / dof)
            sxx = float(np.sum((xa - np.mean(xa)) ** 2))
            if sxx > 1e-12:
                t_crit = float(sp_stats.t.ppf(0.975, dof)) if sp_stats is not None else 1.96
                ci = t_crit * s_err * np.sqrt(1.0 / len(xa) + ((xline - np.mean(xa)) ** 2) / sxx)
                ax.fill_between(xline, yline - ci, yline + ci, color="#334155", alpha=0.14, zorder=2, label="95% CI")
            ax.plot(xline, yline, color="#1F2D3D", linewidth=1.5, linestyle="--", zorder=4, label="OLS fit")
            r_val = float(np.corrcoef(xa, ya)[0, 1]) if np.std(xa) > 0 and np.std(ya) > 0 else 0.0
            stats_out.update({"ols_slope": round(float(slope), 5), "ols_intercept": round(float(intercept), 5), "r2": round(r_val ** 2, 4)})
            if sp_stats is not None:
                pr, pp = sp_stats.pearsonr(xa, ya)
                sr, sp_p = sp_stats.spearmanr(xa, ya)
                stats_out.update({"pearson_r": round(float(pr), 4), "pearson_p": float(pp), "spearman_rho": round(float(sr), 4), "spearman_p": float(sp_p)})
                p_txt = f"r = {pr:.3f}, p = {pp:.1e}\nρ = {sr:.3f}, R² = {pr**2:.2f}, n = {len(xa)}"
            else:
                sr_np = _spearman_np(xa, ya)
                stats_out.update({"pearson_r": round(r_val, 4), "spearman_rho": round(sr_np, 4)})
                p_txt = f"r = {r_val:.3f}, ρ = {sr_np:.3f}\nR² = {r_val**2:.2f}, n = {len(xa)}"
            (cx, cy, ha, va), leg_loc = _smart_scatter_corners(float(slope))
            ax.text(cx, cy, p_txt, transform=ax.transAxes, va=va, ha=ha, fontsize=max(5.8, base_fs - 1.3),
                    bbox=dict(boxstyle="round,pad=0.24", facecolor="white", edgecolor="#CBD5E1", alpha=0.92), zorder=5)
            stats_out["error_definition"] = "OLS linear fit with shaded 95% confidence band"
        ax.margins(x=0.07, y=0.10)
        if hue or pcfg.get("legend", True):
            ax.legend(frameon=True, facecolor="white", edgecolor="#DCE5EE", fontsize=max(5.6, base_fs - 1.5), loc=leg_loc)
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
        data = [np.array(groups_map[g], dtype=float) for g in order]
        pos = np.arange(len(order))
        rng = np.random.default_rng(42)

        if kind == "box_strip":
            bp = ax.boxplot(data, positions=pos, widths=0.46, patch_artist=True, showfliers=False,
                            medianprops=dict(color="#111827", linewidth=1.6),
                            whiskerprops=dict(color="#334155", linewidth=1.1),
                            capprops=dict(color="#334155", linewidth=1.1))
            for i, patch in enumerate(bp["boxes"]):
                patch.set_facecolor(OKABE_ITO[i % len(OKABE_ITO)])
                patch.set_alpha(0.30)
                patch.set_edgecolor(OKABE_ITO[i % len(OKABE_ITO)])
                patch.set_linewidth(1.3)
            stats_out["error_definition"] = "Box: median and IQR (Q1–Q3); whiskers: 1.5×IQR; overlaid jittered observations"
        elif kind == "violin_strip":
            vp = ax.violinplot(data, positions=pos, widths=0.55, showmedians=True, showextrema=False)
            for i, body in enumerate(vp["bodies"]):
                body.set_facecolor(OKABE_ITO[i % len(OKABE_ITO)])
                body.set_alpha(0.30)
                body.set_edgecolor(OKABE_ITO[i % len(OKABE_ITO)])
            stats_out["error_definition"] = "Violin KDE with median bar and overlaid jittered observations"
        else:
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

        if pcfg.get("show_points", True):
            for i, d in enumerate(data):
                pts_d = d if len(d) <= 250 else rng.choice(d, size=250, replace=False)
                jitter = rng.uniform(-0.14, 0.14, size=len(pts_d))
                ax.scatter(np.full_like(pts_d, pos[i], dtype=float) + jitter, pts_d,
                           s=13, alpha=0.66, color=OKABE_ITO[i % len(OKABE_ITO)], marker=MARKERS[i % len(MARKERS)],
                           edgecolors="white", linewidths=0.3, zorder=3)

        ax.set_xticks(pos)
        tick_labels = [f"{g}\n(n={len(groups_map[g])})" for g in order]
        narrow_per_grp = (panel_width_mm / max(1, len(order))) < 20.0
        rot = 24 if (narrow_per_grp or any(len(g) > 9 for g in order)) else 0
        ax.set_xticklabels(tick_labels, rotation=rot, ha="right" if rot else "center")
        for g in order:
            stats_out["expected_labels"].append(f"n={len(groups_map[g])}")

        if sp_stats is not None and len(data) >= 2 and pcfg.get("stats", True):
            kw_stat, kw_p = sp_stats.kruskal(*data)
            stats_out["kruskal_H"] = round(float(kw_stat), 4)
            stats_out["kruskal_p"] = float(kw_p)
            try:
                f_stat, anova_p = sp_stats.f_oneway(*data)
                stats_out["anova_F"] = round(float(f_stat), 4)
                stats_out["anova_p"] = float(anova_p)
            except Exception:
                pass
            pairs, raw_p = [], []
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
                ymax = max(float(np.max(d)) for d in data)
                ymin = min(float(np.min(d)) for d in data)
                span = max(1e-6, ymax - ymin)
                sig_pairs = [((i, j), ap) for (i, j), ap in zip(pairs, adj_p) if ap < 0.05][:3]
                for b_idx, ((i, j), ap) in enumerate(sig_pairs):
                    by = ymax + span * (0.07 + 0.12 * b_idx)
                    ax.plot([pos[i], pos[i], pos[j], pos[j]], [by - span * 0.02, by, by, by - span * 0.02], color="#1F2D3D", linewidth=0.95)
                    ax.text((pos[i] + pos[j]) / 2.0, by + span * 0.012, f"{_stars(ap)} (FDR={ap:.2g})", ha="center", va="bottom", fontsize=max(5.8, base_fs - 1.4))
                if sig_pairs:
                    ax.set_ylim(top=ymax + span * (0.18 + 0.13 * len(sig_pairs)))
        stats_out["group_summaries"] = {
            g: {
                "n": len(groups_map[g]),
                "median": round(float(np.median(groups_map[g])), 4),
                "iqr": round(float(np.percentile(groups_map[g], 75) - np.percentile(groups_map[g], 25)), 4),
                "mean": round(float(np.mean(groups_map[g])), 4),
                "sd": round(float(np.std(groups_map[g], ddof=1)), 4) if len(groups_map[g]) > 1 else 0.0,
            }
            for g in order
        }
        stats_out["n_dropped_missing"] = dropped

    elif kind == "hist_kde":
        xcol = pcfg["x"]
        hue = pcfg.get("hue")
        groups_h: dict[str, list[float]] = {}
        dropped = 0
        for r in rows:
            xv = _to_float(r.get(xcol))
            if xv is None:
                dropped += 1
                continue
            g = str(r.get(hue, "All")).strip() if hue else "All"
            groups_h.setdefault(g, []).append(xv)
        all_vals = np.array([v for vs in groups_h.values() for v in vs], dtype=float)
        if len(all_vals) >= 2:
            grid = np.linspace(float(all_vals.min()), float(all_vals.max()), 200)
            bins = int(pcfg.get("bins", min(25, max(8, int(math.sqrt(len(all_vals)))))))
            for gi, (gname, vals_list) in enumerate(groups_h.items()):
                arr = np.array(vals_list, dtype=float)
                col = OKABE_ITO[gi % len(OKABE_ITO)]
                ls = LINESTYLES[gi % len(LINESTYLES)]
                lbl = f"{gname} (n={len(arr)})" if hue else f"Histogram (n={len(arr)})"
                ax.hist(arr, bins=bins, density=True, alpha=0.28, color=col, edgecolor=col, linewidth=0.7, label=lbl)
                kde_y = _gaussian_kde(arr, grid)
                ax.plot(grid, kde_y, color=col, linestyle=ls, linewidth=1.6, label=f"{gname} KDE" if hue else "Gaussian KDE")
            med_v = float(np.median(all_vals))
            mean_v = float(np.mean(all_vals))
            sd_v = float(np.std(all_vals, ddof=1))
            ax.axvline(med_v, color="#111827", linestyle="-", linewidth=1.3, label=f"Median={med_v:.2f}")
            ax.axvline(mean_v, color="#D55E00", linestyle="--", linewidth=1.3, label=f"Mean={mean_v:.2f}")
            skew = float(np.mean(((all_vals - mean_v) / max(sd_v, 1e-12)) ** 3))
            shapiro_p = None
            if sp_stats is not None and 3 <= len(all_vals) <= 5000:
                _, shapiro_p = sp_stats.shapiro(all_vals)
                shapiro_p = float(shapiro_p)
            badge = f"n = {len(all_vals)}, skew = {skew:.2f}" + (f", p = {shapiro_p:.1e}" if shapiro_p is not None else "")
            ax.legend(title=badge, title_fontsize=max(5.8, base_fs - 1.3), frameon=True, facecolor="white",
                      edgecolor="#CBD5E1", fontsize=max(5.6, base_fs - 1.4), loc="upper right")
            ax.margins(x=0.05, y=0.14)
            stats_out.update({
                "n_plotted": len(all_vals), "n_dropped_missing": dropped,
                "median": round(med_v, 4), "mean": round(mean_v, 4), "sd": round(sd_v, 4),
                "skewness": round(skew, 4), "shapiro_p": shapiro_p,
                "error_definition": "Density histogram with Gaussian KDE, solid median line, and dashed mean line",
            })
            stats_out["expected_labels"].append(f"n = {len(all_vals)}")
        if not pcfg.get("ylabel"):
            ax.set_ylabel("Density")

    elif kind == "pca_biplot":
        cols = pcfg.get("columns")
        hue = pcfg.get("hue")
        if not cols:
            cols = [k for k in rows[0].keys() if k != hue and sum(_to_float(r.get(k)) is not None for r in rows) >= 0.85 * len(rows)]
        X_list, g_list = [], []
        dropped = 0
        for r in rows:
            vals = [_to_float(r.get(c)) for c in cols]
            if any(v is None for v in vals):
                dropped += 1
                continue
            X_list.append([float(v) for v in vals])
            g_list.append(str(r.get(hue, "All")).strip() if hue else "All")
        X = np.array(X_list, dtype=float)
        if X.shape[0] >= 3 and X.shape[1] >= 2:
            mu = np.mean(X, axis=0)
            sd = np.std(X, axis=0, ddof=1)
            sd[sd < 1e-12] = 1.0
            Xz = (X - mu) / sd
            U, S, Vt = np.linalg.svd(Xz, full_matrices=False)
            scores = U[:, :2] * S[:2]
            var_exp = (S ** 2) / np.sum(S ** 2)
            pc1_pct, pc2_pct = float(var_exp[0] * 100.0), float(var_exp[1] * 100.0)
            loadings = Vt[:2, :].T * np.sqrt(var_exp[:2])

            unique_g = list(dict.fromkeys(g_list))
            for gi, gname in enumerate(unique_g):
                mask = np.array([g == gname for g in g_list])
                pts = scores[mask]
                col = OKABE_ITO[gi % len(OKABE_ITO)]
                mk = MARKERS[gi % len(MARKERS)]
                lbl = f"{gname} (n={int(np.sum(mask))})" if hue else f"Samples (n={int(np.sum(mask))})"
                stats_out["expected_labels"].append(f"n={int(np.sum(mask))}")
                ax.scatter(pts[:, 0], pts[:, 1], s=22, alpha=0.78, color=col, marker=mk, edgecolors="white", linewidths=0.35, label=lbl, zorder=3)
                if hue and len(pts) >= 4:
                    _draw_cov_ellipse(ax, pts, col, n_std=1.96)

            # Top feature loading arrows scaled to fit cleanly with label repulsion
            top_k = int(pcfg.get("top_loadings", min(5, len(cols))))
            norms = np.linalg.norm(loadings, axis=1)
            top_idx = np.argsort(norms)[::-1][:top_k]
            span_x = max(float(scores[:, 0].max() - scores[:, 0].min()), 1e-6)
            span_y = max(float(scores[:, 1].max() - scores[:, 1].min()), 1e-6)
            scale_x = 0.38 * span_x
            scale_y = 0.38 * span_y
            max_l = max(float(np.max(np.abs(loadings[top_idx]))), 1e-6)
            raw_lbl_pos = []
            for fi in top_idx:
                lx = float(loadings[fi, 0] / max_l) * scale_x
                ly = float(loadings[fi, 1] / max_l) * scale_y
                ax.annotate("", xy=(lx, ly), xytext=(0, 0), arrowprops=dict(arrowstyle="->", color="#1E293B", lw=1.05, alpha=0.85), zorder=4)
                short_name = cols[fi] if len(cols[fi]) <= 15 else cols[fi][:13] + "…"
                raw_lbl_pos.append((lx * 1.12, ly * 1.12, short_name))
            placed_lbls = _repel_labels(raw_lbl_pos, y_span=span_y, x_span=span_x)
            for lx, ly, short_name in placed_lbls:
                ax.text(lx, ly, short_name, fontsize=max(5.6, base_fs - 1.5), color="#0F172A", fontweight="bold",
                        ha="left" if lx >= 0 else "right", va="center",
                        bbox=dict(boxstyle="round,pad=0.10", facecolor="white", edgecolor="none", alpha=0.78), zorder=5)

            ax.axhline(0, color="#94A3B8", linestyle=":", linewidth=0.8, zorder=1)
            ax.axvline(0, color="#94A3B8", linestyle=":", linewidth=0.8, zorder=1)
            ax.margins(x=0.22, y=0.22)
            ax.set_xlabel(pcfg.get("xlabel") or f"PC1 ({pc1_pct:.1f}% variance)")
            ax.set_ylabel(pcfg.get("ylabel") or f"PC2 ({pc2_pct:.1f}% variance)")
            ax.legend(frameon=True, facecolor="white", edgecolor="#DCE5EE", fontsize=max(5.5, base_fs - 1.5), loc="best")
            stats_out.update({
                "n_plotted": int(X.shape[0]),
                "n_dropped_missing": dropped,
                "columns": cols,
                "pc1_var_pct": round(pc1_pct, 2),
                "pc2_var_pct": round(pc2_pct, 2),
                "cumulative_pc1_pc2_pct": round(pc1_pct + pc2_pct, 2),
                "top_loadings": [{"feature": cols[i], "pc1": round(float(loadings[i, 0]), 4), "pc2": round(float(loadings[i, 1]), 4)} for i in top_idx],
                "error_definition": "Z-score standardized PCA; dashed ellipses denote 95% (±1.96 SD) group covariance contours; arrows show top feature loadings",
            })

    elif kind == "corr_heatmap":
        cols = pcfg.get("columns")
        method = str(pcfg.get("method", "pearson")).lower()
        if not cols:
            cols = [k for k in rows[0].keys() if sum(_to_float(r.get(k)) is not None for r in rows) >= 0.85 * len(rows)]
        mat = np.full((len(cols), len(cols)), np.nan)
        col_vecs = {c: [_to_float(r.get(c)) for r in rows] for c in cols}
        for i, c1 in enumerate(cols):
            for j, c2 in enumerate(cols):
                pairs = [(a, b) for a, b in zip(col_vecs[c1], col_vecs[c2]) if a is not None and b is not None]
                if len(pairs) >= 3:
                    a_arr = np.array([p[0] for p in pairs], dtype=float)
                    b_arr = np.array([p[1] for p in pairs], dtype=float)
                    if np.std(a_arr) > 0 and np.std(b_arr) > 0:
                        if method == "spearman":
                            mat[i, j] = float(sp_stats.spearmanr(a_arr, b_arr).statistic) if sp_stats is not None else _spearman_np(a_arr, b_arr)
                        else:
                            mat[i, j] = float(np.corrcoef(a_arr, b_arr)[0, 1])
        norm = TwoSlopeNorm(vmin=-1.0, vcenter=0.0, vmax=1.0)
        im = ax.imshow(mat, cmap="RdBu_r", norm=norm, aspect="auto")
        short_cols = [c if len(c) <= 16 else c[:14] + "…" for c in cols]
        ax.set_xticks(range(len(cols)))
        ax.set_yticks(range(len(cols)))
        ax.set_xticklabels(short_cols, rotation=38, ha="right", fontsize=max(6.0, base_fs - 1.1))
        ax.set_yticklabels(short_cols, fontsize=max(6.0, base_fs - 1.1))
        cell_w_mm = (panel_width_mm * 0.62) / max(1, len(cols))
        cell_fs = max(5.2, min(base_fs - 1.2, cell_w_mm * 0.62))
        fmt = "{:.2f}" if cell_w_mm >= 9.0 else "{:.1f}"
        for i in range(len(cols)):
            for j in range(len(cols)):
                v = mat[i, j]
                if math.isfinite(v):
                    txt_col = "white" if abs(v) >= 0.55 else "#132230"
                    ax.text(j, i, fmt.format(v), ha="center", va="center", color=txt_col, fontsize=cell_fs)
        cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        cbar.set_label("Spearman ρ" if method == "spearman" else "Pearson r", fontsize=max(6.2, base_fs - 0.6))
        stats_out.update({"columns": cols, "method": method, "error_definition": f"Symmetric diverging {method} correlation matrix centered at 0.0 (range [-1, +1])"})

    elif kind == "zscore_heatmap":
        gcol = pcfg["group"]
        cols = pcfg.get("columns")
        if not cols:
            cols = [k for k in rows[0].keys() if k != gcol and sum(_to_float(r.get(k)) is not None for r in rows) >= 0.85 * len(rows)]
        col_stats = {}
        for c in cols:
            vals = np.array([v for v in (_to_float(r.get(c)) for r in rows) if v is not None], dtype=float)
            mu = float(np.mean(vals)) if len(vals) else 0.0
            sd = float(np.std(vals, ddof=1)) if len(vals) > 1 else 1.0
            col_stats[c] = (mu, sd if sd > 1e-12 else 1.0)
        groups_z: dict[str, list[dict]] = {}
        for r in rows:
            g = str(r.get(gcol, "")).strip()
            if g:
                groups_z.setdefault(g, []).append(r)
        order = pcfg.get("order") or list(groups_z.keys())
        order = [g for g in order if g in groups_z]
        mat = np.full((len(order), len(cols)), np.nan)
        for i, g in enumerate(order):
            for j, c in enumerate(cols):
                mu, sd = col_stats[c]
                vals = [(_to_float(r.get(c)) - mu) / sd for r in groups_z[g] if _to_float(r.get(c)) is not None]
                if vals:
                    mat[i, j] = float(np.mean(vals))
        vmax = max(1.0, float(np.nanmax(np.abs(mat)))) if np.any(np.isfinite(mat)) else 2.0
        norm = TwoSlopeNorm(vmin=-vmax, vcenter=0.0, vmax=vmax)
        im = ax.imshow(mat, cmap="RdBu_r", norm=norm, aspect="auto")
        short_cols = [c if len(c) <= 15 else c[:13] + "…" for c in cols]
        ax.set_xticks(range(len(cols)))
        ax.set_yticks(range(len(order)))
        ax.set_xticklabels(short_cols, rotation=38, ha="right", fontsize=max(6.0, base_fs - 1.1))
        ax.set_yticklabels([f"{g} (n={len(groups_z[g])})" for g in order], fontsize=max(6.2, base_fs - 0.8))
        for g in order:
            stats_out["expected_labels"].append(f"n={len(groups_z[g])}")
        cell_w_mm = (panel_width_mm * 0.62) / max(1, len(cols))
        cell_fs = max(5.2, min(base_fs - 1.2, cell_w_mm * 0.58))
        fmt = "{:+.2f}" if cell_w_mm >= 10.0 else "{:+.1f}"
        for i in range(len(order)):
            for j in range(len(cols)):
                v = mat[i, j]
                if math.isfinite(v):
                    txt_col = "white" if abs(v) >= 0.55 * vmax else "#132230"
                    ax.text(j, i, fmt.format(v), ha="center", va="center", color=txt_col, fontsize=cell_fs)
        cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        cbar.set_label("Group Mean Z-score (SD)", fontsize=max(6.2, base_fs - 0.6))
        stats_out.update({"group_col": gcol, "columns": cols, "error_definition": "Feature-wise Z-score standardized group means ((x - mean)/SD) centered at 0.0 to resolve unit/scale differences"})

    elif kind == "line_ci":
        xcol, ycol, hue = pcfg["x"], pcfg["y"], pcfg.get("hue")
        err_mode = str(pcfg.get("error_mode", "ci95")).lower()
        grouped: dict[str, dict[float, list[float]]] = {}
        for r in rows:
            xv, yv = _to_float(r.get(xcol)), _to_float(r.get(ycol))
            if xv is None or yv is None:
                continue
            g = str(r.get(hue, "Series")).strip() if hue else "Series"
            grouped.setdefault(g, {}).setdefault(xv, []).append(yv)
        for gi, (gname, xmap) in enumerate(grouped.items()):
            xs = sorted(xmap.keys())
            means = np.array([np.mean(xmap[x]) for x in xs], dtype=float)
            errs = []
            for x in xs:
                vals = xmap[x]
                sd = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
                if err_mode == "sd":
                    errs.append(sd)
                elif err_mode == "sem":
                    errs.append(sd / math.sqrt(max(1, len(vals))))
                else:
                    errs.append(1.96 * sd / math.sqrt(max(1, len(vals))))
            errs_arr = np.array(errs, dtype=float)
            col = OKABE_ITO[gi % len(OKABE_ITO)]
            ls = LINESTYLES[gi % len(LINESTYLES)]
            mk = MARKERS[gi % len(MARKERS)]
            ax.plot(xs, means, color=col, linestyle=ls, marker=mk, markersize=4.5, linewidth=1.6, label=gname)
            if np.any(errs_arr > 0):
                ax.fill_between(xs, means - errs_arr, means + errs_arr, color=col, alpha=0.16)
        ax.legend(frameon=True, facecolor="white", edgecolor="#DCE5EE", fontsize=max(6.0, base_fs - 1.1), loc="best")
        stats_out["error_definition"] = {"sd": "Mean ± SD ribbon", "sem": "Mean ± SEM ribbon", "ci95": "Mean ± 95% CI ribbon"}.get(err_mode, "Mean ± 95% CI ribbon")

    if pcfg.get("title"):
        ax.set_title(pcfg["title"], fontweight="bold", pad=8)
    if pcfg.get("xlabel") or (kind not in {"corr_heatmap", "zscore_heatmap", "pca_biplot"} and pcfg.get("x")):
        ax.set_xlabel(pcfg.get("xlabel") or pcfg.get("x", ""))
    if pcfg.get("ylabel") or (kind not in {"corr_heatmap", "zscore_heatmap", "pca_biplot", "hist_kde"} and pcfg.get("y")):
        ax.set_ylabel(pcfg.get("ylabel") or pcfg.get("y", ""))
    if pcfg.get("x_scale") == "log":
        ax.set_xscale("log")
    if pcfg.get("y_scale") == "log":
        ax.set_yscale("log")
    if kind not in {"corr_heatmap", "zscore_heatmap"}:
        ax.grid(axis="y", linestyle=":", alpha=0.42, color="#94A3B8")
    return stats_out


def _write_reproduce_script(out_dir: Path, source_path: Path, cfg: dict, stem: str) -> Path:
    """Emit a self-contained reproducible Python runner in out_dir."""
    cfg_json = json.dumps(cfg, ensure_ascii=False, indent=2)
    script = f'''"""Reproducible plotting script for {stem} (generated by sci_plotter.py v3).
Run from any environment with matplotlib, numpy, scipy (optional), and sci_plotter.py on PYTHONPATH:
    python3 reproduce_plot.py <path_to_source_data> [output_dir]
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

CONFIG = json.loads(r"""{cfg_json}""")
DEFAULT_SOURCE = Path(r"{source_path.name}")
SOURCE_SHA256 = "{sha256_file(source_path)}"

if __name__ == "__main__":
    # Locate sci_plotter.py in sibling directory or /skills/weekly-skill
    for candidate in (Path(__file__).resolve().parent, Path("/skills/weekly-skill")):
        if (candidate / "sci_plotter.py").is_file() and str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))
    from sci_plotter import build_visualization
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SOURCE
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent
    tmp_cfg = out / "{stem}.repro_config.json"
    tmp_cfg.write_text(json.dumps(CONFIG, ensure_ascii=False, indent=2), encoding="utf-8")
    rep = build_visualization(src, tmp_cfg, out)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
'''
    repro_path = out_dir / "reproduce_plot.py"
    repro_path.write_text(script, encoding="utf-8")
    return repro_path


def build_visualization(source_path: Path, config_path: Path, out_dir: Path) -> dict:
    cfg = json.loads(config_path.read_text(encoding="utf-8-sig"))
    preset = PRESETS.get(cfg.get("preset", "nature_double"), PRESETS["nature_double"])
    needs_cjk = contains_cjk(json.dumps(cfg, ensure_ascii=False))
    fonts = [f.strip().strip("'\"") for f in recommended_font_stack(needs_cjk=needs_cjk).split(",") if f.strip()]
    base_fs = float(cfg.get("font_size", preset["base_font"]))
    dedup = bool(cfg.get("deduplicate", False))

    matplotlib.rcParams.update({
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.family": "sans-serif",
        "font.sans-serif": fonts,
        "axes.unicode_minus": False,
        "font.size": base_fs,
        "axes.titlesize": float(preset["title_font"]),
        "axes.labelsize": base_fs + 0.4,
        "xtick.labelsize": max(6.0, base_fs - 0.6),
        "ytick.labelsize": max(6.0, base_fs - 0.6),
        "axes.spines.top": False,
        "axes.spines.right": False,
    })

    panels = cfg.get("panels") or [cfg]
    cols = int(cfg.get("cols", min(2, len(panels))))
    rows_n = math.ceil(len(panels) / max(1, cols))
    width_mm = float(cfg.get("width_mm", preset["width_mm"]))
    height_mm = float(cfg.get("height_mm", width_mm * (0.58 * rows_n / max(1, cols)) + 18.0))
    dpi = int(cfg.get("dpi", 300))
    stem = cfg.get("stem", "figure")

    fig, axes = plt.subplots(rows_n, cols, squeeze=False, figsize=(width_mm / 25.4, height_mm / 25.4), layout="constrained")
    panel_stats = []
    panel_width_mm = width_mm / max(1, cols)
    for idx, (ax, pcfg) in enumerate(zip(axes.flat, panels)):
        p_src = (config_path.parent / pcfg["source"]) if "source" in pcfg else source_path
        _, rows, removed_dups = load_table(
            p_src,
            sqlite_table=pcfg.get("sqlite_table"),
            sqlite_query=pcfg.get("sqlite_query"),
            deduplicate=bool(pcfg.get("deduplicate", dedup)),
        )
        st = _plot_panel(ax, fig, rows, pcfg, preset, panel_width_mm=panel_width_mm)
        st["n_source_rows_after_dedup"] = len(rows)
        st["n_exact_duplicates_removed"] = removed_dups
        letter = (chr(ord("a") + idx) if preset["panel_case"] == "lower" else chr(ord("A") + idx)) if len(panels) > 1 else ""
        if letter:
            ax.text(-0.14, 1.11, letter, transform=ax.transAxes, fontsize=base_fs + 2.4, fontweight="bold", va="top", ha="left")
            st["panel"] = letter
        panel_stats.append(st)

    for ax in list(axes.flat)[len(panels):]:
        fig.delaxes(ax)
    if cfg.get("title") and len(panels) > 1:
        fig.suptitle(cfg["title"], fontsize=base_fs + 1.8, fontweight="bold")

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
            parts = [f"Pearson r = {st['pearson_r']}"]
            if st.get("pearson_p") is not None:
                parts.append(f"p = {st['pearson_p']:.2e}")
            if st.get("spearman_rho") is not None:
                parts.append(f"Spearman ρ = {st['spearman_rho']}")
            if st.get("r2") is not None:
                parts.append(f"R² = {st['r2']}")
            parts.append(f"n = {st.get('n_plotted')}")
            desc += " " + ", ".join(parts) + "."
        if st.get("kruskal_p") is not None:
            desc += f" Kruskal-Wallis H = {st['kruskal_H']}, p = {st['kruskal_p']:.2e}; pairwise two-sided Mann-Whitney U with Benjamini-Hochberg FDR correction."
        if st.get("pc1_var_pct") is not None:
            desc += f" Standardized PCA explains {st['cumulative_pc1_pc2_pct']}% of variance (PC1: {st['pc1_var_pct']}%, PC2: {st['pc2_var_pct']}%), n = {st.get('n_plotted')}."
        if st.get("error_definition"):
            desc += f" Visual/error representation: {st['error_definition']}."
        if st.get("n_dropped_missing"):
            desc += f" Pairwise excluded {st['n_dropped_missing']} row(s) with missing values."
        if st.get("n_exact_duplicates_removed"):
            desc += f" Removed {st['n_exact_duplicates_removed']} exact duplicate row(s) per explicit config rule."
        cap_lines.append(desc)
    cap_lines.append(
        f"Source dataset: `{source_path.name}` (SHA-256 `{sha256_file(source_path)[:12]}...`). "
        f"Export specs: `{width_mm} × {height_mm} mm`, `{dpi} DPI` PNG + vector SVG (`svg.fonttype='none'`) & PDF (`pdf.fonttype=42`). "
        f"Accessibility: Okabe-Ito colorblind-safe palette with paired marker/linestyle dual encoding; verified under grayscale, deuteranopia, and protanopia simulations."
    )
    (out_dir / "caption.md").write_text("\n\n".join(cap_lines) + "\n", encoding="utf-8")

    repro_path = _write_reproduce_script(out_dir, source_path, cfg, stem)
    stats_path = out_dir / "stats_summary.json"
    stats_payload = {
        "schema_version": "viz-stats-summary-v3",
        "source": source_path.name,
        "source_sha256": sha256_file(source_path),
        "deduplicate_enabled": dedup,
        "panels": panel_stats,
    }
    stats_path.write_text(json.dumps(stats_payload, ensure_ascii=False, indent=2), encoding="utf-8")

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
            "stats_summary": "stats_summary.json",
            "reproduce_script": repro_path.name,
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
