# 科研示意图生成与编辑（Scientific Schematic Studio）

## 1. 好任务
科研示意图涵盖多面板结构图、分层截面/器件堆叠、局部放大插图（Inset Zoom）、标定比例尺与已有矢量原稿的保真返修。本 Skill 解决基础 Agent 混淆空间包含/时间顺序/因果/无向关联、乱加未标定比例尺、编辑破坏原 SVG `<tspan>` 与 CSS 样式、以及缺少导出视觉闭环质检的痛点。

## 2. 好作品
- `schematic_builder.py`：专为科研示意图设计的分层 SVG 引擎，支持多面板 `A/B/C` 布局、分层截面堆叠（`stacks` + 厚度标注）、虚线框 + 投影线局部放大插图（`insets`）、外侧引出标注线（`callouts`）、严格校准比例尺（`scale_bars`，缺标定时自动声明“非物理比例”）、7 种双编码关系箭头（含 T 型抑制、无向关联虚线、双向耦合）与同步图例。
- `svg_editor.py`：支持 `<tspan>` 与含引号/`url()` 的 CSS `style` 手术式保真编辑，C14N 未改动锚点校验 + `Before | After | Diff` 三联对比图。
- `font_utils.py` + `render_export.py` + `visual_qa.py` + `source_inspector.py` + `provenance_audit.py`：自动中英文字体栈探测、多后端导出（`inkscape → rsvg-convert → cairosvg → pymupdf`）、10 项自动视觉 QA 与 `output_contract` 强校验。

## 3. 好效果（合成正对照 + 5 项负对照实测）
运行 `python3 self_test.py ./selftest_schematic` 实测通过（合成示例不代表平台正式测试分）：
- 正对照：双面板多层器件截面 + 局部放大机制示意图（含标定比例尺、引出标注线与 4 类双编码连线），导出 175 mm 矢量 PDF 与 300 DPI PNG，10 项视觉 QA 全部 `pass`；手术编辑验证未改动锚点 C14N 一致并生成 Diff 图；
- 5 项负对照全部拦截：未标定比例尺、缺失节点来源、严格引文不符、编辑旧值不符、错误 `case_id`。

## 本版核对方法

有标定材料时在 scale_bars 每项填写 reference。pixels 表示标定跨度的原始像素数，distance 与 units 表示实际距离和单位，resize 表示缩放后的画布长度与原始像素长度之比。示例中 24 像素对应 100 nm，等比缩放为 1 时 200 nm 标尺应长 48 个画布单位。对照测试故意将比例系数加倍，校验成功拦截。缺少原始标定时不得声称已独立核验。

以上对照采用本地合成数据，正式评测由平台独立完成。
