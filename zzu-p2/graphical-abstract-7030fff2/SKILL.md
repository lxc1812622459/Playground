---
name: graphical-abstract-studio
description: "Execute 图形摘要 work orders with one-glance Problem -> Mechanism -> Quantitative Outcome visual storytelling, strict journal aspect/DPI sizing, zero-fabrication data charts, WCAG high-contrast typography, editable layered SVG, and verified PDF/PNG export."
---

# 图形摘要（Graphical Abstract）

## 1. 先清点工作单、期刊规格与核心论文证据（前 4 轮）

1. 读取 `/input/case.json`、`/input/task.md` 和 `environment/resources.yaml`，确认真实 `case_id`、输出文件名、期刊幅面比例（常见 Elsevier 5:2 / Nature 16:9 / RSC 8:4）、物理宽度（`width_mm`）、分辨率（`dpi`）、语言与 `output_contract` 字段。
2. 一键清点源材料（150 DPI 渲染论文页面，提取精确数值/单位/图注）与本机可用中英文字体：
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/font_utils.py" --cjk
   ```

## 2. “一眼看懂”视觉叙事与科学底线（核心评分项）

- **三段式清晰阅读动线（左→右）**：`① 科学痛点/背景 → ② 核心机制/创新方法 → ③ 关键量化结果与意义`，在缩略图尺寸下 3 秒内即可看懂全文唯一核心贡献。
- **极端克制的文字密度（反海报堆字）**：标题 + 3 栏短标签（每条 ≤ 6–10 词或简明中文短语），严禁粘贴论文摘要或整段句子；优先用直观图形、箭头和精炼迷你柱状/对比图传达信息。
- **绝对科学真实与高对比可读**：
  - 迷你图表中的每个数值、零值、负值与单位必须直接回溯到原文表格/正文（逐项记录 `source`），绝不编造趋势或按印象取整。
  - 浅色卡片 + 高对比主文字（WCAG ≥ 4.5:1），留足画布边距防裁切，全部文字为可编辑活 `<text>`，图层结构清晰。

## 3. 按题型选路径并一键交付（约第 14 轮前产出首版成图）

- **路径 A — 三栏结构化图形摘要（推荐一键交付）**：
  写好 `/app/work/ga_plan.json`（动态按可用高度分配卡片与迷你图，逐项带 `source`），一键完成建图 + 导出 PDF/300 DPI PNG + PDF 几何复查 + 视觉 QA：
  ```sh
  python3 "$S/deliver_figure.py" plan /app/work/ga_plan.json /app/output/<stem>.svg --width-mm 175 --dpi 300 --label "<核心指标>"
  ```
- **路径 B — 已有 SVG 图形摘要局部修改**：
  `svg_editor.py inspect` → `svg_editor.py patch`（保留 `preserve_ids` 与 `<tspan>` 上下标样式）→ `deliver_figure.py svg /app/output/<stem>.svg` → `svg_editor.py diff`。
- **路径 C — 定制插画型图形摘要（复杂分子/器件/细胞场景）**：
  若期刊视觉需要定制矢量插画，直接用 Python 生成分层、带唯一 `id`、`<desc>` 来源定位与活 `<text>` 的宽幅 SVG，再用 `deliver_figure.py svg /app/output/<stem>.svg` 一键导出 PDF/300 DPI PNG 并完成几何与对比度复查。

## 4. 缩略图目视检验与合同锁死

1. **必须打开实际渲染 PNG 并缩小到期刊 TOC 缩略图尺寸目视检查**：确认 3 秒可读、文字不拥挤、无越界裁切、迷你图正负/零值方向正确、中英文无缺字；发现问题立刻修正并重跑 `deliver_figure.py`。
2. 按 `/input/case.json` 原始 `output_contract` 写出 `/app/output/result.json`（含真实 `case_id`、各视觉模块与数值的论文来源定位、修改记录与诚实的 `uncertainties`）。
3. 交付前执行合同与文件完整性复核：
   ```sh
   python3 "$S/preflight.py" /input/case.json /app/output/result.json
   ```

## Execution contract

1. Read `/input/case.json` and `/input/task.md` before planning. Inventory actual input files and `environment/resources.yaml`.
2. Work in `/app/work`. Write provisional real deliverables to `/app/output` early, then revise after visual inspection. Never edit `/input` in place.
3. Keep all scientific claims, mechanisms, and numeric highlights strictly grounded in actual paper sources; record any uncertainties honestly.
4. End with `/app/output/result.json` matching exact `case_id` and `output_contract` fields/paths under `/app/output`.

## 自测

```sh
python3 "$S/self_test.py" /app/work/selftest_ga
```
