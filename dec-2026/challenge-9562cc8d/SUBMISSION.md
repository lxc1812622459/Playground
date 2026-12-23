# 科研数据可视化（`challenge-9562cc8d`）

## 好任务

科研数据可视化并非“随便画张图”，而是从原始数据表或 SQLite 数据库出发，经过**数据质量剖析与口径确认 → 统计假设检验 → 可解释的图型与编码选择 → 独立可读图注与可复跑代码生成 → 色盲/灰度/单栏可读性与源数据一致性核验 → 期刊规格矢量与 300 DPI 导出**的完整证据链。任一环节失误（如未发现重复样本/偏态分布、跨量纲强行共轴、使用红绿不可辨色板、缺失单位与误差定义、导出字号过小或无法复跑）都会导致图件虽美观却不可投稿或结论失真。

## 好作品

本 Skill 提供端到端可执行、可复核的科研数据可视化工作流，核心组件如下：

- `SKILL.md`：中文执行协议，覆盖 SQLite/CSV/XLSX 剖析、图型选型规则（含正反例）、双路径出图（配置模式 + 定制脚本模式）、色盲/灰度/单栏目视精修与合同锁死。
- `data_profiler.py`：原生支持 `.sqlite`/`.db`（自动导出干净 CSV）、`.csv`/`.tsv`、`.xlsx`（检测未缓存公式）；自动识别缺失值、完全重复行及 1-based 行号、Tukey IQR 异常值、偏度/Shapiro-Wilk 正态性与跨特征量程倍数（>20× 触发量纲差异告警），并自动生成 `cleaning_log.json`（数据清洗规则日志）与 `chart_selection.md`（推荐图型、编码映射及明确弃用反例表）。
- `sci_plotter.py`：出版级多面板绘图引擎，支持 `box_strip`、`violin_strip`、`bar_ci`、`scatter`（含 OLS 拟合与 95% 置信带 + Pearson r/Spearman ρ/R² 智能避让标注）、`hist_kde`（直方图+KDE+中位数/均值+偏度/正态性）、`pca_biplot`（纯 NumPy Z-score 标准化 SVD-PCA + 95% 置信椭圆 + 载荷箭头）、`corr_heatmap`（0 居中发散色标与自动反白字）、`zscore_heatmap`（跨量纲分组标准化特征谱）、`line_ci`；采用 Okabe–Ito 色板叠加点形/线型双编码，自动生成独立可读 `caption.md`、完整统计表 `stats_summary.json` 以及可直接复跑的 `reproduce_plot.py`。
- `viz_deliver.py`：一键交付与出版级质检工具（`config` 与 `audit` 双模式），自动生成 `*_grayscale.png`、2×2 色觉障碍模拟检视图 `*_accessibility_sheet.png`（原图 | 灰度 | Deuteranopia | Protanopia）、`*_single_col_89mm.png`（89 mm 单栏可读性预览），并执行 PDF 实际字号与 89 mm 缩放字号审计、SVG 活文字/零嵌入位图校验、`render_review.py` 几何防重叠检测与源数据-图表数值一致性校验（输出 `viz_audit.json`）。
- `font_utils.py`、`render_review.py`、`provenance_audit.py`、`preflight.py`、`self_test.py` 及与引擎 100% 兼容的合成示例 `examples/`（`sample_materials.csv`、`viz_config_example.json`、`case_example.json`、`EXAMPLE_OUTPUT_GUIDE.md`）。

## 好效果

- 本地 `self_test.py` 在两组独立合成测试上验证通过：① 含缺失值、重复行、IQR 异常值及跨量纲特征的 **SQLite 数据库**（完整验证 `data_profiler.py` → `cleaning_log.json` / `chart_selection.md` → 5 类面板 `box_strip` / `scatter` / `hist_kde` / `pca_biplot` / `zscore_heatmap` / `corr_heatmap` → `reproduce_plot.py` 独立复跑 → `accessibility_sheet.png` / `single_col_89mm.png` / PDF 字号与源数据一致性审计 → `preflight.py` 正负合同对照）；② 直接运行 `examples/sample_materials.csv` + `examples/viz_config_example.json` 验证随包示例开箱可用。
- 正式三例与基础 Agent 对照结果由平台统一评测，不在本地伪造基准分数。
