---
name: apparatus-roadmap-studio
description: "Source-grounded scientific apparatus, stepped workflow, and technical roadmap skill: multi-format primary material ingestion, layered editable SVG authoring or surgical source-preserving editing, obstacle-avoiding orthogonal routing, multi-backend PDF/PNG export, 10-gate automated visual QA, and output_contract provenance auditing."
---

# Experimental Apparatus & Technical Roadmap Studio

This Skill guides the agent from primary scientific materials (`/input/case.json`, `task.md`, PDFs, tables, or supplied SVGs) to **publication-grade, fully editable SVG figures**, **verified vector PDF & high-DPI PNG exports**, and a **contract-compliant `/app/output/result.json`** with honest element-to-source provenance.

All helper scripts live in `/skills/weekly-skill` (referred to below as `$S`). Treat them as composable tools—not a rigid straitjacket: use `diagram_builder.py` for structured apparatus/roadmap layouts, `svg_editor.py` for surgical edits of supplied SVGs, and bespoke layered SVG (or Matplotlib with `rcParams["svg.fonttype"] = "none"`) whenever a case requires custom cross-sections, biological mechanisms (`figure03`), or statistical sub-panels, always finishing with `render_export.py`, `visual_qa.py`, and `provenance_audit.py`.

---

## 5-Phase Execution Protocol (64-Turn / 900s Budget Discipline)

### Phase 1 — Contract & Primary Source Ingestion (Turns 1–4)
1. Read `/input/case.json`, `/input/task.md` (or actual supplied paths), and `environment/resources.yaml`.
2. Run the multi-format source inspector in one step (renders PDF pages so you can visually verify arrows, subfigures, axes, and captions rather than relying on text alone):
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   ```
3. Build an **Acceptance Checklist** in `/app/work/checklist.md` before drawing:
   - Exact `case_id`, all `output_contract` fields/types/paths, required filenames under `/app/output`.
   - Required diagram scope (new apparatus / stepped workflow / technical roadmap / edit supplied SVG / biological or data-backed figure).
   - Required physical dimensions (`width_mm`), resolution (`dpi`), language (Chinese vs English), fonts, and preserved properties.
   - Never edit files inside `/input` in place; work in `/app/work` and write deliverables to `/app/output`.

### Phase 2 — Grounded Scientific IR Extraction (Turns 5–8)
Extract a structured **Entity–Port–Flow–Step–Stage–Uncertainty** inventory strictly from primary materials:
- **Apparatus & Setup**:
  - List every physical unit and distinguish multiple instances explicitly (e.g., `Pump-1`, `Pump-2`, `Valve V1/V2`).
  - Record named ports (`in`, `out`, `bidirectional`, `undirected`) and exact upstream/downstream topology.
  - Separate flow types using **dual visual encoding** (colorblind-safe color + dash pattern + arrowhead shape): `material`, `energy`, `signal`, `sequence`, `feedback`, `waste`, `undirected`, `inhibits`.
  - Attach real operating parameters with units (`350 °C`, `20 mL/min`, `0.5 MPa`) ONLY when explicitly stated in source text/tables.
  - For inset zooms or cross-sections, preserve original spatial orientation and state scale / "not to physical scale".
- **Steps & Technical Roadmaps**:
  - Group work into explicit **Phases / Swimlanes** with objectives and deliverables/milestones—never dump flat ungrouped boxes.
  - Number steps sequentially (`01`, `02`, `2a`, `2b`) matching the text order; use **decision diamonds** (`role: "decision"`) with explicit branch conditions (`Yes`/`No` or threshold criteria), parallel fork/join paths, feedback/recycle arcs (`kind: "feedback"`), and clear termination nodes (`role: "terminal"`).
- **Epistemic Honesty (Strict)**:
  - Distinguish four states: `supported` (directly verified in source), `inferred_unverified`, `missing`, and `conflicting`.
  - If the source states an association without direction, draw `kind: "undirected"` (no arrowhead)—**never invent arrowheads or missing connections**.
  - If two source locations conflict, record both locators and state which primary source was adopted and why.
  - If an Excel cell has an uncached formula (`None` cached value flagged by `source_inspector.py`), verify from source text or recalculate explicitly—never plot `0`.

### Phase 3 — Author or Surgically Edit Editable Vector Artwork (Turns 9–18)
**Save a real working draft to `/app/output` early (by ~Turn 16)** so usable deliverables exist well within the 900s budget, then polish.

- **Path A — New Apparatus or Technical Roadmap (Structured Builder)**:
  Write `/app/work/plan.json` and run:
  ```sh
  python3 "$S/diagram_builder.py" /app/work/plan.json /app/output/<stem>.svg
  ```
  - Supports `diagram_type: "apparatus"` (14 scientific equipment roles with vector icons: `reactor`, `tank`, `pump`, `valve`, `sensor`, `detector`, `laser`, `heater`, `cooler`, `filter`, `controller`, `mixer`, `sample`, `module`, plus `zones`, `ports`, `params`, `annotations`, `scale_note`) and `diagram_type: "roadmap"` (`phases` swimlanes, numbered `step_no` cards, `decision` diamonds, `milestone` & `terminal` nodes, automatic layout when `box` is omitted).
  - Uses obstacle-avoiding orthogonal A* routing (`routing.py`) with parallel-lane separation, automatic CJK/Latin text wrapping, colorblind-safe Okabe-Ito palette, white halo pills on edge labels, and `<desc>` + `.sources.json` provenance on every element.
- **Path B — Surgical Source-Preserving Edit of Existing SVG**:
  1. Inspect IDs, `<text>`/`<tspan>`, styles, fonts, and layers:
     ```sh
     python3 "$S/svg_editor.py" inspect /input/<source>.svg
     ```
  2. Prepare `/app/work/edit_spec.json` (`changes`, optional `additions`, `remove_ids`, and `preserve_ids` listing at least 2 untouched neighbor elements to verify byte-identical preservation), then patch:
     ```sh
     python3 "$S/svg_editor.py" patch /input/<source>.svg /app/work/edit_spec.json /app/output/<stem>.svg
     ```
     Add `--allow-geometry` only when the task explicitly authorizes position/path/size edits. Handles nested `<tspan>` children and complex CSS `style="..."` safely without disturbing untouched layers, `<defs>`, or markers.
  3. Render both before and after PNGs and create a visual diff strip:
     ```sh
     python3 "$S/svg_editor.py" diff /app/work/before.png /app/output/<stem>.png /app/work/diff_preview.png
     ```
- **Path C — Bespoke Scientific / Biological / Data-Backed Artwork (e.g., `figure03` or complex cross-sections)**:
  When a case demands custom biological membranes/organelles, intricate optical ray paths, or statistical subplots beyond box-and-port geometry:
  - Query installed fonts first (`python3 "$S/font_utils.py" --cjk`) so CJK and scientific symbols (`μ`, `±`, `α`, `β`, `→`, `°C`) never render as tofu boxes (`□`).
  - Write clean layered SVG directly with semantic `<g id="layer-...">` groups, unique `id`s, `<desc>` source locators, and real `<text>` elements (for Matplotlib panels, set `plt.rcParams["svg.fonttype"] = "none"` and `plt.rcParams["pdf.fonttype"] = 42`).

### Phase 4 — Multi-Backend Export & 10-Gate Visual QA Repair Loop (Turns 19–26)
1. Export vector PDF and high-DPI PNG from the **exact same final SVG** (auto-selects best installed renderer: `inkscape` → `rsvg-convert` → `cairosvg` → `pymupdf`):
   ```sh
   python3 "$S/render_export.py" /app/output/<stem>.svg --width-mm 170 --dpi 300 --out-json /app/work/export_report.json
   ```
   (Substitute exact `width_mm`, `dpi`, and `--pdf`/`--png` paths required by the task.)
2. Run the automated 10-gate visual & structural QA check:
   ```sh
   python3 "$S/visual_qa.py" /app/output/<stem>.svg --width-mm 170 --dpi 300 --label "<Key Label 1>" --label "<Key Label 2>"
   ```
   Checks: unique IDs, real editable `<text>`, text-vs-text overlap matrix, canvas-bounds clipping, WCAG contrast ratio, CJK/symbol font presence, PDF physical mm size & required text layer labels, non-blank PNG & outer-border clipping ink density.
3. **Inspect the actual rendered PNG** (and `diff_preview.png` for edits) at intended viewing size. Verify scientifically: arrow directions, port alignment, unit spellings, step order, legend consistency, and visual readability. Fix any defect in the SVG/plan, re-export, and re-run `visual_qa.py`.

### Phase 5 — Provenance Audit & `result.json` Contract Lock (Turns 27–32)
1. Audit evidence locators against `/input` (advisory by default so minor PDF OCR/hyphenation differences warn rather than abort; pass `--strict` for exact quote verification):
   ```sh
   python3 "$S/provenance_audit.py" evidence /app/work/evidence.json /input
   ```
2. Write `/app/output/result.json` using the **exact original field names, types, relative paths, and `case_id`** from `/input/case.json`'s `output_contract`. Include honest `status`, source locators, edit log (for edits), export metadata, and `uncertainties`/limitations.
3. Validate contract & every referenced deliverable file:
   ```sh
   python3 "$S/provenance_audit.py" contract /input/case.json /app/output/result.json <artifact1> <artifact2> ...
   ```
4. Reopen every referenced deliverable to confirm it is non-empty and readable before concluding.

---

## Exception & Edge-Case Handling

| Condition | Required Action |
| --- | --- |
| Missing component parameter / flow direction | Omit unverified value or draw `kind: "undirected"` / `uncertain: true`; log exact gap in `uncertainties`. |
| Conflicting descriptions across materials | Cite both file/page/line locators, state which primary authority was followed, and log the conflict. |
| Missing CJK / math font in PDF export | Run `font_utils.py`, switch `font-family` to installed CJK+Latin stack, or prefer `inkscape`/`rsvg-convert` backend; verify rendered PNG for tofu boxes. |
| Export renderer fails or unavailable | `render_export.py` automatically cascades across installed backends; if all fail, preserve the verified editable SVG and report exact error & `partial` status in `result.json`. |
| Complex external SVG (CSS `<style>`, `<tspan>`, transforms) | Use `svg_editor.py inspect` + `patch` (supports `<tspan>` & quoted CSS); for multi-layer Illustrator/Inkscape restructuring, edit XML directly while preserving untouched layers and verify with `svg_editor.py diff`. |
| Tight time/turn budget | Lock valid provisional SVG + PDF + PNG + `result.json` under `/app/output` first; never leave `/app/output` empty while chasing minor cosmetics. |

---

## Minimal Self-Test & Interface Reference

Dependencies: Python 3.10+ (core diagram builder & router use stdlib only); `PyMuPDF`, `lxml`, `Pillow` (optional: `openpyxl`, `python-docx`, `inkscape`/`rsvg-convert`/`cairosvg`). Prefer preinstalled tools listed in `environment/resources.yaml`.

Run the reproducible positive + negative control self-test (writes only to a temporary output folder; examples are synthetic demos and never substitute for formal case outputs):
```sh
python3 "$S/self_test.py" /app/work/selftest_out
```
See `SUBMISSION.md` and `examples/` for sample apparatus, roadmap, and surgical edit JSON schemas.

## 本版核对方法

自动与手工路径都需要在画布内沿水平或垂直方向连接端口。若路径穿过组件，移动拐点或调整组件间距并复核箭头方向。对照测试在第一条连接插入偏离正交方向的拐点，生成器成功阻止错误输出。

以上对照采用本地合成数据，正式评测由平台独立完成。

## 导出后逐页检查

运行 python render_review.py 成品.pdf，或查看导出报告 render_review。按页码和坐标复查越界、缺字、文字重叠和后绘制图片遮挡。遇到 review 时对照 PNG 核实，修复后重导。无可检索文字时人工逐项核对标签。no_flags 仅代表未触发几何检查，仍需核查数据和视觉效果。

### 分段文字编辑

局部修改先定位 id，记录原文和 preserve_ids，修改后检查差异图。保留上下标、单位及样式。跨格式的替换应分开指定各 tspan，已有独立纵坐标的多行文本可按原行数逐行替换。

检查 label_boxes 和 warnings。标签会避让组件和先前标签。指定 label_at 时保持原坐标，冲突应在预览时复查，必要时调整布局。

## 交付前复核

按工作单填写 result.json 后运行 python preflight.py /input/case.json /app/output/result.json。artifacts 内的文件会自动核对；其他位置的交付物在命令末尾逐个追加相对路径。缺文件、打不开或合同字段错误时，修正后重跑。若状态为 review，逐项核实 manual_review。valid 仅指已实现的检查通过，另需核对自然语言要求、图文可读性和原始证据。文件哈希只证明文件身份。

## 自动排版与长说明

技术路线图采用 phases 和 steps，步骤用 phase 引用存在的阶段。无需锁定坐标时省略 box，可选 horizontal 或 vertical。竖版自动为阶段说明和交付条件留出左栏，横版按阶段分列。自动高度计入详情和多行参数。显式指定 box 时空间不足会要求扩大尺寸。判定节点把条件写在 label 中，额外说明用 annotations，避免缩入菱形。导出后核对路线方向、标签归属、各参数是否全保留。
