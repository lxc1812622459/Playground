# 制作可编辑的科研图形摘要（Graphical Abstract Studio）

## 1. 好任务
图形摘要（Graphical Abstract）要求在单页画布内让读者按“问题 → 方法 → 核心定量结果 → 结论”一眼读懂整篇论文的核心贡献，同时保证图中每个实体与数字可溯源、相同输入可稳定复现、输出为可继续编辑的分层矢量源文件而非位图截图。

## 2. 好作品
- `ga_builder.py`：专为期刊图形摘要打造的确定性分层 SVG 引擎，内置 4 套期刊画幅预设（`nature_ga` 16:9、`elsevier` 5:2、`acs_toc`、`cell_square` 1:1），采用编号视觉分栏 + 大号流向箭头 + 醒目定量 KPI 卡片 + 内嵌真实比例定量微型柱图 + 底部核心结论横幅，兼顾色盲安全与灰度印刷辨识度，同输入两次运行产出字节级完全一致的 SVG。
- `svg_editor.py` + `render_export.py` + `visual_qa.py` + `font_utils.py` + `source_inspector.py` + `provenance_audit.py`：支持 `<tspan>`/CSS 手术式保真编辑与三联 Diff 图、多后端矢量 PDF/300 DPI PNG 导出、10 项视觉 QA 与 `output_contract` 校验。

## 3. 好效果（正对照 + 确定性复现 + 5 项负对照实测）
运行 `python3 self_test.py ./selftest_ga` 实测通过（合成示例不代表平台正式测试分）：
- 正对照：生成 3 栏 Elsevier/Nature 风格图形摘要（含 KPI 卡片 `94.2%` / `3.4x` 与内嵌微型柱图），验证两次独立运行 SVG SHA-256 **100% 字节一致**，导出 175 mm 矢量 PDF 与 300 DPI PNG，10 项视觉 QA 全部 `pass`；手术编辑验证未改动锚点 C14N 一致并输出 Diff 图；
- 5 项负对照全部拦截：阶段缺失来源定位、KPI 数值缺失来源定位、严格引文不符、编辑旧值不符、错误 `case_id`。

## 本版核对方法

同一单位下的正负值共用零线，条长与绝对值成正比，零值只保留标注。每行可用 source 补充单独的数据出处。对照输入 0、−3、6，零值条长为 0，负值在零线左侧。图框空间不足时扩大面板或精简行数。

以上对照采用本地合成数据，正式评测由平台独立完成。
