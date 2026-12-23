"""Data & SQLite profiler for scientific data visualization:
- Profiles CSV/TSV/XLSX/SQLite tables (missingness, exact duplicates with row indices, IQR outliers, skewness, normality, multi-scale disparity).
- Optionally exports SQLite tables to clean CSVs, writes cleaning_log.json, and generates a structured chart_selection.md decision report (recommended charts + rejected anti-patterns).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sqlite3
from pathlib import Path
from statistics import mean, median, stdev

try:
    import openpyxl
except ImportError:
    openpyxl = None

try:
    from scipy import stats as sp_stats
except ImportError:
    sp_stats = None


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _try_float(val) -> float | None:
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


def _quantile(sorted_vals: list[float], q: float) -> float:
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    pos = (n - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def _skewness(vals: list[float]) -> float:
    n = len(vals)
    if n < 3:
        return 0.0
    m = mean(vals)
    s = stdev(vals)
    if s <= 1e-12:
        return 0.0
    m3 = sum(((x - m) / s) ** 3 for x in vals) / n
    return round(float(m3), 4)


def profile_rows(headers: list[str], rows: list[list], name: str) -> dict:
    n_rows = len(rows)
    seen: dict[tuple[str, ...], int] = {}
    dup_indices: list[int] = []
    for idx, r in enumerate(rows, start=1):
        key = tuple("" if v is None else str(v).strip() for v in r[:len(headers)])
        if key in seen:
            dup_indices.append(idx)
        else:
            seen[key] = idx

    cols_info = []
    numeric_cols = []
    continuous_spans: dict[str, float] = {}
    cat_cols = []
    group_candidates = []
    skewed_cols = []
    high_cardinality_cats = []

    for ci, h in enumerate(headers):
        raw_vals = [r[ci] if ci < len(r) else None for r in rows]
        missing = 0
        nums: list[float] = []
        non_empty: list[str] = []
        bad_tokens: list[str] = []
        for v in raw_vals:
            s = "" if v is None else str(v).strip()
            if not s or s.lower() in {"na", "nan", "null", "none", "n/a"}:
                missing += 1
                continue
            non_empty.append(s)
            fv = _try_float(s)
            if fv is not None:
                nums.append(fv)
            else:
                if len(bad_tokens) < 5 and s not in bad_tokens:
                    bad_tokens.append(s)

        col_entry: dict = {
            "name": h,
            "missing": missing,
            "missing_pct": round(100.0 * missing / max(1, n_rows), 2),
            "unique": len(set(non_empty)),
        }
        if non_empty and len(nums) >= 0.85 * len(non_empty):
            snums = sorted(nums)
            q1, q3 = _quantile(snums, 0.25), _quantile(snums, 0.75)
            iqr = q3 - q1
            outliers = sum(1 for x in snums if iqr > 0 and (x < q1 - 1.5 * iqr or x > q3 + 1.5 * iqr))
            zero_cnt = sum(1 for x in snums if abs(x) < 1e-12)
            skew = _skewness(snums)
            shapiro_p = None
            if sp_stats is not None and 3 <= len(snums) <= 5000 and (snums[-1] - snums[0]) > 1e-12:
                try:
                    _, sp_p = sp_stats.shapiro(snums)
                    shapiro_p = float(sp_p)
                except Exception:
                    shapiro_p = None
            is_non_normal = (shapiro_p is not None and shapiro_p < 0.05) or abs(skew) >= 1.0
            is_group_id = (2 <= col_entry["unique"] <= 10) and all(float(x).is_integer() for x in snums[:300])
            col_entry.update({
                "dtype": "numeric",
                "n_valid": len(snums),
                "min": round(snums[0], 6),
                "q1": round(q1, 6),
                "median": round(median(snums), 6),
                "mean": round(mean(snums), 6),
                "sd": round(stdev(snums), 6) if len(snums) >= 2 else 0.0,
                "iqr": round(iqr, 6),
                "q3": round(q3, 6),
                "max": round(snums[-1], 6),
                "skewness": skew,
                "zero_pct": round(100.0 * zero_cnt / max(1, len(snums)), 2),
                "shapiro_p": round(shapiro_p, 6) if shapiro_p is not None else None,
                "normality_hint": "non-normal (prefer median/IQR & non-parametric tests)" if is_non_normal else "approximately normal",
                "iqr_outliers": outliers,
                "non_numeric_tokens": len(non_empty) - len(nums),
                "sample_non_numeric_tokens": bad_tokens if (len(non_empty) - len(nums)) > 0 else [],
            })
            if is_group_id:
                col_entry["possible_group_id"] = True
                group_candidates.append(h)
            else:
                span = snums[-1] - snums[0]
                if span > 1e-9:
                    continuous_spans[h] = span
                if abs(skew) >= 1.0 or outliers > 0:
                    skewed_cols.append(h)
            numeric_cols.append(h)
        else:
            freq: dict[str, int] = {}
            for s in non_empty:
                freq[s] = freq.get(s, 0) + 1
            top_vals = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
            col_entry.update({
                "dtype": "categorical",
                "n_valid": len(non_empty),
                "top_values": [{"value": k, "count": v} for k, v in top_vals],
            })
            cat_cols.append(h)
            if 2 <= col_entry["unique"] <= 8:
                group_candidates.append(h)
            elif col_entry["unique"] > 8:
                high_cardinality_cats.append(h)
        cols_info.append(col_entry)

    scale_ratio = 1.0
    scale_disparity_flag = False
    if len(continuous_spans) >= 2:
        spans = list(continuous_spans.values())
        scale_ratio = round(max(spans) / max(1e-9, min(spans)), 2)
        scale_disparity_flag = scale_ratio >= 20.0

    recs = []
    rejected = [
        {"chart": "Pie / Donut chart", "why_rejected": "Human visual perception judges angles and areas poorly compared with aligned positions/lengths; hides exact distributions and sample sizes."},
        {"chart": "Dynamite bar chart (bar + error bar only)", "why_rejected": "Conceals skewness, zero-inflation, bimodality, and outliers; violates transparency when raw points or box/violin summaries can be shown."},
        {"chart": "Rainbow / Jet colormap", "why_rejected": "Not perceptually uniform, introduces false boundaries, and breaks under grayscale printing and red-green color vision deficiency."},
    ]

    if group_candidates and len(numeric_cols) >= 1:
        recs.append({
            "chart": "box_strip / violin_strip",
            "goal": "Grouped numeric comparison",
            "encoding": f"x = group ({group_candidates[0]}), y = numeric outcome, color + marker shape = group (Okabe-Ito dual encoding), jittered raw observations + group n + Kruskal-Wallis & BH-FDR pairwise Mann-Whitney",
            "why": "Preserves median, IQR, outliers, and individual data points simultaneously; valid under non-normality.",
        })
    if len(numeric_cols) >= 2:
        recs.append({
            "chart": "scatter (OLS + 95% CI + r/rho)",
            "goal": "Bivariate continuous relationship",
            "encoding": "x/y position = continuous variables, optional hue + marker = group, dashed OLS fit + shaded 95% CI ribbon + Pearson r & Spearman rho",
            "why": "Position along common axes is the highest-accuracy visual channel for trends, nonlinearity, and leverage points.",
        })
    if skewed_cols or len(numeric_cols) >= 1:
        recs.append({
            "chart": "hist_kde",
            "goal": "Distribution & statistical assumption check",
            "encoding": "x = value, y = density, histogram bars + Gaussian KDE curve + solid median & dashed mean reference lines + skewness/Shapiro-Wilk annotation",
            "why": "Directly exposes skewness, zero-inflation, and multimodality to justify non-parametric vs parametric tests or log transforms.",
        })
    if len(numeric_cols) >= 4:
        recs.append({
            "chart": "corr_heatmap",
            "goal": "Multivariate pairwise association overview",
            "encoding": "Diverging RdBu_r colormap centered strictly at 0.0 ([-1, 1]) with numeric annotations and automatic high-contrast text",
            "why": "Summarizes collinearity and feature-target correlations symmetrically without saturating one tail.",
        })
        recs.append({
            "chart": "pca_biplot",
            "goal": "High-dimensional multivariate structure & clustering",
            "encoding": "Z-score standardized PC1 vs PC2 (% variance on axes), Okabe-Ito color + distinct marker shapes, group 95% ellipses, top feature loading vectors",
            "why": "Projects 4+ correlated features onto orthogonal variance axes while explicitly showing which raw variables drive separation.",
        })
    if scale_disparity_flag:
        recs.append({
            "chart": "zscore_heatmap",
            "goal": "Cross-feature comparison across incompatible units/scales",
            "encoding": "Feature-wise Z-score standardization (mean=0, SD=1) on symmetric diverging scale centered at 0",
            "why": f"Detected {scale_ratio}x range disparity across continuous features; standardization prevents large-magnitude variables from visually crushing small-unit variables.",
        })
        rejected.append({
            "chart": "Unstandardized multi-feature shared-axis plot / arbitrary dual-axis overlay",
            "why_rejected": f"Continuous feature spans differ by {scale_ratio}x; plotting raw values on one axis flattens small-scale variables and arbitrary dual axes can fabricate crossings.",
        })
    if high_cardinality_cats:
        rejected.append({
            "chart": "Single-panel plot with >8 color-coded categories",
            "why_rejected": f"Columns {high_cardinality_cats} exceed 8 distinct categories; use small-multiples faceting or Top-K + Other aggregation to preserve colorblind/grayscale readability.",
        })

    return {
        "table_name": name,
        "row_count": n_rows,
        "col_count": len(headers),
        "exact_duplicate_rows": len(dup_indices),
        "duplicate_row_indices_1based_sample": dup_indices[:25],
        "group_candidates": group_candidates,
        "numeric_columns": numeric_cols,
        "categorical_columns": cat_cols,
        "scale_ratio_max_over_min": scale_ratio,
        "multi_order_scale_disparity": scale_disparity_flag,
        "skewed_or_outlier_columns": skewed_cols,
        "columns": cols_info,
        "recommended_charts": recs,
        "rejected_charts": rejected,
    }


def inspect_sqlite(path: Path, export_dir: Path | None = None) -> dict:
    rep: dict = {"type": "sqlite", "file": path.name, "sha256": sha256_file(path), "tables": []}
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        cur = conn.cursor()
        tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()]
        for tbl in tables:
            schema_row = cur.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (tbl,)).fetchone()
            cur.execute(f'SELECT * FROM "{tbl}"')
            headers = [d[0] for d in cur.description]
            rows = cur.fetchall()
            prof = profile_rows(headers, rows, tbl)
            prof["create_sql"] = schema_row[0] if schema_row else ""
            if export_dir is not None:
                export_dir.mkdir(parents=True, exist_ok=True)
                out_csv = export_dir / f"{path.stem}__{tbl}.csv"
                with out_csv.open("w", encoding="utf-8", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(headers)
                    w.writerows(rows)
                prof["exported_csv"] = str(out_csv)
            rep["tables"].append(prof)
    finally:
        conn.close()
    return rep


def inspect_csv(path: Path) -> dict:
    delim = "\t" if path.suffix.lower() == ".tsv" else ","
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=delim))
    headers = rows[0] if rows else []
    body = rows[1:] if len(rows) > 1 else []
    prof = profile_rows(headers, body, path.name)
    prof.update({"type": path.suffix.lstrip("."), "file": path.name, "sha256": sha256_file(path)})
    return prof


def inspect_xlsx(path: Path) -> dict:
    if openpyxl is None:
        return {"type": "xlsx", "file": path.name, "error": "openpyxl not installed"}
    wb_f = openpyxl.load_workbook(path, data_only=False)
    wb_v = openpyxl.load_workbook(path, data_only=True)
    sheets = []
    for name in wb_f.sheetnames:
        sf, sv = wb_f[name], wb_v[name]
        uncached = []
        rows = []
        for r_idx, (rf, rv) in enumerate(zip(sf.iter_rows(values_only=True), sv.iter_rows(values_only=True)), start=1):
            for c_idx, (vf, vv) in enumerate(zip(rf, rv), start=1):
                if isinstance(vf, str) and vf.startswith("=") and vv is None:
                    uncached.append(f"R{r_idx}C{c_idx}:{vf}")
            rows.append(list(rv))
        headers = [str(x) if x is not None else f"col_{i}" for i, x in enumerate(rows[0])] if rows else []
        prof = profile_rows(headers, rows[1:] if len(rows) > 1 else [], name)
        prof["uncached_formulas"] = uncached[:20]
        sheets.append(prof)
    return {"type": "xlsx", "file": path.name, "sha256": sha256_file(path), "sheets": sheets}


def _iter_tables(profile_obj: dict) -> list[tuple[str, str, dict]]:
    out = []
    files = profile_obj.get("files") if "files" in profile_obj else [profile_obj]
    for item in files:
        fname = item.get("relative_path") or item.get("file") or "unknown"
        fsha = item.get("sha256", "")
        if "tables" in item:
            for t in item["tables"]:
                out.append((f"{fname}::{t['table_name']}", fsha, t))
        elif "sheets" in item:
            for s in item["sheets"]:
                out.append((f"{fname}::{s['table_name']}", fsha, s))
        elif "columns" in item:
            out.append((fname, fsha, item))
    return out


def build_cleaning_log(profile_obj: dict) -> dict:
    tables = []
    for label, fsha, t in _iter_tables(profile_obj):
        missing_cols = {c["name"]: {"missing": c["missing"], "missing_pct": c["missing_pct"]} for c in t["columns"] if c["missing"] > 0}
        outlier_cols = {c["name"]: {"iqr_outliers": c["iqr_outliers"], "skewness": c.get("skewness"), "zero_pct": c.get("zero_pct")} for c in t["columns"] if c.get("iqr_outliers", 0) > 0}
        non_num_cols = {c["name"]: {"count": c["non_numeric_tokens"], "samples": c.get("sample_non_numeric_tokens", [])} for c in t["columns"] if c.get("non_numeric_tokens", 0) > 0}
        tables.append({
            "source": label,
            "source_sha256": fsha,
            "raw_row_count": t["row_count"],
            "column_count": t["col_count"],
            "exact_duplicate_rows": t["exact_duplicate_rows"],
            "duplicate_row_indices_1based_sample": t.get("duplicate_row_indices_1based_sample", []),
            "missing_value_columns": missing_cols,
            "iqr_outlier_columns": outlier_cols,
            "non_numeric_token_columns": non_num_cols,
            "uncached_formulas": t.get("uncached_formulas", []),
            "scale_ratio_max_over_min": t.get("scale_ratio_max_over_min", 1.0),
            "cleaning_policy": {
                "raw_source_immutable": True,
                "missing_values": "Pairwise exclusion per analytical panel with exact excluded count reported in stats_summary.json and caption.md; never imputed silently.",
                "exact_duplicates": "Flagged with exact count and row indices; retained by default unless task/domain rule explicitly requires deduplication (sensitivity noted).",
                "iqr_outliers": "Flagged via Tukey 1.5*IQR fence and retained in plots/robust non-parametric tests (Spearman/Kruskal-Wallis) unless proven recording error.",
            },
        })
    return {"schema_version": "viz-cleaning-log-v3", "tables": tables}


def render_chart_selection_md(profile_obj: dict) -> str:
    lines = ["# Chart Selection & Encoding Decision Report", ""]
    tables = _iter_tables(profile_obj)
    if not tables:
        lines.append("No tabular datasets detected in target path.")
        return "\n".join(lines) + "\n"

    for label, fsha, t in tables:
        lines.append(f"## Dataset: `{label}`")
        lines.append(f"- **Rows × Columns**: {t['row_count']} × {t['col_count']} | **Exact duplicates**: {t['exact_duplicate_rows']} | **Source SHA-256**: `{fsha[:12]}...`")
        lines.append(f"- **Group candidates**: `{', '.join(t.get('group_candidates', [])) or 'None'}` | **Scale ratio (max/min span)**: `{t.get('scale_ratio_max_over_min', 1.0)}x`" + (" (**HIGH — standardize before joint comparison**)" if t.get("multi_order_scale_disparity") else ""))
        lines.append("")
        lines.append("### 1. Column Quality & Statistical Assumption Audit")
        lines.append("| Column | Type | Valid (Missing%) | Median / Mean (SD) | Skewness | IQR Outliers | Assumption Hint |")
        lines.append("|---|---|---|---|---|---|---|")
        for c in t["columns"]:
            if c["dtype"] == "numeric":
                lines.append(f"| `{c['name']}` | numeric | {c['n_valid']} ({c['missing_pct']}%) | {c['median']} / {c['mean']} ({c['sd']}) | {c.get('skewness', 0)} | {c.get('iqr_outliers', 0)} | {c.get('normality_hint', '')} |")
            else:
                top_s = ", ".join(f"{tv['value']}({tv['count']})" for tv in c.get("top_values", [])[:4])
                lines.append(f"| `{c['name']}` | categorical ({c['unique']} levels) | {c['n_valid']} ({c['missing_pct']}%) | {top_s} | — | — | discrete grouping |")
        lines.append("")
        lines.append("### 2. Recommended Chart Types & Visual Encodings")
        lines.append("| Chart Type | Analytical Goal | Visual Encoding Mapping | Rationale |")
        lines.append("|---|---|---|---|")
        for r in t.get("recommended_charts", []):
            lines.append(f"| `{r['chart']}` | {r['goal']} | {r['encoding']} | {r['why']} |")
        lines.append("")
        lines.append("### 3. Explicitly Rejected Chart Types (Anti-Patterns Avoided)")
        lines.append("| Rejected Chart | Why Not Recommended |")
        lines.append("|---|---|")
        for r in t.get("rejected_charts", []):
            lines.append(f"| {r['chart']} | {r['why_rejected']} |")
        lines.append("")
    return "\n".join(lines) + "\n"


def inspect_directory(input_dir: Path, export_dir: Path | None = None) -> dict:
    inventory: dict = {"input_root": str(input_dir), "files": []}
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(input_dir)).replace("\\", "/")
        ext = p.suffix.lower()
        try:
            if ext in {".sqlite", ".db", ".sqlite3"}:
                item = inspect_sqlite(p, export_dir=export_dir)
            elif ext in {".csv", ".tsv"}:
                item = inspect_csv(p)
            elif ext in {".xlsx", ".xlsm"}:
                item = inspect_xlsx(p)
            elif ext in {".txt", ".md", ".json", ".yaml", ".yml"}:
                txt = p.read_text(encoding="utf-8-sig", errors="replace")
                item = {"type": ext.lstrip("."), "file": p.name, "sha256": sha256_file(p), "chars": len(txt), "preview": txt[:1200]}
            else:
                item = {"type": ext.lstrip(".") or "binary", "file": p.name, "size_bytes": p.stat().st_size}
            item["relative_path"] = rel
        except Exception as exc:
            item = {"relative_path": rel, "error": str(exc)}
        inventory["files"].append(item)
    return inventory


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target", type=Path, help="Input directory or single data/SQLite file")
    ap.add_argument("--export-csv", type=Path, help="Export SQLite tables to clean CSV files here")
    ap.add_argument("--out", type=Path, help="Write JSON profile to path")
    ap.add_argument("--cleaning-log", type=Path, help="Write structured cleaning_log.json")
    ap.add_argument("--chart-selection", type=Path, help="Write structured chart_selection.md decision report")
    args = ap.parse_args()
    if args.target.is_dir():
        res = inspect_directory(args.target, export_dir=args.export_csv)
    elif args.target.suffix.lower() in {".sqlite", ".db", ".sqlite3"}:
        res = inspect_sqlite(args.target, export_dir=args.export_csv)
    elif args.target.suffix.lower() in {".csv", ".tsv"}:
        res = inspect_csv(args.target)
    elif args.target.suffix.lower() in {".xlsx", ".xlsm"}:
        res = inspect_xlsx(args.target)
    else:
        res = {"file": str(args.target), "size_bytes": args.target.stat().st_size}

    out_txt = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(out_txt, encoding="utf-8")
    if args.cleaning_log:
        args.cleaning_log.parent.mkdir(parents=True, exist_ok=True)
        args.cleaning_log.write_text(json.dumps(build_cleaning_log(res), ensure_ascii=False, indent=2), encoding="utf-8")
    if args.chart_selection:
        args.chart_selection.parent.mkdir(parents=True, exist_ok=True)
        args.chart_selection.write_text(render_chart_selection_md(res), encoding="utf-8")
    print(out_txt)


if __name__ == "__main__":
    main()
