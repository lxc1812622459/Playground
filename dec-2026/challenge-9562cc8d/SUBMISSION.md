# 科研数据可视化（`challenge-9562cc8d`）

## 好任务

本 Skill 面向“科研数据可视化”场景：从真实科研数据表（CSV/TSV/XLSX/SQLite）出发，完成口径核查（缺失值/异常值/未缓存公式识别）、图型选择、色盲友好与灰度可辨编码、误差线/显著性/图注生成，并按期刊规格导出分层可编辑 SVG、矢量 PDF 与 300 DPI PNG，同时保留可复跑的计算与来源记录。

## 好作品

- `SKILL.md`：精简中文执行协议，覆盖材料清点、图型与编码规范、一键交付命令、目视精修与 `preflight.py` 合同锁死。
- `deliver_figure.py`：一键交付入口，串联 `chart_engine.py`（Nature/Science 预设、Okabe-Ito 色板、分段发散色标、误差棒与置信带）→ `render_export.py`（SVG/PDF/300 DPI PNG）→ `render_review.py`（PDF 越界/缺字/文字重叠复查）→ `chart_qa.py`（数据-图形一致性核验）。
- `source_inspector.py`、`font_utils.py`、`provenance_audit.py`、`preflight.py`、`self_test.py`、`examples/`：完整巡检、字体发现、溯源与自测套件。

## 好效果

已通过本地 `self_test.py` 正负对照测试及 `deliver_figure.py` 端到端出图与 `render_review`（`no_flags`）验证。正式三例上的相对基础 Agent 增益由平台统一评测。
