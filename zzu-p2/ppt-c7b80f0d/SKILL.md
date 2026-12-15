---
name: paper-to-academic-ppt
description: "Execute 论文转学术 PPT work orders with IMRaD figure/table indexing, assertion-evidence storyline rewrite, true template inheritance, 250 DPI real figure crops, non-duplicating speaker notes, numeric/table fact checking, and 150 DPI PDF+PNG contact-sheet QA."
---

# 论文转学术 PPT

## 1. 先解析论文、清点图表与目标模板（前 4 轮）

1. 读取 `/input/case.json`、`/input/task.md` 和 `environment/resources.yaml`，确认真实 `case_id`、输出文件名、目标页数、受众、时长（`max_seconds`）、语言与 `output_contract` 字段。
2. 一键解析论文 PDF/文本（索引 IMRaD 章节、全部 `Fig. X / Table X / Scheme X`、区分示意图与实证图、提取带单位量化声明及 150 DPI 页面预览）与目标模板：
   ```sh
   S=/skills/weekly-skill
   python3 "$S/paper_extractor.py" /input --previews /app/work/paper_previews --out /app/work/paper_index.json
   python3 "$S/template_inspector.py" /input/<target_template.pptx> --out /app/work/template_spec.json
   python3 "$S/font_utils.py" --cjk
   ```

## 2. 论文叙事重构与科学严谨性（核心评分项）

- **主张-证据骨架（严禁整段粘贴论文）**：按受众与时长合理分配 `title → motivation → method → results（每页 1 条核心主张 + 真实图/表）→ conclusion & limitations`；清楚区分**前人基线**与**本文结果**，在结论页如实交代论文讨论部分的**局限性与适用边界**。
- **示意图 vs 实证图严格区分**：方法框架图（如 `Fig. 1` schematic）只能作机制/流程说明，绝不能当作实验性能证据。
- **真实图表与零抄错数值**：
  - 优先用 `crop_ref` 从 `paper_index.json` 的真实 `box_pt` 以 250 DPI 裁切原论文图表（等比 `contain`，0% 拉伸），或用原生表格复现论文精确数字、单位、样本量（`n`）与显著性（`p`/FDR）。严禁占位框或凭空造曲线。
  - 页内引用编号（`Fig. X` / `Table X`）必须与 `paper_index.json` 一致；关键数值与表格行/列用 `required_labels`、`evidence_rows` 与 `changes_from_data` 自动拦截正负号反写、基准颠倒和单位混用。
- **非重复型口语化讲稿、计时与 Q&A（`talk_planner.py`）**：要点简明（每框 3–5 条、正文 ≥ 11–14 pt），每页设置合理 `seconds`（备用页标 `"role": "backup", "seconds": 0`），`notes` 补充页间过渡、实验细节与潜在评审问答，**不逐字复读页内要点**；`deliver_paper.py` 自动按中英双语语速核对时长并生成 `talk_outline.md`（需要独立讲稿可另开 `"speaker_sheet": true`）。
- **真实模板继承与整册一致**：`base` 指向真实目标模板（新建整稿自动清空模板示范页与残留空框、核验 Linux 字体并记录 `font_substitutions`），全册统一页脚与页码。

## 3. 一键生成、渲染与全链路质检（约第 16 轮前产出首版成稿）

写好 `/app/work/deck_plan.json` 后，运行**一键交付命令**完成建稿 + 导出 PDF/150 DPI 逐页 PNG/`contact_sheet.png` + PDF 几何复查 + 14 项论文引用/密度/版式 QA + 数值边界核对：
```sh
python3 "$S/deliver_paper.py" /app/work/deck_plan.json /input /app/output/<slides.pptx> --paper-index /app/work/paper_index.json --template /input/<target_template.pptx>
```
- **预算与直接编辑兜底（64 轮 / 900 秒）**：若遇到极复杂版式或特殊图表导致 `deck_plan.json` 难以表达，直接用 `python-pptx` 在真实模板上完成该页修改，再跑 `ppt_render.py`、`render_review.py` 和 `paper_qa.py`，不要耗轮次硬凑脚本格式。

## 4. 目视精修与合同锁死

1. **必须打开 `contact_sheet.png` 与关键结果页 PNG 目视核验**：确认图注与正文编号一致、坐标轴可读、无文字溢出/遮挡、中英文无缺字；发现问题立即修正并重跑 `deliver_paper.py`。
2. 按 `/input/case.json` 原始 `output_contract` 写出 `/app/output/result.json`（含真实 `case_id`、每页论文定位、图表映射、字体替换、渲染状态与诚实的 `uncertainties`）。
3. 交付前执行合同与文件完整性复核：
   ```sh
   python3 "$S/preflight.py" /input/case.json /app/output/result.json
   ```

## Execution contract

1. Read `/input/case.json` and `/input/task.md` before planning. Inventory actual input files and `environment/resources.yaml`.
2. Work in `/app/work`. Write provisional real deliverables to `/app/output` early, then revise after visual inspection. Never edit `/input` in place.
3. Keep all figures, numbers, units, and citations strictly grounded in the actual paper; distinguish missing material, uncertain interpretation, and failed execution honestly.
4. End with `/app/output/result.json` matching exact `case_id` and `output_contract` fields/paths under `/app/output`.

## 自测

```sh
python3 "$S/self_test.py" /app/work/selftest_paper
```
