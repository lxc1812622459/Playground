# 学术 PPT 生成与编辑

## 好任务

先判定新建、增页还是局部编辑。编辑从真实起始稿复制，按页号、shape_id、原文锁定唯一目标；跨 run 替换保留前后字符样式。未点名的页面与对象保留。对图表变化比对嵌入工作簿、坐标轴和图例；用 Office 原生图表编辑器处理复杂变更。新增页复用原稿母版与版式。逐项记录修改前后值、未变对象、页号与来源，并比较受保护页的前后渲染。

## 好作品

1. **原始材料与模板巡检（`source_inspector.py` / `template_inspector.py` / `font_utils.py`）**：一键清点输入 PDF（自动渲染 150 DPI 预览与图框坐标）、CSV/XLSX（标出未缓存公式）、模板母版/版式/占位符和本机已装中英文字体。
2. **模板继承、局部编辑与自适应排版（`deck.py` / `layout_fit.py` / `deliver.py`）**：从真实起始稿或目标模板构建，新建整稿时自动清空模板示范页与残留空占位框、写入中文字体 `a:ea`、支持缺失占位符 `box_ratio` 兜底；局部编辑按页号、`shape_id`、表格 `cell:[row,col]` 精准替换并校验未点名页面的 XML C14N 不变；`layout_fit.py` 维持标题/正文/表格可读字号阶梯。
3. **证据绑定、事实校验与高清验收（`evidence.py` / `fact_check.py` / `render_review.py` / `preflight.py`）**：每页绑定 `evidence` 原文定位与 220 DPI `crop_ref` 原图裁切；`fact_check.py` 拦截数字边界误匹配、正负号写反和表格值抄错；`deliver.py` 导出可编辑 `.pptx`、`.pdf`、**150 DPI** 逐页 PNG、整册 `contact_sheet.png` 与 `slides.audit.json`，再经 `render_review.py` 几何复查与 `preflight.py` 合同前检收口。

## 好效果

本地合成案例与正负对照均可复跑（见 `example.py`、`examples/`、`README.md` 与 `CHECKS.md`）：覆盖跨格式 run 局部替换、原生表格单元格精准修改、未修改页 XML C14N 保护、150 DPI 预览 + `contact_sheet.png` 渲染、`fact_check.py` 数值边界/负号拦截、`render_review.py` PDF 越界/重叠/图片遮挡检查与 `preflight.py` 合同校验。正式三例上的质量、效率及相对基础 Agent 的增益由平台独立评测。

## 本版核对方法

在 edits 中为原生表格添加 cell:[行,列]，从 0 开始计数，同时给出 shape_id、before 和 after。合并区域使用左上角单元格。示例同时更正跨格式标题与表格第二列，保存后重读表格，确认示例值从 21 mg 变为 12 mg。原始文件另存。

以上对照采用本地合成数据，正式评测由平台独立完成。
