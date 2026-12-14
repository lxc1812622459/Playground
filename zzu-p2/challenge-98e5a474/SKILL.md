---
name: scientific-schematic-studio
description: "Source-grounded scientific schematic generation and surgical editing Skill: multi-panel conceptual/structural diagrams, layered cross-sections, inset magnification callouts, calibrated scale bars, 7 dual-encoded relationship types (causal/sequence/transport/feedback/inhibits/association/bidirectional), resilient <tspan>/CSS SVG editing with visual diff, multi-backend PDF/PNG export, and 10-gate visual QA."
---

# Scientific Schematic Generation & Editing Studio

This Skill guides the agent from primary research materials (`/input/case.json`, `task.md`, PDFs, tables, or existing SVGs) to **publication-grade, fully editable layered SVG schematics**, **verified vector PDF & 300 DPI PNG exports**, and a **contract-compliant `/app/output/result.json`** with complete element-to-source provenance.

All helper scripts live in `/skills/weekly-skill` (`$S`).

---

## 5-Phase Execution Protocol (64-Turn / 900s Budget Discipline)

### Phase 1 — Contract & Primary Source Inspection (Turns 1–4)
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml`.
2. Inventory ALL input files and render PDF pages at 150 DPI so you visually confirm spatial hierarchy, arrows, insets, scale bars, and captions:
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/font_utils.py" --cjk
   ```
3. Write an **Acceptance Checklist** in `/app/work/checklist.md`: `case_id`, exact `output_contract` schema/paths, required panels/entities/relations, physical `width_mm` & `dpi`, language, scale-bar calibration status, and requested edits vs preserved properties.

### Phase 2 — Grounded Entity–Hierarchy–Relationship Extraction (Turns 5–8)
- **Separate Spatial Containment, Temporal Order, Causal Action & Undirected Association**:
  - Use named `panels` (bold `A`, `B`, `C`) and layered `stacks` for spatial containment and multi-layer cross-sections.
  - Use `insets` (dashed zoom box + dotted projection rays) for local magnification views, keeping orientation consistent.
  - Use 7 distinct dual-encoded link styles: `causal`, `sequence`, `transport`, `feedback`, `inhibits` (T-bar), `association` (dashed, **no arrowhead**), `bidirectional`.
  - **Physical dimension & comparison discipline**: control vs experimental groups share size/axis encoding; NEVER share one color scale across quantities with different physical units/dimensions.
  - **Calibrated scale bars**: include `scale_bars` ONLY when real calibration (`value`, `units`, `canvas_units_per_unit`, `calibration_note`, `source`) exists; otherwise state clearly `"Schematic — not to physical scale"` and omit scale bars!
  - Record missing/ambiguous relationships honestly in `uncertainties`—never invent unverified links or numbers.

### Phase 3 — Author or Surgically Edit Editable Vector Schematic (Turns 9–18)
**Save real working SVG + PDF + PNG deliverables under `/app/output` early (by ~Turn 16)**, then refine.

- **Path A — New Multi-Panel / Cross-Section / Conceptual Schematic (`schematic_builder.py`)**:
  ```sh
  python3 "$S/schematic_builder.py" /app/work/schematic_plan.json /app/output/<stem>.svg
  ```
  Generates cleanly layered SVG (`layer-panels`, `layer-stacks`, `layer-links`, `layer-nodes`, `layer-insets`, `layer-callouts`, `layer-edge-labels`, `layer-scale-bars`, `layer-legend`, `layer-footer`) + `.sources.json` provenance.
- **Path B — Surgical Source-Preserving Edit of Supplied SVG (`svg_editor.py`)**:
  1. Inspect IDs, `<text>`/`<tspan>`, styles, and layers: `python3 "$S/svg_editor.py" inspect /input/<source>.svg`
  2. Patch ONLY authorized edits while checking untouched anchor IDs (`preserve_ids`):
     `python3 "$S/svg_editor.py" patch /input/<source>.svg /app/work/edit_spec.json /app/output/<stem>.svg` (pass `--allow-geometry` only when geometry/topology edits are explicitly requested).
  3. Generate `Before | After | Diff` visual comparison strip: `python3 "$S/svg_editor.py" diff /app/work/before.png /app/output/<stem>.png /app/work/diff_preview.png`.
- **Path C — Bespoke Scientific / Biological Artwork (`figure03`)**:
  For specialized cellular/anatomical geometry beyond panel/stack primitives, author clean layered SVG directly using installed fonts (`font_utils.py`), unique `id`s, `<desc>` provenance, and real `<text>` nodes, then run Phases 4–5 unchanged.

### Phase 4 — Multi-Backend Export & 10-Gate Visual QA Loop (Turns 19–26)
1. Export vector PDF + high-DPI PNG from the exact final SVG (`inkscape → rsvg-convert → cairosvg → pymupdf`):
   ```sh
   python3 "$S/render_export.py" /app/output/<stem>.svg --width-mm 175 --dpi 300 --out-json /app/work/export_report.json
   ```
2. Run 10-gate automated visual & structural QA:
   ```sh
   python3 "$S/visual_qa.py" /app/output/<stem>.svg --width-mm 175 --dpi 300 --label "<Key Label 1>" --label "<Key Label 2>"
   ```
3. **Inspect the actual rendered PNG** (and `diff_preview.png` for edits) for occlusion, leader-line clarity, arrow direction, unit spelling, legend consistency, and glyph rendering. Fix and re-verify.

### Phase 5 — Provenance Audit & `result.json` Contract Lock (Turns 27–32)
1. Verify evidence locators: `python3 "$S/provenance_audit.py" evidence /app/work/evidence.json /input`
2. Write `/app/output/result.json` with exact `case_id`, original `output_contract` fields/paths, honest status, evidence mapping, and uncertainties.
3. Validate contract & files: `python3 "$S/provenance_audit.py" contract /input/case.json /app/output/result.json <artifacts...>`

---

## Minimal Self-Test

Dependencies: Python 3.10+, `PyMuPDF`, `lxml`, `Pillow` (optional: `openpyxl`, `python-docx`, `inkscape`/`rsvg-convert`/`cairosvg`).
```sh
python3 "$S/self_test.py" /app/work/selftest_schematic
```

## 本版核对方法

有标定材料时在 scale_bars 每项填写 reference。pixels 表示标定跨度的原始像素数，distance 与 units 表示实际距离和单位，resize 表示缩放后的画布长度与原始像素长度之比。示例中 24 像素对应 100 nm，等比缩放为 1 时 200 nm 标尺应长 48 个画布单位。对照测试故意将比例系数加倍，校验成功拦截。缺少原始标定时不得声称已独立核验。

以上对照采用本地合成数据，正式评测由平台独立完成。

## 导出后逐页检查

运行 python render_review.py 成品.pdf，或查看导出报告 render_review。按页码和坐标复查越界、缺字、文字重叠和后绘制图片遮挡。遇到 review 时对照 PNG 核实，修复后重导。无可检索文字时人工逐项核对标签。no_flags 仅代表未触发几何检查，仍需核查数据和视觉效果。

### 分段文字编辑

局部修改先定位 id，记录原文和 preserve_ids，修改后检查差异图。保留上下标、单位及样式。跨格式的替换应分开指定各 tspan，已有独立纵坐标的多行文本可按原行数逐行替换。

## 交付前复核

按工作单填写 result.json 后运行 python preflight.py /input/case.json /app/output/result.json。artifacts 内的文件会自动核对；其他位置的交付物在命令末尾逐个追加相对路径。缺文件、打不开或合同字段错误时，修正后重跑。若状态为 review，逐项核实 manual_review。valid 仅指已实现的检查通过，另需核对自然语言要求、图文可读性和原始证据。文件哈希只证明文件身份。
