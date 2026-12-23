"""Data & SQLite profiler for scientific data visualization: schema, nulls, duplicates, IQR outliers, distributions, and chart recommendations."""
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


def profile_rows(headers: list[str], rows: list[list], name: str) -> dict:
    n_rows = len(rows)
    seen = set()
    dup_count = 0
    for r in rows:
        key = tuple("" if v is None else str(v).strip() for v in r[:len(headers)])
        if key in seen:
            dup_count += 1
        else:
            seen.add(key)

    cols_info = []
    numeric_cols = []
    cat_cols = []
    for ci, h in enumerate(headers):
        raw_vals = [r[ci] if ci < len(r) else None for r in rows]
        missing = 0
        nums: list[float] = []
        non_empty: list[str] = []
        for v in raw_vals:
            s = "" if v is None else str(v).strip()
            if not s or s.lower() in {"na", "nan", "null", "none", "n/a"}:
                missing += 1
                continue
            non_empty.append(s)
            fv = _try_float(s)
            if fv is not None:
                nums.append(fv)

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
            col_entry.update({
                "dtype": "numeric",
                "n_valid": len(snums),
                "min": round(snums[0], 6),
                "q1": round(q1, 6),
                "median": round(median(snums), 6),
                "mean": round(mean(snums), 6),
                "sd": round(stdev(snums), 6) if len(snums) >= 2 else 0.0,
                "q3": round(q3, 6),
                "max": round(snums[-1], 6),
                "iqr_outliers": outliers,
                "non_numeric_tokens": len(non_empty) - len(nums),
            })
            if col_entry["unique"] <= 10 and all(float(x).is_integer() for x in snums[:200]):
                col_entry["possible_group_id"] = True
            numeric_cols.append(h)
        else:
            freq: dict[str, int] = {}
            for s in non_empty:
                freq[s] = freq.get(s, 0) + 1
            top_vals = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
            col_entry.update({
                "dtype": "categorical",
                "n_valid": len(non_empty),
                "top_values": [{"value": k, "count": v} for k, v in top_vals],
            })
            cat_cols.append(h)
        cols_info.append(col_entry)

    recs = []
    if len(numeric_cols) >= 2:
        recs.append({"chart": "scatter_regression", "why": "2+ continuous numeric variables: inspect relationship, slope, r/rho, and outliers", "avoid": "bar chart or pie chart (loses continuous bivariate structure)"})
    if len(numeric_cols) >= 4:
        recs.append({"chart": "corr_heatmap", "why": "4+ numeric features: symmetric diverging correlation matrix with exact zero midpoint", "avoid": "unstructured rainbow palette or unsorted table dump"})
    if (cat_cols or any(c.get("possible_group_id") for c in cols_info)) and numeric_cols:
        recs.append({"chart": "box_strip", "why": "Grouped numeric comparison: shows median, IQR, outliers AND individual observations with group n & test p/FDR", "avoid": "dynamite bar chart hiding distribution skewness or pie chart"})

    return {
        "table_name": name,
        "row_count": n_rows,
        "col_count": len(headers),
        "exact_duplicate_rows": dup_count,
        "columns": cols_info,
        "recommended_charts": recs,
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
    print(out_txt)


if __name__ == "__main__":
    main()
