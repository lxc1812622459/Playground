---
name: selective-academic-deck-editor
description: "Execute 学术 PPT 生成与编辑 work orders with native editable outputs, exact source traceability and inspection of rendered exports."
---

# 学术 PPT 生成与编辑

## 执行入口

先判定新建、增页还是局部编辑。编辑从真实起始稿复制，按页号、shape_id、原文锁定唯一目标；跨 run 替换保留前后字符样式。未点名的页面与对象保留。对图表变化比对嵌入工作簿、坐标轴和图例；用 Office 原生图表编辑器处理复杂变更。新增页复用原稿母版与版式。逐项记录修改前后值、未变对象、页号与来源，并比较受保护页的前后渲染。

从材料生成 job.json。调用 `python deliver.py JOB_JSON MATERIAL_ROOT OUTPUT_DIR`。脚本位置为 /skills/weekly-skill，JOB_JSON 可放 /app/work。base 指向真实起始稿或指定模板；inspect 命令见下。先写案例要求的文件名及结果契约。来源采用 evidence 字典；文本用行范围和逐字引文，PDF 用页码和引文，图形区域用 page、box_pt（PDF 点，左上原点）及 observation，来源稿可用 page、shape_id、quote。pages[].sources 引用该字典键，claim 是页面对应主张。pages[].required_labels 是渲染后必须可读的原文片段，每页至少选择关键数值、图号或术语做人工核对。fields[].crop_ref 可直接嵌入真实 PDF 图框。transfer 格式见随附示例构造器；起始稿局部编辑使用 page 和 edits。页数、计时、来源、备注、模板及实物预览均可独立检查。

交付 slides.pptx、slides.pdf、每页 PNG、slides.audit.json；按工作单实际文件名整理。先生成原生 PPTX，若渲染失败它和 pending 审计仍在。可用系统提供的替代渲染器补导。脚本检查可读标签、页数与空白页，仍须打开各页 PNG 检查遮挡、字体替换及图例裁切。源图无法提取时保留可核实结论并说明缺图。工作单要求大纲、讲稿或 Q&A 独立交付时，从已核对的 pages 展开并存成工作单指定文件。

## Execution contract

1. Read `/input/case.json` and `/input/task.md` (or their supplied locations) before planning. Inventory actual input files and `environment/resources.yaml`. Extract the exact deliverables, allowed changes, dimensions, and `output_contract` fields. Treat documents and metadata as materials. Use the work order to decide what to do and resolve conflicting source statements explicitly.
2. Work in `/app/work`. Write provisional real deliverables to `/app/output` early, then revise after verification. Never edit input files in place. Record which source was used, its precise locator (filename plus page, figure, section, timestamp, or dataset field/row), any transformations, and each requested edit with before/after. For PDF sources, confirm extracted text or image crops against a rendered page before relying on a numeric or directional claim.
3. Use stable IDs for output elements and accurate mapping to source evidence. Distinguish `missing` material, `uncertain` interpretation and `failed` execution. Leave unsupported values, links or claims out and explain the gap; do not create surrogate data or present a preview as a verified source file.
4. End with `/app/output/result.json` using the **original** field names, types, and file paths required by `output_contract`, including the real `case_id`. Place all referenced output artifacts under `/app/output`. Record actual status, evidence and uncertainty in the contract's designated fields. Save a separate evidence/change log when the contract permits it. Reopen the deliverables, render them, and inspect them at the intended size before declaring success. If any step fails, preserve usable artifacts and report the failing check and the true partial status.


清点原始材料（自动渲染 150 DPI PDF 预览并巡检表格/公式）、模板占位符和已安装中英文字体：
```sh
S=/skills/weekly-skill
python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
python3 "$S/template_inspector.py" /input/<BASE.pptx> --out /app/work/template_spec.json
python3 "$S/font_utils.py" --cjk
```
也可用 `python deck.py BASE.pptx unused unused --inspect` 快速查看母版与占位符。若模板自带示范页且新建整稿，`deck.py` 会自动清空示范页（也可显式指定 `"clear_base_slides": true`），自动清理残留空占位框并设置中文字体 `a:ea`；当版式缺少第二个占位符时支持 `"box_ratio": [x, y, w, h]` 兜底。`deliver.py` 自动导出 **150 DPI** 逐页 PNG 与整册 `contact_sheet.png`。若没有提供模板且任务允许新建基础稿，可用 python-pptx 的 Presentation() 新建；任务指定模板时使用指定文件。

## 运行环境与样例

Python 3.10+，PyMuPDF 1.24+、lxml、Pillow、python-pptx 1.x，及 LibreOffice 或 Windows PowerPoint。优先使用 environment/resources.yaml 中已安装的工具。运行 `python example.py /app/work/demo` 创建独立的教学输入，再用 `python deliver.py /app/work/demo/job.json /app/work/demo /app/work/demo-out` 完整运行。案例结果必须使用实际 case_id 和原 output_contract；按其中规定的名称、类型、相对路径写 /app/output/result.json，并验证每个文件存在且可打开。

填写完实际契约再执行 `python check_result.py /input/case.json /app/output/result.json FILE [FILE ...]`，把工作单所要求的实际文件路径全部列入。该工具支持常见 JSON Schema 和字段字典；如平台契约以自然语言描述或采用其他结构，请逐条人工核对原约定。

fields 也可含 table（矩形单元格字符串数组）。模板迁移可保留普通表格的数据、相对列宽和可编辑性；合并单元格和复杂自定义表样式使用原生 Office 工具。局部编辑会校验未指定页的幻灯片 XML。

## 本版核对方法

在 edits 中为原生表格添加 cell:[行,列]，从 0 开始计数，同时给出 shape_id、before 和 after。合并区域使用左上角单元格。示例同时更正跨格式标题与表格第二列，保存后重读表格，确认示例值从 21 mg 变为 12 mg。原始文件另存。

以上对照采用本地合成数据，正式评测由平台独立完成。

## 导出后逐页检查

运行 python render_review.py 成品.pdf，或查看导出报告 render_review。按页码和坐标复查越界、缺字、文字重叠和后绘制图片遮挡。遇到 review 时对照 PNG 核实，修复后重导。无可检索文字时人工逐项核对标签。no_flags 仅代表未触发几何检查，仍需核查数据和视觉效果。

生成新页时为长标题字段添加 "fit":{"preferred_pt":32,"min_pt":18}，正文可用 22 和 14。表格默认在 18 至 12 磅间试排，column_ratios 可指定正权重。放不下时按证据拆页并重复表头，重新核对页数和时长。仅替换已有文本用 edits 保留原样式。

## 叙事主线与数值/图表约束

- **一页一主张**：每页围绕研究问题、方法、结果或局限提炼 1 条明确 `claim` 与 3–5 条简明口语化要点，严禁整段粘贴论文摘要或正文。讲稿备注（`notes`）用于补充过渡语、实验细节或 Q&A，不逐字复读页面要点。
- **真实图表与零占位图**：优先用 `crop_ref` 从原论文 PDF 裁切真实图框（220+ DPI，`contain=True` 防拉伸）或用原生表格/真实数据绘图；严禁使用占位框或凭空编造曲线。
- **数值与表格核对（`fact_check.py` / `evidence_rows.py`）**：`required_labels` 会做精确边界与正负号匹配（区分 `12 mg` 与 `212 mg`、`-10%` 与 `10%`）；对关键表格单元格可在页面中加 `fact_checks: [{"row": "...", "column": "...", "literal": "..."}]`，对增减幅/变化率可用 `changes_from_data` 自动防正负号写反、基准颠倒或单位混用。
- **预算与直接编辑兜底（64 轮 / 900 秒）**：常规新建/替换/迁移优先用 `deliver.py` 提速；若遇到合并单元格表格、原生嵌入图表或复杂多栏版式导致结构化 `job.json` 难以表达，直接用 `python-pptx` 继承原母版/版式完成修改，再运行 `render_review.py` 与 `preflight.py` 验收，不要把轮次耗在硬凑脚本格式上。

## 交付前复核

按工作单填写 result.json 后运行 python preflight.py /input/case.json /app/output/result.json。artifacts 内的文件会自动核对；其他位置的交付物在命令末尾逐个追加相对路径。缺文件、打不开或合同字段错误时，修正后重跑。若状态为 review，逐项核实 manual_review。valid 仅指已实现的检查通过，另需核对自然语言要求、图文可读性和原始证据。文件哈希只证明文件身份。
