---
name: scientific-data-visualization-studio
description: "Execute 科研数据可视化 work orders from raw CSV/TSV/XLSX/SQLite datasets: full data-quality & outlier profiling, statistical hypothesis checks, explicit chart-type selection rationale, colorblind-safe & grayscale-verified multi-panel SVG/PDF/300 DPI PNG export, standalone publication captions, and reproducible code + contract preflight."
---

# 科研数据可视化（数据剖析 → 图型决策 → 出版级出图）

## 1. 先读数据字典、SQLite/表格与工作单（前 4 轮）

1. 读取 `/input/case.json`、`/input/task.md` 和 `environment/resources.yaml`，确认真实 `case_id`、输出文件名、目标期刊栏宽（单栏 ~89 mm / 双栏 ~175–183 mm）、分辨率（≥300 DPI）、语言与 `output_contract` 字段。
2. 一键剖析 `/input` 下所有数据文件（**原生支持 `.sqlite`/`.db` 数据库表结构与导出 CSV**、`.csv`/`.tsv`/`.xlsx` 未缓存公式检测、缺失率、完全重复行、IQR 异常值、数值/分类分布与推荐图型）并核验可用中英文字体：
   ```sh
   S=/skills/weekly-skill
   python3 "$S/data_profiler.py" /input --export-csv /app/work/tables --out /app/work/data_profile.json
   python3 "$S/font_utils.py" --cjk
   ```

## 2. 数据口径、图型选型与编码规范（核心评分项）

- **数据口径零静默篡改**：明确记录缺失值、重复记录与异常值的精确数量和处理规则（留存或剔除均须给出统计依据，并在图注和 `result.json` 说明），绝不把未缓存公式当 0 或编造样本。
- **可解释的图型选择（写出“为什么选 A、为什么不选 B”）**：
  - **连续双变量关系** → 散点图 + 回归/平滑趋势 + `r / ρ / p / n`（不画柱状图或饼图）；
  - **分组数值分布比较** → 箱线图/小提琴图 + 抖动散点（`box_strip` / `violin_strip`）+ 各组 `n` + 非参/参数检验与 BH-FDR 校正（不画隐藏分布偏态的“炸药棒”柱图）；
  - **多变量相关性** → 对称发散色标热图（`corr_heatmap`，0 居中、深色格自动反白字）；
  - **有序/时间序列** → 折线 + 误差带（`line_ci`）并明示 `SD / SEM / 95% CI`。
- **色盲友好 + 灰度打印可辨**：强制使用 Okabe–Ito 色板，并叠加**点形（`o/s/^/D`）或线型（实/虚/点划）双编码**；避免高维类别硬塞单图（超 6–8 类优先分面或 Top-K 聚合）。
- **独立可读图注（`caption.md`）与可复现脚本**：图注须包含坐标轴物理量与单位、各组样本量 `n`、误差线/箱线定义、统计检验方法与多重校正口径、数据清洗说明；将完整可复跑绘图代码一并保留在交付目录。

## 3. 选路径一键出图与全链路质检（约第 16 轮前产出首版成图）

- **路径 A — 标准多面板科研图（`viz_deliver.py config`，支持 CSV/TSV/SQLite）**：
  写好 `/app/work/viz_config.json`（支持 `scatter`、`box_strip`、`violin_strip`、`bar_ci`、`corr_heatmap`、`line_ci` 多面板 `a/b/c` 组合），一键出 SVG（`svg.fonttype='none'` 活文字）+ PDF + 300 DPI PNG + 灰度预览 `*_grayscale.png` + `caption.md` + `render_review` + `viz_audit.json`：
  ```sh
  python3 "$S/viz_deliver.py" config /input/<data_or_db> /app/work/viz_config.json /app/output --label "<关键轴标/统计量>"
  ```
- **路径 B — 定制复杂分析图（推荐用于多表 SQLite 关联 / 特殊统计 / 自定义分面）**：
  直接编写干净可复跑的 Python 绘图脚本（设 `svg.fonttype='none'`、`pdf.fonttype=42`、`axes.unicode_minus=False`，字体取自 `font_utils.py`，色板用 Okabe–Ito + 双编码）输出 `.svg` / `.pdf` / `300 DPI .png` 与 `caption.md`，再用 `viz_deliver.py audit` 一键生成灰度预览与 PDF/SVG/DPI 质检：
  ```sh
  python3 "$S/viz_deliver.py" audit --svg /app/output/<fig>.svg --pdf /app/output/<fig>.pdf --png /app/output/<fig>.png --width-mm 183 --min-dpi 300 --out-json /app/work/viz_audit.json
  ```

## 4. 双图目视精修与合同锁死

1. **必须同时目视检查彩色 `300 DPI PNG` 和灰度 `*_grayscale.png`**：确认单栏/双栏缩看字号清晰、无坐标轴/图例/显著性括号重叠、灰度下各系列仍可区分、中英文与负号无缺字；发现问题立即修正重跑。
2. 按 `/input/case.json` 原始 `output_contract` 写出 `/app/output/result.json`（含真实 `case_id`、清洗与统计口径、图型选择理由与反例、全部产物路径与诚实的 `uncertainties`）。
3. 交付前执行合同与文件完整性复核：
   ```sh
   python3 "$S/preflight.py" /input/case.json /app/output/result.json
   ```

## Execution contract

1. Read `/input/case.json` and `/input/task.md` before planning. Inventory actual input files (including SQLite databases) and `environment/resources.yaml`.
2. Work in `/app/work`. Write provisional real deliverables to `/app/output` early, then revise after inspecting both color and grayscale PNG previews. Never edit `/input` in place.
3. Preserve exact source measurements, document all missingness/duplicates/outliers and statistical tests honestly; never fabricate data or drop anomalies silently.
4. End with `/app/output/result.json` matching exact `case_id` and `output_contract` fields/paths under `/app/output`.

## 自测

```sh
python3 "$S/self_test.py" /app/work/selftest_viz
```
