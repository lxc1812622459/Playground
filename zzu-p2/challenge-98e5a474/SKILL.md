---
name: scientific-schematic-studio
description: "Execute 科研示意图生成与编辑 work orders with multi-panel conceptual/structural diagrams, layered cross-sections, inset magnifications, calibrated scale bars, 7 dual-encoded relationship types, source-preserving SVG editing, and verified PDF/300 DPI PNG export."
---

# 科研示意图生成与编辑

## 1. 先清点工作单与原始科研材料（前 4 轮）

1. 读取 `/input/case.json`、`/input/task.md` 和 `environment/resources.yaml`，确认真实 `case_id`、输出文件名、子图结构、物理宽度（`width_mm`）、分辨率（`dpi`）、标尺标定信息、语言与 `output_contract` 字段。
2. 一键清点源材料（150 DPI 渲染 PDF 页面，核对空间层级、箭头、局部放大与图注）与本机可用中英文字体：
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/font_utils.py" --cjk
   ```

## 2. 科研示意图表达规范（核心评分项）

- **严格区分空间包含、时序、因果与无向关联**：
  - 多子图用醒目 `A / B / C` 面板（`panels`），多层剖面用 `stacks`，局部放大用虚线放大框 + 投射线（`insets`，保持与原图一致方位）。
  - 7 种双编码连线语义：`causal`（因果）、`sequence`（时序）、`transport`（传输）、`feedback`（反馈）、`inhibits`（T-bar 抑制）、`association`（虚线、**无箭头**）、`bidirectional`（双向）；原文未指明方向时绝不强补单向箭头。
- **物理量纲与标尺诚实原则**：
  - 对照组与实验组共享尺寸/坐标编码，绝不把不同量纲混用同一色条。
  - **比例尺（`scale_bars`）**：仅当源材料有真实标定数据（`reference` 含 `pixels / distance / units / resize`）时绘制并核验比例系数；缺少标定时绝不伪造标尺，直接注明 `"Schematic — not to physical scale"`。

## 3. 按题型选路径并一键交付（约第 14 轮前产出首版成图）

- **路径 A — 多面板 / 剖面 / 概念示意图（一键交付）**：
  写好 `/app/work/schematic_plan.json`（每项带 `source` 定位），一键完成建图 + 导出 PDF/300 DPI PNG + PDF 几何复查 + 10 项视觉 QA：
  ```sh
  python3 "$S/deliver_figure.py" plan /app/work/schematic_plan.json /app/output/<stem>.svg --width-mm 175 --dpi 300 --label "<关键标注>"
  ```
- **路径 B — 已有 SVG 示意图局部精准修改**：
  `svg_editor.py inspect` → `svg_editor.py patch`（保留 `preserve_ids` 与 `<tspan>` 上下标样式；改几何时加 `--allow-geometry`）→ `deliver_figure.py svg /app/output/<stem>.svg` → `svg_editor.py diff`。
- **路径 C — 复杂定制结构 / 生物解剖插图（如 `figure03`）**：
  若需要超出面板/堆叠图元的复杂几何，直接用 Python 生成分层、带唯一 `id`、`<desc>` 来源定位与活 `<text>` 的矢量 SVG，再用 `deliver_figure.py svg /app/output/<stem>.svg` 一键导出 PDF/300 DPI PNG 并完成几何复查。

## 4. 目视精修与合同锁死

1. **必须打开实际渲染 PNG（改稿同时看 `diff_preview.png`）目视核验**：确认无文字重叠、无引线遮挡、箭头方向准确、标尺与单位无误、中英文无缺字；有问题立刻修正并重跑 `deliver_figure.py`。
2. 按 `/input/case.json` 原始 `output_contract` 写出 `/app/output/result.json`（含真实 `case_id`、各面板/实体/连线的来源定位、修改记录与诚实的 `uncertainties`）。
3. 交付前执行合同与文件完整性复核：
   ```sh
   python3 "$S/preflight.py" /input/case.json /app/output/result.json
   ```

## Execution contract

1. Read `/input/case.json` and `/input/task.md` before planning. Inventory actual input files and `environment/resources.yaml`.
2. Work in `/app/work`. Write provisional real deliverables to `/app/output` early, then revise after visual inspection. Never edit `/input` in place.
3. Keep all entities, hierarchy, relations, and scale calibrations grounded in primary sources; honestly report missing calibration or uncertainties.
4. End with `/app/output/result.json` matching exact `case_id` and `output_contract` fields/paths under `/app/output`.

## 自测

```sh
python3 "$S/self_test.py" /app/work/selftest_schematic
```
