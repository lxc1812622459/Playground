---
name: source-value-chart-studio
description: "Publication-grade scientific data chart generation and source-preserving editing Skill: 7 chart types (bar, barh, line with error bars/CI ribbons, scatter, box, violin, heatmap), journal presets (Nature/Science/Cell/IEEE), CJK font discovery, uncached Excel formula guard, exact row-to-SVG bidirectional provenance auditing, surgical SVG editing with visual diff, and output_contract verification."
---

# Scientific Data Chart Generation & Editing Studio

This Skill guides the agent from primary tabular data (`CSV`/`TSV`/`XLSX`) or supplied vector artwork (`SVG`) to **publication-ready, fully editable SVG figures (`svg.fonttype = 'none'`)**, **exact-dimension PDF & 300 DPI PNG exports**, **row-to-SVG bidirectional provenance manifests**, and a **contract-compliant `/app/output/result.json`**.

All helper scripts live in `/skills/weekly-skill` (`$S`).

---

## 5-Phase Execution Protocol (64-Turn / 900s Budget Discipline)

### Phase 1 — Contract & Primary Data Inspection (Turns 1–4)
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml`.
2. Inspect ALL supplied tables, PDFs, and existing SVGs in one step (flags uncached Excel formulas before you ever touch plotting!):
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/font_utils.py" --cjk
   ```
3. Write an **Acceptance Checklist** in `/app/work/checklist.md`: exact `case_id`, `output_contract` fields/paths, target chart type(s), exact sheet/header/columns/units, uncertainty definition (`SD`/`SE`/`95% CI`/`IQR`), sample size (`n`), journal style/width (`mm`) & `dpi`, requested edits vs preserved properties.

### Phase 2 — Data Fidelity & Chart Design Verification (Turns 5–8)
- **Strict Data Fidelity**:
  - Verify exact column names, units, axis scales (`linear` vs `log`), category/series ordering, and error-bar semantics (`error` symmetric OR `error_fields` + `error_mode: "bounds" | "magnitudes"`).
  - **NEVER plot an uncached Excel formula (`None` cached value) as `0`**—`chart_engine.py` explicitly raises an error naming the sheet/cell so you recalculate or verify from primary text.
  - **NEVER truncate a bar-chart zero baseline** or clip error bars with bad `ylim` (`chart_engine.py` rejects baseline truncation and error-bar clipping automatically).
  - Preserve scientific entity spellings accurately (gene italics, protein upright, exact species/compound/unit notation like `μM`, `°C`, `mL/min`).
- **Journal Style Presets**:
  - Choose `style_preset`: `"nature"` (183 mm, lowercase bold panel letters `a, b, c`), `"nature_single"` (89 mm), `"science"` (175 mm), `"cell"` (174 mm), `"ieee"` (180 mm), or `"presentation"` (220 mm).
  - Colorblind-safe Okabe-Ito palette + dual encoding (hatches on bars, distinct markers + line styles on lines/scatter) + automatic CJK+Latin font chain so Chinese labels & minus signs (`−`) never turn into tofu boxes!

### Phase 3 — Generate Editable Multi-Panel Charts OR Surgically Edit Supplied SVG (Turns 9–18)
**Save real working SVG + PDF + PNG deliverables under `/app/output` early (by ~Turn 16)**, then inspect and polish.

- **Path A — Generate from CSV/TSV/XLSX (`chart_engine.py`)**:
  ```sh
  python3 "$S/chart_engine.py" /input/<data.csv> /app/work/chart_config.json /app/output
  ```
  - Supports **7 chart types**: `bar`, `barh`, `line` (with error bars OR `shaded_error: true` CI ribbon), `scatter`, `box` (boxplot + jittered raw data points), `violin`, and `heatmap` (annotated matrix + colorbar + units).
  - Supports **1–12 multi-panel figures** (`panels: [...]`, `columns: N`, per-panel `table` path), significance brackets (`annotations: [{"type": "bracket", "x1": ..., "x2": ..., "y": ..., "label": "***"}]`), `transparent: true`, exact `width_mm` & `dpi`.
  - Assigns deterministic SVG `id` (`row-<line>`, `a-row-<line>`, `row-<line>-error-1`) to every data mark and error bar, writing `<stem>-sources.json` for 1:1 bidirectional auditing!
- **Path B — Surgical Source-Preserving Edit of Supplied SVG (`svg_editor.py`)**:
  1. Inspect all IDs, `<text>`/`<tspan>`, styles, and layers:
     ```sh
     python3 "$S/svg_editor.py" inspect /input/<source.svg>
     ```
  2. Patch ONLY requested style/label/data edits while verifying untouched anchor IDs (`preserve_ids`):
     ```sh
     python3 "$S/svg_editor.py" patch /input/<source.svg> /app/work/edit_spec.json /app/output/<edited.svg>
     ```
     (Pass `--allow-geometry` only for explicit data/position corrections; update matching legend entries whenever a series color/style changes!)
  3. Re-export PDF + PNG from the edited SVG (`render_export.py`) and inspect the pixel diff strip (`svg_editor.py diff before.png after.png diff.png`).
- **Path C — Specialized Custom Plots (e.g., Kaplan-Meier, Volcano, Dual-Axis, Polar)**:
  Write a clean Matplotlib script with `rcParams["svg.fonttype"] = "none"`, `pdf.fonttype = 42`, `axes.unicode_minus = False`, installed CJK+Latin font chain from `font_utils.py`, and explicit `set_gid("row-<line>")` on data marks, exporting SVG/PDF/PNG from the same figure.

### Phase 4 — Bidirectional Data-to-SVG Audit & Visual QA Loop (Turns 19–26)
1. Independently re-verify every plotted mark, error bar, source hash, editable `<text>` node, PDF physical size, required label, and PNG render against the raw table:
   ```sh
   python3 "$S/chart_qa.py" /app/output/chart-sources.json /input /app/output/chart.svg --width-mm 183 --dpi 300 --label "<Axis Unit>" --label "<Key Group>"
   ```
2. **Inspect the actual rendered PNG** (and `diff.png` for edits) at target print size: verify no overlapping tick labels, no legend colliding with bars/curves, crisp Chinese/Greek glyphs, clear error-bar footnote, and accurate panel alignment. Repair and re-verify as needed.

### Phase 5 — Provenance Audit & `result.json` Contract Lock (Turns 27–32)
1. Write `/app/output/result.json` using the **exact original field names, types, paths, and `case_id`** from `/input/case.json`, recording dataset SHA-256, field mapping, edit log, export specs, and honest uncertainties.
2. Validate contract & files:
   ```sh
   python3 "$S/provenance_audit.py" contract /input/case.json /app/output/result.json <chart.svg> <chart.pdf> <chart.png>
   ```

---

## Exception & Edge-Case Handling

- **Uncached Excel formula (`None` value with `=...` formula)**: `chart_engine.py` refuses to plot `0` and pinpoints the exact cell; confirm from primary text/PDF or recalculate explicitly.
- **Missing column / NaN / non-numeric cell**: Identified by exact row number & field name; never silently drop rows without explicit disclosure in `uncertainties`.
- **Long x-axis category names**: Switch to `kind: "barh"` or set `x_rotation: 30` and verify PNG spacing.
- **Chinese / Greek / minus sign rendering**: Automatic font chain from `font_utils.py` + `axes.unicode_minus = False`; verify PDF font list & PNG visually.
- **Export failure**: Preserve valid editable SVG, cascade via `render_export.py` (`inkscape → rsvg-convert → cairosvg → pymupdf`), and report exact partial status honestly.

---

## Minimal Self-Test

Dependencies: Python 3.10+, `matplotlib`, `PyMuPDF`, `lxml`, `Pillow` (optional: `openpyxl`).
```sh
python3 "$S/self_test.py" /app/work/selftest_chart
```
See `SUBMISSION.md` for full design rationale and synthetic test coverage.

## 本版核对方法

运行 chart_qa.py 时同时核对源行号、横轴、分组、样本量和误差区间长度。若出现未匹配的 row 图元，应检查绘图与来源清单中是否残留旧数据。对照测试分别更换横轴和系列名、添加多余来源记录，三种错误均被识别。

以上对照采用本地合成数据，正式评测由平台独立完成。
