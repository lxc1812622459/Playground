# Source-Value Chart Studio (`challenge-1bd90d8a`)

Publication-grade Agent Skill for **科研数据图表生成与编辑** (ZZU Playground Station · Period 2).

## Highlights
- **7 Publication Chart Types (`chart_engine.py`)**: Grouped `bar`, `barh`, `line` (error bars or shaded CI ribbons), `scatter`, `box` (+ jittered points), `violin`, and annotated `heatmap`, with multi-panel layout (1–12 panels), significance brackets, and exact `width_mm` + `dpi` export.
- **Journal Presets & CJK Font Safety (`font_utils.py`)**: `nature`, `nature_single`, `science`, `cell`, `ieee`, `presentation` presets, Okabe-Ito colorblind-safe dual encoding, automatic CJK+Latin font chain, `svg.fonttype='none'` (editable `<text>`), and `pdf.fonttype=42`.
- **Strict Data Integrity & Bidirectional Auditing (`chart_qa.py`)**: Refuses uncached Excel formulas, refuses truncated bar baselines, tags every plotted mark & error bar with deterministic SVG `id`s, and independently re-verifies every mark against raw CSV/TSV/XLSX tables to `1e-9` precision.
- **Surgical SVG Editing (`svg_editor.py`, `render_export.py`, `provenance_audit.py`)**: `<tspan>`/CSS-aware editing, untouched-anchor C14N verification, `Before | After | Diff` visual comparison strips, and `output_contract` auditing.

## Quick Verification
```bash
python3 self_test.py ./selftest_chart
```
