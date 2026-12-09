# 学术 PPT 模板与格式适配

## 好任务

同时清点来源稿与目标模板，记录页面比例、每个母版的版式、占位符、页脚和字体。目标模板为 base，按语义给每个来源页指定 layout，用 transfer 将文字段落层级、图片和备注映射到目标占位符；保留来源页顺序并记录省略的装饰形状。原生表格、公式、动画及图表改用支持对象的 Office 编辑器保真迁移。逐页核对源稿中的图号、单位、数值、标注及脚注，适应 4:3/16:9 时保持图像比例。

## 好作品

从材料生成 job.json。调用 `python deliver.py JOB_JSON MATERIAL_ROOT OUTPUT_DIR`。脚本位置为 /skills/weekly-skill，JOB_JSON 可放 /app/work。base 指向真实起始稿或指定模板；inspect 命令见下。先写案例要求的文件名及结果契约。来源采用 evidence 字典；文本用行范围和逐字引文，PDF 用页码和引文，图形区域用 page、box_pt（PDF 点，左上原点）及 observation，来源稿可用 page、shape_id、quote。pages[].sources 引用该字典键，claim 是页面对应主张。pages[].required_labels 是渲染后必须可读的原文片段，每页至少选择关键数值、图号或术语做人工核对。fields[].crop_ref 可直接嵌入真实 PDF 图框。transfer 格式见随附示例构造器；起始稿局部编辑使用 page 和 edits。页数、计时、来源、备注、模板及实物预览均可独立检查。

交付 slides.pptx、slides.pdf、每页 PNG、slides.audit.json；按工作单实际文件名整理。先生成原生 PPTX，若渲染失败它和 pending 审计仍在。可用系统提供的替代渲染器补导。脚本检查可读标签、页数与空白页，仍须打开各页 PNG 检查遮挡、字体替换及图例裁切。源图无法提取时保留可核实结论并说明缺图。工作单要求大纲、讲稿或 Q&A 独立交付时，从已核对的 pages 展开并存成工作单指定文件。

## 好效果

本地合成案例可复跑。例子和逐项预期见 example.py 和 CHECKS.md。对照方式是保持同一输入，仅改错一个来源摘录，检查工具能否识别。正式三例上的质量、效率及相对基础 Agent 的增益由平台评分。

## 本次改进及复核范围

先按语义把来源页 shape_id 映射到目标版式占位符。若为嵌入 Excel 的自包含 PowerPoint 图表，transfer 可复制图表定义及工作簿并放入目标容器，支持继续编辑系列数据。目标母版负责主题继承。外链工作簿或自定义样式关系较多时使用案例原生编辑器。验收时分别检查母版关系、图表是否仍可编辑、源数据、原图图例/轴及页脚；实际版面仍须打开渲染预览核实。

对于 Word 来源可用 locator={"paragraph":1} 或 {"table":1,"row":1,"column":1}（正文段落或表格 XML 单元，从 1 起）；Excel 使用 {"sheet":"实际表名","cell":"B3"} 并提供实际引文。Excel 读取需要 openpyxl。带有未缓存公式的空单元格须从原工作簿核实。 对需逐字核对的事实可用 pages[].facts=[{"literal":"12 mg","source":"E1"}]，指向真实来源并替换示例数值；导出后逐页在 PDF 与定位引文中查验。图中像素内的文字另行目视核对。

实际固定案例及白板增益由平台运行。公开目录见 GITHUB_URL.txt。
