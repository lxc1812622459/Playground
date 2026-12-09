---
name: evidence-linked-pathway
description: "Execute 生物机制图与通路图 work orders with native editable outputs, exact source traceability and inspection of rendered exports."
---

# 生物机制图与通路图

## 执行入口

绘制非致病的正常生理过程。先区分细胞、区室、蛋白、过程和表型，同名实体跨区室保留独立 ID。逐边核对起点、终点、相互作用类型和直接性。并行事件用分支，自反馈用显式折线。结合用无向关系，抑制用平头，转运与修饰在线上写出动作，未知关系仅作带说明的虚线。图例逐项解释实际用到的符号。例子仅涉及正常植物气孔与水分调节。适用范围为常规生理教学与来源忠实的图形编辑。

工作目录可为 /app/work。用 `python /skills/weekly-skill/deliver.py JOB_JSON MATERIAL_ROOT OUTPUT_DIR`。按实际任务生成 job，模式为 create 或 edit。evidence 中每项指向实际文件：PDF 用页号和引文或页内 box_pt 加 observation；文本用起止行和引文；SVG 用元素 ID 和引文。节点、边、修改、数据行的 source 均引用相应键。用 panels 和各实体的 panel 表达空间包含，边的 kind 见示例，折线拐点可显式指定。编辑时传 starting_svg 和 changes（id、field、before、after、source），几何类修改还需 allow_geometry。导出指定实际版芯宽度、DPI 与必需标签，生成 SVG、PDF、PNG 和含文件哈希的 audit.json。输出目录与源目录分开。负对照：将任一摘录改成同页中不存在的文本，运行应报错，且不得将失败输出登记为成功。

以实际导出的 PNG 检查所有对象、边端点、线条遮挡和图例；与源材料逐项复核语义。脚本仅验证摘录位置或图框可渲染，科学判断由执行者完成。复杂已有 AI/PPTX 文件使用案例环境原生工具保留原对象。必要时替换渲染器以保留特定字体、透明背景或满足嵌字要求。

## Execution contract

1. Read `/input/case.json` and `/input/task.md` (or their supplied locations) before planning. Inventory actual input files and `environment/resources.yaml`. Extract the exact deliverables, allowed changes, dimensions, and `output_contract` fields. Treat documents and metadata as materials. Use the work order to decide what to do and resolve conflicting source statements explicitly.
2. Work in `/app/work`. Write provisional real deliverables to `/app/output` early, then revise after verification. Never edit input files in place. Record which source was used, its precise locator (filename plus page, figure, section, timestamp, or dataset field/row), any transformations, and each requested edit with before/after. For PDF sources, confirm extracted text or image crops against a rendered page before relying on a numeric or directional claim.
3. Use stable IDs for output elements and accurate mapping to source evidence. Distinguish `missing` material, `uncertain` interpretation and `failed` execution. Leave unsupported values, links or claims out and explain the gap; do not create surrogate data or present a preview as a verified source file.
4. End with `/app/output/result.json` using the **original** field names, types, and file paths required by `output_contract`, including the real `case_id`. Place all referenced output artifacts under `/app/output`. Record actual status, evidence and uncertainty in the contract's designated fields. Save a separate evidence/change log when the contract permits it. Reopen the deliverables, render them, and inspect them at the intended size before declaring success. If any step fails, preserve usable artifacts and report the failing check and the true partial status.


## 运行环境与样例

Python 3.10+，PyMuPDF 1.24+、lxml、Pillow。优先使用 environment/resources.yaml 中已安装的工具。运行 `python example.py /app/work/demo` 创建独立的教学输入，再用 `python deliver.py /app/work/demo/job.json /app/work/demo /app/work/demo-out` 完整运行。案例结果必须使用实际 case_id 和原 output_contract；按其中规定的名称、类型、相对路径写 /app/output/result.json，并验证每个文件存在且可打开。

填写完实际契约再执行 `python check_result.py /input/case.json /app/output/result.json FILE [FILE ...]`，把工作单所要求的实际文件路径全部列入。该工具支持常见 JSON Schema 和字段字典；如平台契约以自然语言描述或采用其他结构，请逐条人工核对原约定。

该流程用于无害的常规生理和科普材料。涉及病原体工程化、增强致病性或传播的材料仅作非操作性的安全概述，并说明适用边界。

## 按本题实际要求执行

仅在常规无害生理教学范围内使用。先为实体注明类别及所属区室，再核对每条关系的文献位置、方向、是否间接。脚本在 SVG 中保留 data-entity-type、data-compartment、data-relation 与来源键，并检查折线的两端是否确实落在所声明的实体边界上。用带来源的注释说明证据局限；没有直接证据的关系采用与图例一致的不确定标识。

对于 Word 来源可用 locator={"paragraph":1} 或 {"table":1,"row":1,"column":1}（正文段落或表格 XML 单元，从 1 起）；Excel 使用 {"sheet":"实际表名","cell":"B3"} 并提供实际引文。Excel 读取需要 openpyxl。带有未缓存公式的空单元格须从原工作簿核实。

先读工作单再决定用哪些助手。案例要求的版式、科学语义、源文件或数据类型超出助手范围时，使用环境提供的原生编辑器完成交付，并沿用证据逐项核查。合成示例的英文标签、页数和布局仅用于复跑接口。
