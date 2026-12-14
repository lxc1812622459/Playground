---
name: academic-ppt-template-adapter
description: "Execute 学术 PPT 模板与格式适配 work orders with true template master/layout/theme XML inheritance, 4:3/16:9 multi-object migration, zero-stretch figure fitting, slides 1..N batch consistency, 150 DPI PDF+PNG contact-sheet rendering, and automated QA."
---

# 学术 PPT 模板与格式适配

## 1. 先清点工作单、目标模板与源材料（前 4 轮）

1. 读取 `/input/case.json`、`/input/task.md` 和 `environment/resources.yaml`，确认真实 `case_id`、输出文件名、目标页数、受众、时长、宽高比（`16:9` / `4:3`）、语言及 `output_contract` 字段。
2. 一键清点源材料（150 DPI 渲染 PDF 页面并标出未缓存 Excel 公式）、目标模板（母版/版式/占位符 `idx`/主题色/主题字体）及本机可用中英文字体：
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/template_inspector.py" /input/<target_template.pptx> --out /app/work/template_spec.json
   python3 "$S/font_utils.py" --cjk
   ```

## 2. 模板忠实套用与整册批量一致规范（核心评分项）

- **真实继承模板 XML（禁止套空白页假装套模板）**：`deck_plan.json` 的 `base` 必须指向实际目标模板 `.pptx`，逐页通过 `layout: [master_idx, layout_idx]` 映射到语义匹配版式（封面→Title Slide、正文/图表→Two Content / Title & Content / Picture with Caption）。模板自带的示范页在新建整稿时会自动清空（`base_slides_cleared`），并自动清理残留空占位框。
- **4:3 → 16:9 多对象安全迁移（`transfer`）**：
  - 将起始稿迁入目标模板时，按页指定 `transfer: {"file": "<starting.pptx>", "page": N}`。自动模式会在目标正文占位区内为多余对象划分无重叠网格并保留母版栏间距；含组合对象或需精准跨栏时显式写 `transfer.map`。
  - 保留原生表格（含合并单元格与主题 `accent1` 表头）、原生嵌入图表（`native_chart.py`）和演讲备注，未迁移装饰元素如实记入 `omissions`。
- **字体可读性与防拉伸**：
  - 正文字号底线 **≥ 11 pt**（严禁把整段论文硬塞进文本框压成 7–8 pt）；文字超长时精简为 3–5 条口语化要点或合理拆页。
  - 图片与 250 DPI PDF 裁切图（`crop_ref`）强制等比缩放（`contain`，0% 拉伸变形）；多图并排使用 `images` 网格并配居中图注。
  - 自动核对本机已装字体，若模板 Windows 字体在 Linux 容器缺失则自动切到清晰无衬线/CJK 字体并如实记录 `font_substitutions`。
- **整册 1..N 批量一致性（禁止只修前 3 页）**：统一设置 `footer_text`、`slide_numbers: true`、`skip_cover_footer: true`、统一字号阶梯与标题位置，覆盖**从封面到结论的每一页**。

## 3. 一键生成、渲染与全链路质检（约第 16 轮前产出首版成稿）

写好 `/app/work/deck_plan.json`（每页含 `claim`、`sources`、`required_labels`、`notes`），运行**一键交付命令**完成建稿 + 导出 PDF/150 DPI 逐页 PNG/`contact_sheet.png` + PDF 几何复查 + 12 项模板/批量一致性 QA + 数值边界核对：
```sh
python3 "$S/deliver_template.py" /app/work/deck_plan.json /input /app/output/<slides.pptx> --template /input/<target_template.pptx>
```
- **预算与直接编辑兜底（64 轮 / 900 秒）**：若遇到极复杂的合并表格或特殊版式导致 `deck_plan.json` 难以表达，不要把轮次耗在硬凑脚本格式上——直接用 `python-pptx` 在真实目标模板上完成该页修改，再跑 `ppt_render.py`、`render_review.py` 和 `ppt_qa.py`。

## 4. 目视精修与合同锁死

1. **必须打开 `contact_sheet.png`（查全册一致性）和关键页 PNG（查细节）目视核验**：确认每一页母版风格、标题对齐、页脚页码、图表比例、坐标轴可读性和中文字体均无越界/遮挡；有问题立刻修正并重跑 `deliver_template.py`。
2. 写出符合 `/input/case.json` 原始 `output_contract` 的 `/app/output/result.json`（含真实 `case_id`、模板继承记录、逐页证据映射、字体替换记录、渲染状态与诚实的 `uncertainties`）。
3. 交付前运行合同与文件完整性复核：
   ```sh
   python3 "$S/preflight.py" /input/case.json /app/output/result.json
   ```

## Execution contract

1. Read `/input/case.json` and `/input/task.md` before planning. Inventory actual input files and `environment/resources.yaml`. Extract exact deliverables, allowed changes, slide count, aspect ratio, and `output_contract` fields.
2. Work in `/app/work`. Write provisional real deliverables to `/app/output` early, then revise after inspecting rendered PNGs. Never edit `/input` in place.
3. Preserve real template master/layout inheritance and accurate source locators. Distinguish `missing` material, `uncertain` interpretation, and `failed` rendering honestly; never fabricate numbers or charts.
4. End with `/app/output/result.json` matching exact `case_id` and `output_contract` fields/paths under `/app/output`.

## 自测

```sh
python3 "$S/self_test.py" /app/work/selftest_ppt
```
