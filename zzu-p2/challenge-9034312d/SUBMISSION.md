# 实验装置图与技术路线图（Apparatus & Technical Roadmap Studio）

## 1. 好任务：解决的核心科研痛点

在实验方案设计、论文 Methods 配图、基金申请技术路线图与已有科研图稿返修中，现有基础 Agent 与通用绘图脚本普遍存在四类高频失真：

1. **科学语义失真**：部件名称/数量与原文不符、同类器件未区分实例、物料/能量/信号/回流/废料流向混用同一箭头、原文未说明方向却强行画有向箭头。
2. **结构表达扁平**：技术路线图只画平铺方框，缺少阶段泳道（Phase Swimlanes）、顺序编号、决策分支、并行汇合、反馈循环与里程碑标注；装置图缺乏设备形态识别与参数标注。
3. **编辑破坏原稿**：对已有 SVG 返修时常因 `<tspan>` 嵌套、复杂 CSS `style="..."` 或 `<defs>` 丢失导致原图样式错乱，或缺少“未改动区域未被误改”的验证。
4. **导出与版面翻车**：仅有低清截图或无视中文字体/数学符号（μ、±、°C）嵌入导致导出变方框，且缺乏导出后的重叠、裁切、对比度与必填标签自动闭环质检。

---

## 2. 好作品：系统架构与关键创新

本 Skill 采用**“结构化科学 IR + 可组合多工具链 + 10 项视觉质检闭环”**架构（而非单一僵硬 DSL），既能让 Agent 高效生成出版级可编辑图稿，又能在面对复杂生物机制图或特异原稿时平滑切换为原生分层 SVG 并复用全套导出与质检管线：

| 模块 | 核心职责 | 相对基础方案的实质改进 |
| --- | --- | --- |
| `source_inspector.py` | 多格式原始材料读取与预渲染 | 一次命令解析 `/input` 下的 PDF（含图注提取 + 150 DPI 整页预览）、SVG 结构树、CSV/TSV/XLSX（自动标出未缓存公式避免误画为 0）、DOCX 与 `case.json`。 |
| `diagram_builder.py` + `routing.py` | 双模式出版级分层 SVG 引擎 | **装置模式**：14 类仪器矢量图标、参数徽章、端口方向校验、7 种色盲安全双编码流向（颜色+线型+箭头，含无向/双向/抑制/回流/废气）、避障正交 A* 路由 + 平行线车道分离。<br>**路线图模式**：阶段泳道、编号步骤卡、菱形决策分支、里程碑横幅、中英文自动换行与缺省坐标自动排布。 |
| `svg_editor.py` | 保真式 SVG 手术编辑与视觉 Diff | 完整支持嵌套 `<tspan>` 与含引号/`url()` 的 CSS `style` 局部修改；支持声明 `preserve_ids` 对未改动锚点做 C14N 字节级保真校验；自动生成 **`Before \| After \| Highlighted Diff`** 三联对比图。 |
| `font_utils.py` + `render_export.py` | 字体自动探测与多后端高保真导出 | 通过 `fc-list`/系统字体库自动构建真实存在的 CJK+Latin 字体栈；按 `inkscape → rsvg-convert → cairosvg → pymupdf` 优先级自动降级导出指定物理宽（mm）矢量 PDF 与高 DPI PNG，并记录字体嵌入和 SHA-256 哈希。 |
| `visual_qa.py` | 10 项自动视觉与结构质检 | 自动检查唯一 ID、可编辑 `<text>`、CJK 感知文字重叠矩阵、画布越界、WCAG 文本对比度、PDF 物理尺寸与必填标签、PNG 非空白与边缘 2px 裁切墨迹密度，返回可定位修复的 JSON 报告。 |
| `provenance_audit.py` | 证据溯源与 `result.json` 契约校验 | 支持 PDF 页码/文字/`box_pt` 视觉裁切、SVG ID、文本行号、XLSX 单元格、DOCX 段落/表格溯源；同时校验 `/app/output/result.json` 是否严格符合 `/input/case.json` 的 `output_contract` 与 `case_id`。 |

---

## 3. 好效果：本地可复现正对照 + 负对照验证

本地通过 `self_test.py` 对五组场景完成端到端实测验证（**注：均为独立合成教学示例，不代表也不冒充平台正式案例测试分数**）：

1. **多单元实验装置图生成**（`examples/apparatus_example.json`）：包含气液进料罐、计量泵、单向/控制阀、催化反应器、在线传感器、PLC 控制器、热交换与尾气处理，涵盖物料流、能量流、控制信号、回流、废气和无向关联 6 类双编码连线与自动避障正交布线，导出 170 mm 矢量 PDF 与 300 DPI PNG，10 项视觉 QA 全部通过。
2. **多阶段技术路线图生成**（`examples/roadmap_example.json`）：4 阶段泳道（支持中文与科学单位）、编号步骤卡、菱形质检决策分支、并行实验支路与不合格反馈回流，自动布局 + 导出 + 视觉 QA 全部通过。
3. **保真式 SVG 手术编辑**（`examples/edit_example.json`）：在含 `<tspan>` 与复杂 CSS `style` 的起始 SVG 上完成标签与样式定向修改、新增注释层，校验 2 个未改动锚点 C14N 字节一致，并生成 `Before | After | Diff` 对比图。
4. **契约与溯源校验**：校验合成 `case_example.json` 的 `output_contract`、全部产出文件存在性与 SHA-256 哈希。
5. **5 项负对照拦截测试**（均按预期报错拒绝）：
   - 反向端口连接（从 `in` 端口流出有向边）→ 拦截；
   - 严格模式原文引文不匹配 → 拦截；
   - SVG 编辑旧值前置条件不符 → 拦截；
   - 破坏 `result.json` 的 `case_id` / 缺失必填契约字段 → 拦截；
   - 人工构造重叠文字与缺失必填标签的 SVG → `visual_qa.py` 准确报出错误/告警。

---

## 4. 环境依赖与一键复现

- **运行环境**：Python 3.10+；核心构图与路由仅用标准库；导出、编辑与多格式解析使用 `PyMuPDF`、`lxml`、`Pillow`（可选：`openpyxl`、`python-docx`；外部渲染器优先自动调用环境中已安装的 `inkscape` / `rsvg-convert` / `cairosvg`）。
- **安装命令**（若离线环境已预装则直接使用 `environment/resources.yaml` 中的工具）：
  ```sh
  python3 -m pip install pymupdf lxml pillow openpyxl python-docx
  ```
- **一键运行完整自测**（在 Skill 根目录执行）：
  ```sh
  python3 self_test.py ./selftest_out
  ```

---

## 5. 已知边界与诚实限制

- 自动化脚本负责结构合法性、像素/物理尺寸、字体覆盖、重叠/裁切与契约完整性检查，**不替代执行者对科学含义和原图视觉细节的人工/视觉复核**。
- 对于高度特异的生物解剖/显微结构图、复杂三维透视装置或含自定义滤镜的外部 AI/SVG 原稿，建议结合 `SKILL.md` 中的 Path C 使用原生分层 SVG 或环境预装专业编辑器绘制，再统一走 `render_export.py` + `visual_qa.py` + `provenance_audit.py` 完成导出与验收。
- 若运行环境未安装中文字体且仅有 PyMuPDF 渲染器，中文 PDF 字体嵌入能力受限于系统字体配置，脚本会明确输出字体列表与告警以便及时调整。
