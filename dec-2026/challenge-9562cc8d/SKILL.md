---
name: scientific-data-visualization-studio
description: "Execute 科研数据可视化 work orders from raw CSV/TSV/XLSX/SQLite datasets: automated data-quality/outlier/skewness/scale profiling, cleaning_log.json, chart_selection.md (chosen + rejected rationale), colorblind/grayscale/89mm-legibility verified multi-panel SVG/PDF/300 DPI PNG figures, stats_summary.json, standalone caption.md, reproducible Python script, and source-to-figure consistency + contract preflight."
---

# 科研数据可视化（数据剖析 → 图型决策 → 出版级出图 → 色盲/一致性核验）

## 1. 先读数据字典、SQLite/表格与工作单（前 4 轮）

1. 读取 `/input/case.json`、`/input/task.md` 和 `environment/resources.yaml`，确认真实 `case_id`、输出要求、目标栏宽（单栏 `89 mm` / 双栏 `175–183 mm`）、分辨率（≥300 DPI）、语言与 `output_contract` 字段。
2. 一键剖析 `/input` 全部数据（原生支持 `.sqlite`/`.db` 导出 CSV、`.csv`/`.tsv`/`.xlsx` 未缓存公式检测、缺失率、完全重复行及行号、IQR 异常值、偏度/Shapiro 正态性、跨特征量纲倍数检测），并自动产出**清洗规则日志**和**图型选择决策报告**：
   ```sh
   S=/skills/weekly-skill
   python3 "$S/data_profiler.py" /input --export-csv /app/work/tables --out /app/work/data_profile.json --cleaning-log /app/output/cleaning_log.json --chart-selection /app/output/chart_selection.md
   python3 "$S/font_utils.py" --cjk
   ```

## 2. 数据口径、图型选型与编码规范（直击全部评分项）

- **数据口径零静默篡改**：审阅 `cleaning_log.json`，明确记录缺失值、重复记录与异常值的精确数量和处置规则（留存并标注，或按任务明确规则剔除并报告敏感性），绝不静默丢弃、填 0 或编造数据。
- **可解释图型选型（必含“选 A 理由 + 弃 B 原因”）**：基于 `chart_selection.md` 结合具体任务细化：
  - **分组数值比较** → `box_strip` / `violin_strip`（中位数+IQR+抖动原始点+各组 `n`+Kruskal-Wallis & Mann-Whitney BH-FDR；规避隐藏偏态的炸药棒柱图/饼图）；
  - **连续双变量关系** → `scatter`（散点+OLS 拟合+95% 置信带+`r / p / ρ / R² / n`，必要时 `x_scale/y_scale: "log"`）；
  - **分布与统计假设检验** → `hist_kde`（密度直方图+KDE+中位数/均值线+偏度与 Shapiro-Wilk 检验）；
  - **高维多变量结构（4+ 连续特征）** → `pca_biplot`（Z-score 标准化 PCA+PC1/PC2 方差解释率+95% 置信椭圆+前 K 载荷箭头）与 `corr_heatmap`（0 居中发散 `RdBu_r`+自动反白字）；
  - **量纲差异巨大（跨特征量程比 >20×）** → `zscore_heatmap`（Z-score 标准化分组特征谱，避免大数值列压扁小量纲列或伪造双轴交点）；
  - **有序/时间序列** → `line_ci`（色板+线型+点形三编码+明确 `SD / SEM / 95% CI` 误差带）。
- **色盲友好 + 灰度/单栏可读**：强制 Okabe–Ito 色板叠加点形/线型双编码；所有图必须通过灰度、红绿色盲（Deuteranopia/Protanopia）与 89 mm 单栏字号检查。

## 3. 双路径一键出图与全链路质检（约第 16 轮前产出首版成图）

- **路径 A — 标准多面板科研图（`viz_deliver.py config`，直接支持 CSV/TSV/SQLite）**：
  参考 `$S/examples/viz_config_example.json` 编写 `/app/work/viz_config.json`，一键输出：矢量 `.svg`（`svg.fonttype='none'` 活文字）+ `.pdf`（`pdf.fonttype=42`）+ `300 DPI .png` + 独立图注 `caption.md` + `stats_summary.json` + 可复跑代码 `reproduce_plot.py` + `*_accessibility_sheet.png`（原图/灰度/绿盲/红盲 2×2 检视图）+ `*_single_col_89mm.png` + `viz_audit.json`（含字号下限、`render_review` 与源数据-图表一致性核验）：
  ```sh
  python3 "$S/viz_deliver.py" config /input/<data_or_db> /app/work/viz_config.json /app/output --label "<关键轴标或单位>"
  ```
- **路径 B — 定制复杂分析图（适合多表 SQL 关联 / 特殊分面 / 自定义统计图）**：
  编写自包含可复跑脚本保存到 `/app/output/reproduce_plot.py`（设 `svg.fonttype='none'`、`pdf.fonttype=42`、`axes.unicode_minus=False`，字体取自 `font_utils.py`，色板用 Okabe–Ito+双编码），导出 `.svg/.pdf/300 DPI .png`、`caption.md` 与 `stats_summary.json`，再用 `viz_deliver.py audit` 生成色盲/灰度/89mm 预览与完整质检：
  ```sh
  python3 "$S/viz_deliver.py" audit --svg /app/output/<fig>.svg --pdf /app/output/<fig>.pdf --png /app/output/<fig>.png --width-mm 183 --min-dpi 300 --stats-json /app/output/stats_summary.json --caption /app/output/caption.md --out-json /app/output/viz_audit.json
  ```

## 4. 视觉验收精修与合同锁死

1. **必须目视查看 `300 DPI PNG`、`*_accessibility_sheet.png` 和 `*_single_col_89mm.png`**：检查轴标单位、图例、显著性括号、载荷箭头无重叠截断，灰度与红绿色盲视图下各系列仍可区分，单栏缩放字号清晰；有问题立即调整尺寸/字号/布局重跑。
2. 按 `/input/case.json` 原始 `output_contract` 写出 `/app/output/result.json`（含真实 `case_id`、清洗规则与异常说明、图型选择理由与反例、统计汇总与全部交付文件路径、诚实的 `uncertainties`）。
3. 交付前运行合同与产物完整性校验：
   ```sh
   python3 "$S/preflight.py" /input/case.json /app/output/result.json
   ```

## Execution contract

1. Read `/input/case.json` and `/input/task.md` before planning. Inventory actual input files (including SQLite databases) and `environment/resources.yaml`.
2. Work in `/app/work`. Write real deliverables (`cleaning_log.json`, `chart_selection.md`, figures, `stats_summary.json`, `caption.md`, `reproduce_plot.py`, `viz_audit.json`) to `/app/output` early, then revise after visually inspecting the main PNG, accessibility sheet, and 89 mm preview. Never edit `/input` in place.
3. Preserve exact source measurements, document all missingness/duplicates/outliers and statistical tests honestly; never fabricate data or drop anomalies silently.
4. End with `/app/output/result.json` matching exact `case_id` and `output_contract` fields/paths under `/app/output`.

## 自测

```sh
python3 "$S/self_test.py" /app/work/selftest_viz
```
