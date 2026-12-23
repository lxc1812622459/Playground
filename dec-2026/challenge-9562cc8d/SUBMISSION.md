# 科研数据可视化（`challenge-9562cc8d`）

## 好任务

本 Skill 面向“科研数据可视化”全链路任务：从真实科研数据表或 SQLite 数据库（如 UCI 多维观测集、分组实验表）出发，完成字段与数据质量剖析（缺失值、重复行、IQR 异常值、未缓存公式）、可解释的图型选择（给出推荐理由与规避反例）、统计检验与误差口径标注、色盲友好及灰度打印可辨编码、独立可读图注（`caption.md`）生成，以及符合期刊栏宽与 ≥300 DPI 的矢量 SVG/PDF/PNG 出版级导出。

## 好作品

- `SKILL.md`：精简中文执行协议，覆盖 SQLite/CSV 剖析、图型选型规则、双路径出图（配置模式 + 定制脚本模式）、彩色/灰度双图目视验收与合同锁死。
- `data_profiler.py`：原生支持 `.sqlite`/`.db`、`.csv`/`.tsv`、`.xlsx` 的一键数据质量与分布剖析工具（自动导出 SQLite 表为干净 CSV、检测缺失率/重复行/IQR 异常值并输出图型选型建议）。
- `sci_plotter.py`：支持直接读取 CSV/TSV/SQLite 生成出版级多面板图（`scatter` 含 OLS/Pearson/Spearman、`box_strip`/`violin_strip` 含抖动散点与 Kruskal-Wallis + Mann-Whitney BH-FDR 标注、`bar_ci` 含明确误差口径、`corr_heatmap` 零居中发散色标与自动反白字、`line_ci` 含误差带），使用 Okabe–Ito 色板 + 点形/线型双编码并自动生成独立可读 `caption.md`。
- `viz_deliver.py`：一键交付与质检工具，自动生成灰度打印预览 `*_grayscale.png`、校验 SVG 活文字与零位图嵌入、运行 `render_review.py` PDF 几何检查与有效 DPI 核验。
- `font_utils.py`、`render_review.py`、`provenance_audit.py`、`preflight.py`、`self_test.py`。

## 好效果

本地 `self_test.py` 使用合成 **SQLite 数据库**（含缺失值、重复行、异常值与多组连续/分类特征）验证了完整链路：`data_profiler.py` 准确识别表结构/缺失/重复/异常值，`viz_deliver.py` 成功生成 3 面板矢量 `figure.svg`（活 `<text>` 零位图）、`figure.pdf`（`render_review: no_flags`）、300 DPI `figure.png`、`figure_grayscale.png` 及独立 `caption.md`，并通过合同负对照拦截测试。正式三例表现由平台统一评测。
