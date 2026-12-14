---
name: academic-ppt-template-adapter
description: "Template-faithful academic PowerPoint adaptation, creation, and batch-consistency skill: deep master/layout/theme/font inspection, 4:3/16:9 source-to-template migration preserving native charts/tables/notes, aspect-ratio-safe multi-figure layout, adaptive legibility guard, LibreOffice/PowerPoint PDF+PNG contact-sheet rendering, 12-gate deck QA, and output_contract provenance auditing."
---

# Academic PPT Template & Format Adapter

This Skill takes primary academic materials (papers, figures, tables, starting `.pptx` decks, and a target `.pptx` template) and delivers a **genuinely template-inherited, fully editable `.pptx`**, **verified PDF + slide PNGs + visual contact sheet**, **page-level evidence mapping**, and a **contract-compliant `/app/output/result.json`**.

All helper scripts live in `/skills/weekly-skill` (`$S`). Use them as composable engineering primitives—never flatten slides into screenshots, never dump unformatted paragraphs into blank slides, and never stop formatting after the first few slides.

---

## 5-Phase Execution Protocol (64-Turn / 900s Budget Discipline)

### Phase 1 — Contract, Template & Source Inspection (Turns 1–5)
1. Read `/input/case.json`, `/input/task.md` (or supplied paths), and `environment/resources.yaml`.
2. Inventory ALL input files (renders PDF pages at 150 DPI so you can read figure captions, numbers, and axes accurately) and deeply inspect the target template (plus any starting `.pptx` deck):
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/template_inspector.py" /input/<target_template.pptx> --out /app/work/template_spec.json
   python3 "$S/font_utils.py" --cjk
   ```
3. Build an **Acceptance Checklist** in `/app/work/checklist.md` before writing slides:
   - Exact `case_id`, all `output_contract` fields/types/filenames under `/app/output`.
   - Target slide count, audience, speaking duration budget (`max_seconds`), language, aspect ratio (`16:9` vs `4:3`), target master/layout names & placeholder `idx`s, theme colors (`accent1`, `dk1`), and theme fonts (Latin + EastAsian `ea`).
   - Never modify files in `/input`; work in `/app/work` and deliver final artifacts under `/app/output`.

### Phase 2 — Storyline, Page-to-Layout Mapping & Evidence Matrix (Turns 6–10)
Design a complete **Page Plan (`/app/work/deck_plan.json`)** covering EVERY slide from Cover to Conclusion:
- **True Master & Layout Inheritance**:
  - Open the **actual target template `.pptx`** as `base` so every slide inherits genuine XML `slideMaster` / `slideLayout` / theme colors / theme fonts.
  - Map each slide role explicitly to the matching template layout `[master, layout]`:
    - Cover (`title`) → Title Slide layout
    - Section / Agenda (`outline`) → Section Header or Title & Content layout
    - Method / Results with figure (`figure` / `results`) → Two Content / Comparison / Picture with Caption layout
    - Comparison / Table (`table`) → Title & Content or Title Only layout
    - Limitations & Conclusion (`conclusion`) → Summary / Title & Content layout
- **Content Fidelity & Conciseness**:
  - Every slide has one clear **claim** (`claim`), verified `sources` (pointing to real paper sections/pages/figures/tables/slides), `required_labels` (key numbers, units, figure IDs to verify in exported PDF), speaker `notes`, and optional `seconds`.
  - Keep bullets concise (typically 3–5 points per box, 1–2 lines each). Never paste raw multi-paragraph paper blocks and crush fonts to 7 pt!
  - Record missing/unverified figures or conflicting numbers honestly in `uncertainties`—never fabricate metrics or plot uncached Excel formulas as `0`.

### Phase 3 — Execute Template Adaptation, Creation, or Surgical Edit (Turns 11–20)
**Save a real working `.pptx` to `/app/output` early (by ~Turn 18)** so usable deliverables exist well inside the 900s budget, then visually inspect and polish.

Run the unified template adapter:
```sh
python3 "$S/deck_adapter.py" /app/work/deck_plan.json /input /app/output/<slides.pptx>
```

Choose the appropriate page mode per slide:
- **Path A — Source Deck → Target Template Migration (`transfer`)**:
  - Set `base` to the target template `.pptx` and add `transfer: {"file": "<starting.pptx>", "page": N}` on each page.
  - Provide explicit `map: [{"shape_id": ..., "idx": ...}]` (or omit `map` for automatic semantic role mapping). Unmapped decorative shapes/old footers are cleanly logged in `omissions` rather than crashing.
  - Automatically migrates: paragraph hierarchy with adaptive readable font sizing (`>= 11 pt`), images with **strict aspect-ratio containment (0% stretch)**, native tables (including merged cells & template `accent1` header styling), self-contained embedded Excel charts via `native_chart.py`, and speaker notes!
- **Path B — Paper / Research Materials → Target Template (`fields`)**:
  - Populate placeholders by `idx` (or safe `box_in` / `box_ratio` fallback when a template layout lacks a second placeholder):
    - `paragraphs`: supports hierarchy (`level`), alignment, adaptive font guard (`min_font_pt: 11.0`, never crushes readability; logs overflow warnings so you tighten text or split slides).
    - `crop_ref`: crops real PDF figures at 250 DPI from `evidence[key].locator.box_pt` with zero stretching.
    - `images`: lays out 2+ figures cleanly side-by-side with centered captions and consistent gap.
    - `table`: creates editable native PowerPoint tables styled with the template's `accent1` header color and zebra rows.
- **Path C — Surgical In-Place Edit of Existing Deck (`page` + `edits`)**:
  - Set `base` to the starting deck, specify `"page": N` and `"edits": [{"shape_id": ..., "before": ..., "after": ...}]` (with optional `"cell": [row, col]` for tables). Preserves run-level formatting and verifies all untouched slides stay XML C14N-identical!
- **Deck-Wide Batch Consistency (Slides 1..N)**:
  - Set `footer_text`, `slide_numbers: true`, `skip_cover_footer: true`, and `latin_font` / `cjk_font` (grounded in `font_utils.py` + template theme) so **every single content slide** has uniform typography, footer, page numbers, and margins—never just the cover and first 3 slides.
  - Set `speaker_sheet: true` when the task asks for a standalone script/outline/Q&A document.

### Phase 4 — Office Rendering, Contact Sheet & 12-Gate Batch QA Loop (Turns 21–28)
1. Render `.pptx` → `.pdf` + 150 DPI per-slide PNGs + multi-slide `contact_sheet.png`:
   ```sh
   python3 "$S/ppt_render.py" /app/output/<slides.pptx> /app/output --dpi 150 --out-json /app/work/render_report.json
   ```
   (Automatically uses `soffice`/`libreoffice` or Windows PowerPoint; if no renderer exists, preserves the native `.pptx` and reports `renderer_unavailable` honestly.)
2. Run the automated 12-gate template & batch-consistency audit:
   ```sh
   python3 "$S/ppt_qa.py" /app/output/<slides.pptx> --template /input/<target_template.pptx> --pdf /app/output/<slides.pdf> --png-dir /app/output --sources-json /app/output/<slides.sources.json>
   ```
   Checks: slide count, true master/layout inheritance, aspect ratio match, boundary clipping, shape-vs-shape overlap, CJK-aware text overflow & readability floor (`<10.5 pt` warning / `<9 pt` error), image stretch distortion (`>3%` error), title alignment & font/footer batch consistency across all slides, PDF page parity & required labels, and non-blank PNGs.
3. **Visually inspect `contact_sheet.png` (for whole-deck consistency) and individual slide PNGs (for detail)**. Fix any overlap, overflow, clipped chart legend, or font fallback issue in `deck_plan.json`, regenerate, and re-run `ppt_render.py` + `ppt_qa.py`.

### Phase 5 — Provenance Audit & `result.json` Contract Lock (Turns 29–34)
1. Verify evidence locators against `/input` (advisory by default; `--strict` for exact quote matching):
   ```sh
   python3 "$S/provenance_audit.py" evidence /app/work/deck_plan.json /input
   ```
2. Write `/app/output/result.json` using the **exact original field names, types, paths, and `case_id`** from `/input/case.json`'s `output_contract`, recording template inheritance, slide-level source mapping, font substitutions, render status, and honest uncertainties.
3. Validate contract & every referenced file under `/app/output`:
   ```sh
   python3 "$S/provenance_audit.py" contract /input/case.json /app/output/result.json <slides.pptx> <slides.pdf> ...
   ```

---

## Exception & Edge-Case Handling

| Condition | Required Action |
| --- | --- |
| Template lacks a needed layout or placeholder | Keep target template master, select nearest semantic layout, and place overflow figure/table into a clean safe `box_ratio` region without overlapping placeholders; record mapping in audit. |
| Text overflows placeholder at 11 pt | Do NOT shrink below 10.5–11 pt; tighten bullets to concise academic phrasing or split cleanly across two slides (respecting `slide_count` if fixed). |
| Template font missing on Linux/LibreOffice | Check `font_utils.py` and `render_report.json` PDF font table; pair clean installed CJK+Latin fallback (`Noto Sans CJK SC` / `DejaVu Sans`) and document exact font mapping in `result.json`. |
| Chart uses external linked Excel workbook | `native_chart.py` flags external links cleanly; use native Office or high-DPI vector/PNG fallback with explicit disclosure in `uncertainties`. |
| Office renderer unavailable or fails | Keep the verified editable `.pptx` and `.sources.json` under `/app/output`, record exact renderer error and `partial` preview status—never fabricate a PDF. |
| Complex layout/merged table blocks `deck_adapter.py` | Do NOT burn turns fighting schema mapping; adapt the slide directly with `python-pptx` preserving the target template's `slideMaster`/`slideLayout`, then run `ppt_render.py`, `render_review.py`, `ppt_qa.py`, and `preflight.py`. |

---

## Minimal Self-Test & Dependencies

Dependencies: Python 3.10+, `python-pptx`, `lxml`, `Pillow`, `PyMuPDF` (optional: `openpyxl`, `python-docx`, `LibreOffice` / `PowerPoint`). Run the programmatic positive + negative control suite (generates synthetic 16:9 template & 4:3 starting deck inside `out_dir`; no binary files are stored in the Skill package):
```sh
python3 "$S/self_test.py" /app/work/selftest_ppt
```
See `SUBMISSION.md` for full architecture, test coverage, and limits.

## 本版核对方法

使用 ppt_qa.py 时传入实际目标模板。逐页沿版式关系核对版式、母版和主题的 XML 内容。同名版式存在差异时，检查模板来源及授权的局部样式变动，再判断是否需要重排。对照测试只改变模板母版名称且保留版式名，检查器报告差异。

以上对照采用本地合成数据，正式评测由平台独立完成。

## 导出后逐页检查

运行 python render_review.py 成品.pdf，或查看导出报告 render_review。按页码和坐标复查越界、缺字、文字重叠和后绘制图片遮挡。遇到 review 时对照 PNG 核实，修复后重导。无可检索文字时人工逐项核对标签。no_flags 仅代表未触发几何检查，仍需核查数据和视觉效果。

### 多对象迁移

迁移前清点源页内容。自动模式在正文占位区内为多余对象划分独立区域，保留母版栏间距。逐页核对 sources.json 的 resolved_map、omissions 和渲染图，尤其是图注与原图的对应关系。源版式包含组合对象或需要跨栏时使用显式 transfer.map。空间不足时先核对页数限制，再选择更大版式或拆页。

## 交付前复核

按工作单填写 result.json 后运行 python preflight.py /input/case.json /app/output/result.json。artifacts 内的文件会自动核对；其他位置的交付物在命令末尾逐个追加相对路径。缺文件、打不开或合同字段错误时，修正后重跑。若状态为 review，逐项核实 manual_review。valid 仅指已实现的检查通过，另需核对自然语言要求、图文可读性和原始证据。文件哈希只证明文件身份。
