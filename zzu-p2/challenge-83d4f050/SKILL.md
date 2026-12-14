---
name: bio-pathway-studio
description: "Execute 生物机制图与通路图 work orders with SBGN-accurate biological entities/interactions/compartments, source-bound provenance, editable layered SVG, verified PDF/300 DPI PNG exports, and visual QA."
---

# 生物机制图与通路图

## 1. 先读材料与工作单（前 3 轮）

1. 读取 `/input/case.json`、`/input/task.md` 和 `environment/resources.yaml`，确认真实 `case_id`、目标文件名、物理宽度（`width_mm`）、分辨率（`dpi`）、语言、`output_contract` 字段以及是新建还是修改已有 SVG。
2. 一键清点源材料（自动以 150 DPI 渲染 PDF 页面，供目视核对原图箭头、T-bar、膜定位与图例数值）并检查可用字体：
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/font_utils.py" --cjk
   ```

## 2. 生物学科学规范（核心评分项）

- **实体命名与形态严格区分**：
  - **基因**（`type: "gene"`）：**斜体** + 折线启动子箭头（如 *`MYC`*、*`BCL2`*）；**蛋白**（`type: "protein"`）：正体圆角胶囊（如 `AKT1`、`EGFR`、`TP53`）；**物种大小写一致**（人全大写 `TP53`，小鼠首字母大写 `Trp53`）。
  - **复合物**（`type: "complex"`）列出真实 `subunits`；**跨膜受体**（`type: "receptor"`）必须**跨越质膜双分子层**（胞外配体结合域 + 跨膜段 + 胞内激酶域）；**小分子/抑制剂**用六边形（`drug`）；**修饰徽章**（`P`/`Ub`/`Ac`/`GTP`）仅在原文明确给出时标注。
- **亚细胞区室与拓扑方向**：自上而下遵循 `Extracellular → Plasma Membrane（双分子层）→ Cytoplasm / Organelles → Nuclear Envelope（核孔）→ Nucleus`，核转运路径必须穿过核孔，分支与反馈环清晰可辨。
- **10 种可区分相互作用语义（禁止全画成同一种箭头）**：
  - `activation`（蓝实线实心箭头）、`inhibition`（红实线 **T-bar 平头**）、`phosphorylation`（橙箭头 + `+P`）、`ubiquitination`（紫虚线 + `+Ub`）、`binding`（青线圆端）、`translocation`（长虚线空心箭头）、`transcription`（深蓝空心三角）、`catalysis`（琥珀空心圆）、`indirect`（灰虚线 + `?`）、`undirected`（点线，**无箭头**）。
  - 原文未写明方向或仅属推测的关系，必须用 `undirected` 或 `uncertain: true`（`?`）并在 `uncertainties` 说明，严禁强补实线箭头。
- **数据编码与图例自洽**：表达量（`log2FC` 等）必须取自原始数据表（不把未缓存 Excel 公式当 0，不编造数值）；正负双向数据用跨零蓝-白-红发散色标（精确标出零刻度），单向数据自动用顺序色标；深色节点自动反白字确保清晰可读。

## 3. 按题型选路径并一键交付（约第 14 轮前产出首版实图）

- **路径 A — 信号通路 / 亚细胞机制图（推荐一键交付）**：
  写好 `/app/work/pathway_plan.json`（每条实体/关系带 `source` 定位；`box` 可显式指定或省略由区室网格自动排布），一键完成建图 + 导出 PDF/300 DPI PNG + 几何复查 + 生物 QA：
  ```sh
  python3 "$S/deliver_bio.py" plan /app/work/pathway_plan.json /app/output/<stem>.svg --width-mm 175 --dpi 300 --label "<关键实体>"
  ```
- **路径 B — 已有 SVG 局部精准修改**：
  1. `python3 "$S/svg_editor.py" inspect /input/<source>.svg` 查 ID 与分段 `<tspan>`。
  2. `python3 "$S/svg_editor.py" patch /input/<source>.svg /app/work/edit_spec.json /app/output/<stem>.svg`（保留 `preserve_ids` 与上下标/样式；需要改几何时加 `--allow-geometry`）。
  3. `python3 "$S/deliver_bio.py" svg /app/output/<stem>.svg --width-mm 175 --dpi 300` 一键导出并做 QA，再用 `svg_editor.py diff` 生成前后差异图。
- **路径 C — 复杂细胞形态 / 数据图表混排（如 `figure03`）**：
  若机制图需要特殊细胞解剖形态或嵌入真实数据图表，**不要硬套通路 JSON 浪费轮次**，直接用 Python 生成分层、带唯一 `id`、`<desc>` 来源定位与可编辑 `<text>`（活文字，非转曲）的矢量 SVG，再用 `deliver_bio.py svg /app/output/<stem>.svg` 一键导出 PDF/PNG 并做几何复查。

## 4. 目视精修与合同锁死

1. **必须打开实际渲染出的 PNG 目视检查**：核对箭头方向、T-bar 与激活区分、跨膜/核孔位置、边标签无遮挡、图例色条与节点填充一致、中英文无缺字无越界；发现问题立刻修正并重跑 `deliver_bio.py`。
2. 按 `/input/case.json` 原始 `output_contract` 的字段名、类型与相对路径写出 `/app/output/result.json`（含真实 `case_id`、各实体/关系来源定位、修改记录与诚实的 `uncertainties`）。
3. 交付前执行合同与文件完整性复核：
   ```sh
   python3 "$S/preflight.py" /input/case.json /app/output/result.json
   ```

## Execution contract

1. Read `/input/case.json` and `/input/task.md` before planning. Inventory actual input files and `environment/resources.yaml`. Extract exact deliverables, allowed changes, dimensions, and `output_contract` fields.
2. Work in `/app/work`. Write provisional real deliverables to `/app/output` early, then revise after visual inspection. Never edit `/input` in place. Record exact source locators and before/after edit logs.
3. Distinguish `missing` material, `uncertain` interpretation, and `failed` execution. Never fabricate biological interactions, directions, or numeric data.
4. End with `/app/output/result.json` matching exact `case_id` and `output_contract` fields/paths under `/app/output`. Reopen and visually inspect rendered PNG/PDF before finishing.

## 自测

```sh
python3 "$S/self_test.py" /app/work/selftest_bio
```
