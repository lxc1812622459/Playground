# Minimal Invocation Example (SYNTHETIC EXAMPLE — NOT A FORMAL CASE)

This folder provides a purely synthetic 36-row material-property dataset (`sample_materials.csv`, including 1 missing value and 1 exact duplicate row, plus multi-scale columns spanning 2.1–642.8) to demonstrate the full Skill workflow.

## 1. Profile Data + Generate Cleaning Log & Chart Selection Rationale

```sh
python3 ../data_profiler.py sample_materials.csv \
  --out /tmp/example_viz/data_profile.json \
  --cleaning-log /tmp/example_viz/cleaning_log.json \
  --chart-selection /tmp/example_viz/chart_selection.md
```

## 2. Generate Multi-Panel Publication Figure + Accessibility & Consistency Audit

```sh
python3 ../viz_deliver.py config sample_materials.csv viz_config_example.json /tmp/example_viz/output \
  --label "Compressive Strength (MPa)" --label "Porosity (%)"
```

## 3. Illustrative Outputs Produced (Example Only)

- `example_materials_fig.svg` (editable vector with live `<text>` nodes, `svg.fonttype='none'`)
- `example_materials_fig.pdf` (183 × 136 mm publication PDF, `pdf.fonttype=42`, verified by `render_review.py`)
- `example_materials_fig.png` (300 DPI raster figure)
- `example_materials_fig_accessibility_sheet.png` (2×2 Original | Grayscale | Deuteranopia | Protanopia check)
- `example_materials_fig_single_col_89mm.png` (89 mm single-column legibility preview)
- `caption.md` (standalone figure caption with `n`, test statistics, error definitions, and source SHA-256)
- `stats_summary.json` (full numerical & statistical audit table)
- `reproduce_plot.py` (executable script reproducing the figure verbatim)
- `viz_audit.json` (font sizes, DPI, geometry review, and source-to-figure consistency report)
