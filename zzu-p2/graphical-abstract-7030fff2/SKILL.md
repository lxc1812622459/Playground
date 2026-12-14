---
name: graphical-abstract-studio
description: "Deterministic, publication-grade Graphical Abstract Skill: Problem -> Method -> Quantitative Results -> Takeaway visual narrative engine with journal aspect presets (Nature/Elsevier/ACS/Cell), embedded source-bound KPI cards and mini bar charts, grayscale/colorblind-safe visual hierarchy, surgical SVG editing with diff strips, multi-backend PDF/PNG export, and 10-gate visual QA."
---

# Scientific Graphical Abstract Studio

This Skill guides the agent from primary research materials (`/input/case.json`, `task.md`, paper PDFs, data tables, or supplied SVGs) to a **single-page, deterministic, fully editable Graphical Abstract SVG**, **verified vector PDF & 300 DPI PNG exports**, and a **contract-compliant `/app/output/result.json`**.

All helper scripts live in `/skills/weekly-skill` (`$S`).

---

## 5-Phase Execution Protocol (64-Turn / 900s Budget Discipline)

### Phase 1 — Contract, Aspect Ratio & Source Inspection (Turns 1–4)
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml`.
2. Inventory ALL primary materials and render PDF pages at 150 DPI so you verify exact figures, mechanisms, numbers, and units:
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/font_utils.py" --cjk
   ```
3. Build an **Acceptance Checklist** in `/app/work/checklist.md`: `case_id`, exact `output_contract` fields/paths, target journal aspect ratio (`nature_ga` 16:9 / `elsevier` 5:2 / `acs_toc` / `cell_square` 1:1) & `width_mm`/`dpi`, language, what MUST appear on the canvas vs what stays in the caption/notes, and edit vs create scope.

### Phase 2 — Visual Narrative Distillation (Problem → Method → Results → Takeaway) (Turns 5–8)
- **Panel-to-Point Mapping**: Distill the paper into **3 or 4 crisp left-to-right visual stages**—NEVER paste abstract paragraphs onto a Graphical Abstract!
  1. **Problem / Challenge**: One visual bottleneck with concrete baseline context.
  2. **Method / Mechanism**: 2–3 concise visual mechanism steps showing *how* the design works.
  3. **Key Quantitative Results**: Headline **KPI cards** (`94.2%`, `3.4×`, `p<0.001`) + an embedded **source-bound quantitative mini-chart** (`mini_chart`) whose bar lengths strictly reflect real primary data.
  4. **Takeaway Banner**: One bold concluding sentence spanning the bottom (plus honest scope/limitation logged in `uncertainties`).
- **Colorblind- & Grayscale-Print-Safe Encoding**: Distinct stage numbers (`1`, `2`, `3`, `4`), luminance-separated tones, and explicit text/unit labels so meaning survives monochrome printing.

### Phase 3 — Deterministic Editable SVG Authoring or Surgical Editing (Turns 9–18)
**Save real working SVG + PDF + PNG deliverables under `/app/output` early (by ~Turn 16)**, then refine.

- **Path A — New Graphical Abstract (`ga_builder.py`)**:
  ```sh
  python3 "$S/ga_builder.py" /app/work/ga_plan.json /app/output/<stem>.svg
  ```
  Produces byte-reproducible layered SVG (`layer-background`, `layer-stages`, `layer-transitions`, `layer-content`, `layer-takeaway`) + `.sources.json` provenance linking every stage, node, KPI, and mini-chart back to primary sources.
- **Path B — Surgical Source-Preserving Edit of Existing SVG (`svg_editor.py`)**:
  1. Inspect IDs/`<text>`/`<tspan>`/styles: `python3 "$S/svg_editor.py" inspect /input/<source>.svg`
  2. Patch cleanly with `preserve_ids`: `python3 "$S/svg_editor.py" patch /input/<source>.svg /app/work/edit_spec.json /app/output/<stem>.svg`
  3. Build `Before | After | Diff` comparison strip: `python3 "$S/svg_editor.py" diff /app/work/before.png /app/output/<stem>.png /app/work/diff_preview.png`
- **Path C — Bespoke Visual Illustration (`figure03`)**:
  When a case requires custom molecular/cellular/device art, author clean layered SVG directly using installed fonts (`font_utils.py`), unique `id`s, `<desc>` source locators, and real editable `<text>`, then run Phases 4–5 unchanged.

### Phase 4 — Multi-Backend Export & 10-Gate Visual QA Loop (Turns 19–26)
1. Export vector PDF + 300 DPI PNG from the exact same SVG:
   ```sh
   python3 "$S/render_export.py" /app/output/<stem>.svg --width-mm 175 --dpi 300 --out-json /app/work/export_report.json
   ```
2. Run 10-gate visual & structural QA (`visual_qa.py`):
   ```sh
   python3 "$S/visual_qa.py" /app/output/<stem>.svg --width-mm 175 --dpi 300 --label "<Key Metric>" --label "<Core Concept>"
   ```
3. **Inspect the actual rendered PNG** at thumbnail & print size (a Graphical Abstract must remain instantly legible even at journal ToC thumbnail size!). Fix any dense text, overlap, or contrast issue and re-verify.

### Phase 5 — Provenance Audit & `result.json` Contract Lock (Turns 27–32)
1. Verify evidence locators: `python3 "$S/provenance_audit.py" evidence /app/work/evidence.json /input`
2. Write `/app/output/result.json` matching exact `case_id` and `output_contract`, with source locators, reproducibility SHA-256, and honest `uncertainties`.
3. Validate contract & files: `python3 "$S/provenance_audit.py" contract /input/case.json /app/output/result.json <artifacts...>`

---

## Minimal Self-Test

Dependencies: Python 3.10+, `PyMuPDF`, `lxml`, `Pillow`.
```sh
python3 "$S/self_test.py" /app/work/selftest_ga
```

## 本版核对方法

同一单位下的正负值共用零线，条长与绝对值成正比，零值只保留标注。每行可用 source 补充单独的数据出处。对照输入 0、−3、6，零值条长为 0，负值在零线左侧。图框空间不足时扩大面板或精简行数。

以上对照采用本地合成数据，正式评测由平台独立完成。

## 导出后逐页检查

运行 python render_review.py 成品.pdf，或查看导出报告 render_review。按页码和坐标复查越界、缺字、文字重叠和后绘制图片遮挡。遇到 review 时对照 PNG 核实，修复后重导。无可检索文字时人工逐项核对标签。no_flags 仅代表未触发几何检查，仍需核查数据和视觉效果。

### 分段文字编辑

局部修改先定位 id，记录原文和 preserve_ids，修改后检查差异图。保留上下标、单位及样式。跨格式的替换应分开指定各 tspan，已有独立纵坐标的多行文本可按原行数逐行替换。

检查 bar_values 的原始值、单位和来源。长说明按版面换行，放不下时精简措辞或调整画布，保留原始数字、统计条件和限制。

## 交付前复核

按工作单填写 result.json 后运行 python preflight.py /input/case.json /app/output/result.json。artifacts 内的文件会自动核对；其他位置的交付物在命令末尾逐个追加相对路径。缺文件、打不开或合同字段错误时，修正后重跑。若状态为 review，逐项核实 manual_review。valid 仅指已实现的检查通过，另需核对自然语言要求、图文可读性和原始证据。文件哈希只证明文件身份。
