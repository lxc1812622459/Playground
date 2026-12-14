---
name: scientific-data-chart-studio
description: "Execute 科研数据图表生成与编辑 work orders with exact CSV/XLSX data binding, publication-grade multi-panel SVG/PDF/300 DPI PNG generation, error bars & confidence bands, piecewise diverging heatmaps, source-preserving SVG editing, and automated data/visual QA."
---

# 科研数据图表生成与编辑

## 1. 先清点工作单与原始数据表（前 4 轮）

1. 读取 `/input/case.json`、`/input/task.md` 和 `environment/resources.yaml`，确认真实 `case_id`、输出文件名、图表类型、分组/指标、物理宽度（`width_mm`）、分辨率（`dpi`）、语言及 `output_contract` 字段。
2. 一键清点源材料（检测 CSV/TSV/XLSX 列名、缺测值与未缓存 Excel 公式，渲染 PDF 页面以核对原图样式）与可用中英文字体：
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/font_utils.py" --cjk
   ```

## 2. 科研数据图表科学规范（核心评分项）

- **100% 忠于原始数据（零编造、零静默篡改）**：所有柱高、折点、误差棒（明确注明 SD / SEM / 95% CI）、置信带、箱线/散点、样本量（`n`）与显著性（`p`/FDR）必须直接取自原始数据表。未缓存 Excel 公式绝不按 `0` 绘制；缺测值（NaN/blank）显式留白或标明，不凭空插值。
- **坐标轴、分类顺序与色标严谨**：
  - 坐标轴必须带清晰物理量名称与单位；柱状图默认从 0 起轴（截断须显式标注）；折线图按分类/数值正确顺序连线，不乱序串联。
  - 热图遇到正负双向数据采用分段线性发散色标（零值准确位于颜色中点，正负每格跨度可非对称），深色格自动反白字保证高对比度；多子图对照共享可比量纲与刻度。
- **色盲友好与出版级可读性**：使用 Okabe–Ito / 出版级高对比色板，辅以线型/点形双编码；`axes.unicode_minus=False` 确保负号正常；输出分层可编辑矢量 SVG（活 `<text>`，不转曲），严禁仅交付模糊位图。

## 3. 按题型选路径并一键交付（约第 14 轮前产出首版成图）

- **路径 A — 原始数据表 → 出版级矢量图表（一键交付）**：
  写好 `/app/work/chart_config.json`，一键完成建图 + 导出 PDF/300 DPI PNG + PDF 几何复查 + 数据/图形 QA：
  ```sh
  python3 "$S/deliver_figure.py" config /app/work/chart_config.json /app/output/<stem>.svg --table /input/<data.csv> --width-mm 175 --dpi 300 --label "<关键轴标/图例>"
  ```
- **路径 B — 已有 SVG 图表局部精准修改**：
  1. `python3 "$S/svg_editor.py" inspect /input/<source>.svg` 查 ID 与 `<tspan>` 分段样式。
  2. `python3 "$S/svg_editor.py" patch /input/<source>.svg /app/work/edit_spec.json /app/output/<stem>.svg`（保留 `preserve_ids` 与上下标/单位样式；改几何时加 `--allow-geometry`）。
  3. `python3 "$S/deliver_figure.py" svg /app/output/<stem>.svg --width-mm 175 --dpi 300` 一键导出并复核，再用 `svg_editor.py diff` 出差异对比图。
- **路径 C — 复杂统计图 / 定制多面板图（Matplotlib / 原生 SVG）**：
  若需特殊统计图（如小提琴+散点、生存曲线、双轴组合图）不适合标准 JSON 配置，**直接用 Matplotlib（`svg.fonttype='none'` 保留活文字，`axes.unicode_minus=False`）生成干净 SVG**，再用 `deliver_figure.py svg /app/output/<stem>.svg` 一键导出 PDF/300 DPI PNG 并完成几何复查。

## 4. 目视精修与合同锁死

1. **必须打开实际渲染的 300 DPI PNG 目视核验**：确认刻度、单位、负号、误差棒、图例不遮挡数据点、色标与数值一致、中英文无缺字；发现问题立刻修正并重跑 `deliver_figure.py`。
2. 按 `/input/case.json` 原始 `output_contract` 写出 `/app/output/result.json`（含真实 `case_id`、数据文件/列名/统计口径映射、修改记录与诚实的 `uncertainties`）。
3. 交付前执行合同与文件完整性复核：
   ```sh
   python3 "$S/preflight.py" /input/case.json /app/output/result.json
   ```

## Execution contract

1. Read `/input/case.json` and `/input/task.md` before planning. Inventory actual input files and `environment/resources.yaml`.
2. Work in `/app/work`. Write provisional real deliverables to `/app/output` early, then revise after inspecting rendered PNGs. Never edit `/input` in place.
3. Keep every plotted value, error bar, unit, and statistical claim strictly grounded in actual source data; never fabricate data or drop missingness silently.
4. End with `/app/output/result.json` matching exact `case_id` and `output_contract` fields/paths under `/app/output`.

## 自测

```sh
python3 "$S/self_test.py" /app/work/selftest_chart
```
