# 科研数据可视化 (`challenge-9562cc8d`)

End-to-end scientific data visualization Skill supporting CSV, TSV, XLSX, and SQLite databases:
- Automated data quality, duplicate-index, outlier, skewness/normality, and multi-scale disparity profiling (`data_profiler.py` -> `data_profile.json`, `cleaning_log.json`, `chart_selection.md`).
- Publication-grade multi-panel plotting (`sci_plotter.py`: `box_strip`, `violin_strip`, `bar_ci`, `scatter` with OLS 95% CI, `hist_kde`, `pca_biplot`, `corr_heatmap`, `zscore_heatmap`, `line_ci`) with Okabe–Ito colorblind-safe dual encoding, standalone `caption.md`, `stats_summary.json`, and executable `reproduce_plot.py`.
- Full publication QA (`viz_deliver.py`): `*_grayscale.png`, 2×2 `*_accessibility_sheet.png` (Original | Grayscale | Deuteranopia | Protanopia), `*_single_col_89mm.png`, PDF font-size & 89 mm scaled legibility audit, SVG live-text/zero-raster check, `render_review.py` geometry check, and source-to-figure consistency audit (`viz_audit.json`).
- Self-contained compatible synthetic example in `examples/`.

## Quick Verification

```bash
python -B self_test.py /tmp/selftest_viz
```
