# 科研数据可视化 (`challenge-9562cc8d`)

Source-grounded scientific data visualization Skill: data/schema inspection, publication-grade multi-panel SVG/PDF/300 DPI PNG generation, error bars & confidence bands, piecewise diverging heatmaps, and automated QA.

## Quick Verification

```bash
python -B deliver_figure.py config examples/multipanel_config.json /tmp/chart.svg --table examples/bar_data.csv
python -B self_test.py /tmp/selftest_vis
```
