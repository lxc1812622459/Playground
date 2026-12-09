# 图形摘要

## 好任务

从论文选一个能被证据支撑的结论，组织成问题、方法、观察和适用条件。优先保留一项决定结论的定量对比，写明比较对象、单位、条件、样本量与误差定义（仅在来源提供时）。支持非负同单位数据的零起点水平条。负值、置信区间、散点与多量纲数据需另画适配的原生矢量图。面板应在缩略图尺寸下保持清晰；图注陈述结果的范围。

## 好作品

工作目录可为 /app/work。用 `python /skills/weekly-skill/deliver.py JOB_JSON MATERIAL_ROOT OUTPUT_DIR`。按实际任务生成 job，模式为 create 或 edit。evidence 中每项指向实际文件：PDF 用页号和引文或页内 box_pt 加 observation；文本用起止行和引文；SVG 用元素 ID 和引文。节点、边、修改、数据行的 source 均引用相应键。用 panels 和各实体的 panel 表达空间包含，边的 kind 见示例，折线拐点可显式指定。编辑时传 starting_svg 和 changes（id、field、before、after、source），几何类修改还需 allow_geometry。导出指定实际版芯宽度、DPI 与必需标签，生成 SVG、PDF、PNG 和含文件哈希的 audit.json。输出目录与源目录分开。负对照：将任一摘录改成同页中不存在的文本，运行应报错，且不得将失败输出登记为成功。

以实际导出的 PNG 检查所有对象、边端点、线条遮挡和图例；与源材料逐项复核语义。脚本仅验证摘录位置或图框可渲染，科学判断由执行者完成。复杂已有 AI/PPTX 文件使用案例环境原生工具保留原对象。必要时替换渲染器以保留特定字体、透明背景或满足嵌字要求。

## 好效果

本地合成案例可复跑。例子和逐项预期见 example.py 和 CHECKS.md。对照方式是保持同一输入，仅改错一个来源摘录，检查工具能否识别。正式三例上的质量、效率及相对基础 Agent 的增益由平台评分。

## 本次改进及复核范围

先将研究问题、方法、最关键的观察和有条件的结论分别写成一句，再选一个有原始证据的对比作为视觉中心。在 diagram.annotations 里放结论及局限，例如 role=conclusion、at=[35,320]、lines=[实际结论]、source=证据键。source_literals 可指定必须同时出现于原文与图面的定量短语。保留原比较组、量纲及适用条件；裁到规定尺寸后再次阅读完整单页。

对于 Word 来源可用 locator={"paragraph":1} 或 {"table":1,"row":1,"column":1}（正文段落或表格 XML 单元，从 1 起）；Excel 使用 {"sheet":"实际表名","cell":"B3"} 并提供实际引文。Excel 读取需要 openpyxl。带有未缓存公式的空单元格须从原工作簿核实。

实际固定案例及白板增益由平台运行。公开目录见 GITHUB_URL.txt。
