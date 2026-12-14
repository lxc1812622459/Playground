# 科研数据图表生成与编辑 Skill（Source-Value Chart Studio）

## 1. 好任务：解决科研数据图表“画得像但不准、改不动、查不清”

科研数据图表不仅要满足 Nature/Science/Cell 等期刊的版面与字号要求，更核心的是**源数据可追溯与可编辑性**：

1. **图元与数据脱钩**：普通绘图脚本画完后无法反查哪根柱子、哪条误差线或热图单元格对应原始表格的哪一行、哪一列；
2. **隐蔽数据失真**：Excel 未缓存公式读成空值或误画为 0、柱状图截断零基线、误差线未标明 SD/SE/95% CI 含义；
3. **中英文与符号乱码**：默认字体缺少 CJK 字形导致中文轴标变方框，或负号显示异常；
4. **返修成本高**：仅输出栅格图或文字被转曲成路径，或改样式时破坏未改动图元与图例一致性。

---

## 2. 好作品：7 类科研图型 + 期刊预设 + 双向源数据溯源 + 12 项自动质检

| 模块 | 核心能力 | 相对基础方案的实质改进 |
| --- | --- | --- |
| `chart_engine.py` | 多面板科研数据图表引擎 | 支持 **7 类核心科研图型**（分组柱状图 `bar`、水平条形图 `barh`、带误差线/置信带 `shaded_error` 的折线图 `line`、散点图 `scatter`、箱线图+原始散点 `box`、小提琴图 `violin`、带数值标注与色条的矩阵热图 `heatmap`）；内置 **6 套期刊样式预设**（`nature` 183mm / `nature_single` 89mm / `science` / `cell` / `ieee` / `presentation`）、显著性括号标注、Okabe-Ito 色盲安全配色 + 双重纹理/线型编码；强制检测 Excel 未缓存公式与柱图截断基线；为每个数据图元与误差线写入精确 SVG `id`（如 `a-row-2`）并输出 `chart-sources.json`。 |
| `chart_qa.py` | 双向数据-图元一致性门禁 | 独立重读原始 CSV/TSV/XLSX 与最终 SVG/PDF/PNG，逐行比对每个图元值与误差上下界（误差容限 `1e-9`）、检查可编辑 `<text>`、物理宽度（mm）、必填标签与非空白渲染。 |
| `svg_editor.py` + `render_export.py` | 保真式 SVG 手术编辑与 Diff 对比 | 支持 `<tspan>` 与复杂 CSS `style` 局部修改、未改动锚点 C14N 校验、多后端导出及 `Before \| After \| Diff` 三联对比图。 |
| `font_utils.py` + `source_inspector.py` + `provenance_audit.py` | 字体自动发现、原料预检与契约核验 | 自动构建本机可用 CJK+Latin 字体链 + `axes.unicode_minus=False` 杜绝中文方框与负号异常；按 `/input/case.json` 校验 `/app/output/result.json`。 |

---

## 3. 好效果：本地正对照 + 5 项负对照实测

通过 `self_test.py` 完成全链路实测（**注：均为合成教学示例，不代表也不冒充平台正式三例基准分**）：

1. **正对照 1 — Nature 风格 3 面板组合图（分组柱图+显著性括号 / 箱线图+原始点 / 注释热图，含中文与单位）**：一次生成完全可编辑 SVG（`svg.fonttype='none'`）、183 mm 矢量 PDF 与 300 DPI PNG，独立校验全部 **34 个数据图元与误差线**与原始 CSV 误差 `< 1e-9`，`chart_qa.py` 全部 `pass`（0 errors / 0 warnings）。
2. **正对照 2 — 保真式 SVG 样式/标注手术编辑**：修改标题与图元样式并校验未改动锚点 C14N 一致，生成三联 Diff 图。
3. **5 项负对照精准拦截**：
   - 缺少误差线定义（`error_definition`）→ `chart_engine.py` 报错拒绝；
   - 柱状图截断零基线（`ylim: [20, 120]`）→ `chart_engine.py` 报错拒绝；
   - Excel 未缓存公式单元格（`=AVERAGE(A1:A3)` 无缓存值）→ `chart_engine.py` 精准定位工作表与单元格报错拒绝（绝不画成 0）；
   - 篡改 `chart-sources.json` 中的数据值 → `chart_qa.py` 立即检出数值不匹配；
   - 破坏 `result.json` 的 `case_id` → `provenance_audit.py` 报错拦截。

---

## 4. 一键复现与边界

- **依赖**：Python 3.10+，`matplotlib`、`PyMuPDF`、`lxml`、`Pillow`（可选 `openpyxl`）。
- **复现命令**：
  ```sh
  python3 self_test.py ./selftest_chart
  ```
- **边界说明**：本 Skill 保证源数据映射准确、期刊格式规范、可编辑矢量与双向核验闭环，不替代科研人员对统计假设检验方法合理性的科学判断；复杂自定义图型按 `SKILL.md` Path C 使用原生 Matplotlib 并沿用 `svg.fonttype='none'` 与 `chart_qa.py` 验收。

## 本版核对方法

运行 chart_qa.py 时同时核对源行号、横轴、分组、样本量和误差区间长度。若出现未匹配的 row 图元，应检查绘图与来源清单中是否残留旧数据。对照测试分别更换横轴和系列名、添加多余来源记录，三种错误均被识别。

以上对照采用本地合成数据，正式评测由平台独立完成。
