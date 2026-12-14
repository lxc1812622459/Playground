---
name: bio-pathway-studio
description: "SBGN-aligned biological mechanism and signaling pathway Skill: entity nomenclature disambiguation (italic genes vs upright proteins, complexes, transmembrane receptors, PTMs), subcellular compartments and phospholipid bilayer membranes, 10 distinct semantic interaction encodings, data-driven diverging colorbars, source-preserving SVG editing, multi-backend export, and 12-gate biological QA."
---

# Biological Mechanism & Signaling Pathway Studio

This Skill guides the agent from primary biological materials (`/input/case.json`, `task.md`, research PDFs, omics tables, or supplied SVGs) to **SBGN-aligned, publication-grade layered SVG pathway figures**, **verified vector PDF & high-DPI PNG exports**, and a **contract-compliant `/app/output/result.json`** with full entity/edge provenance.

All helper scripts live in `/skills/weekly-skill` (`$S`). Use `pathway_builder.py` for structured compartment-and-interaction signaling diagrams, `svg_editor.py` for surgical source-preserving edits on supplied SVGs, and bespoke layered SVG when a case demands specialized anatomical/cellular illustrations (`figure03`), always finishing with `render_export.py`, `bio_qa.py`, and `provenance_audit.py`.

---

## 5-Phase Execution Protocol (64-Turn / 900s Budget Discipline)

### Phase 1 — Contract & Primary Biological Material Ingestion (Turns 1–4)
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml`.
2. Inventory ALL primary materials and render PDF pages at 150 DPI so you visually inspect original biological figures, arrows, T-bars, membrane positions, and quantitative legends:
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/font_utils.py" --cjk
   ```
3. Build an **Acceptance Checklist** in `/app/work/checklist.md`: `case_id`, exact `output_contract` schema/paths, required entities/interactions/compartments, data columns (expression `log2FC`, `p-value`/FDR), physical `width_mm` & `dpi`, language, and edit constraints.

### Phase 2 — Biological Entity Disambiguation & Mechanism IR (Turns 5–9)
Build a grounded **Entity–Compartment–Interaction–Data IR** strictly from the actual sources:
- **Entity Nomenclature & Disambiguation (Strict)**:
  - Distinguish **genes** (`type: "gene"`, rendered in **italic** with bent transcription promoter arrow, e.g., *`MYC`*, *`BCL2`*) vs **proteins** (`type: "protein"`, upright roman capsule, e.g., `AKT1`, `EGFR`, `TP53`), **macromolecular complexes** (`type: "complex"` with explicit `subunits`, e.g., `PI3K` `[p85, p110]`, `mTORC1` `[mTOR, Raptor]`), **transmembrane receptors** (`type: "receptor"`, straddling the plasma membrane), **ligands/metabolites** (`type: "ligand"` / `"metabolite"`), **drugs/inhibitors** (`type: "drug"` hexagon), and **biological outcomes** (`type: "process"`).
  - Record `canonical_id` (HGNC/UniProt/ChEBI/GO when stated) and `species` (`human` ALL-CAPS vs `mouse` Title-Case) so synonyms and same-name gene/protein pairs are never confused.
  - Attach **PTM badges** (`ptms: ["P"]`, `["Ub"]`, `["Ac"]`, `["GTP"]`) ONLY where directly evidenced.
- **Subcellular Compartment Hierarchy (Top → Bottom)**:
  - `Extracellular` → **Plasma Membrane** (phospholipid bilayer; transmembrane receptors MUST straddle it) → `Cytoplasm` (and organelles: Mitochondria / ER / Lysosome) → **Nuclear Envelope** (bilayer with nuclear pores) → `Nucleus` (transcription factors & italic target DNA genes).
- **Interaction Semantics (10 Distinct SBGN Encodings)**:
  - Never collapse different mechanisms into one generic arrow! Map source verbs accurately:
    - `activation` (solid blue filled arrow), `inhibition` (solid red **T-bar blunt end**), `phosphorylation` (orange arrow + `+P`), `ubiquitination` (dashed purple arrow + `+Ub`), `binding` (teal line with circular endpoint), `translocation` (long-dash cyan open chevron), `transcription` (navy open triangle), `catalysis` (amber hollow circle), `indirect` (dashed gray open arrow + `?`), `undirected` (dotted line, **NO arrowhead**).
- **Epistemic & Quantitative Honesty**:
  - If direction is unstated or hypothesized, use `kind: "undirected"` or `uncertain: true` (renders dashed with `?`) and document in `uncertainties`.
  - When mapping numeric omics data (`log2FC`, `FDR`), read real values from source tables (never plot uncached Excel formulas as `0`), and attach `data_encoding: {"label": "log2FC", "min": -2, "max": 2}` so the synchronized colorbar legend matches node fills exactly!

### Phase 3 — Author or Surgically Edit Editable Pathway SVG (Turns 10–18)
**Save a working SVG + PDF + PNG to `/app/output` early (by ~Turn 16)**, then visually verify and polish.

- **Path A — New Biological Mechanism / Pathway (`pathway_builder.py`)**:
  ```sh
  python3 "$S/pathway_builder.py" /app/work/pathway_plan.json /app/output/<stem>.svg
  ```
  Generates clean layered SVG (`layer-compartments`, `layer-membranes`, `layer-interactions`, `layer-entities`, `layer-ptms`, `layer-edge-labels`, `layer-legend`, `layer-footer`), authentic phospholipid bilayer bands, SBGN shapes & T-bars, synchronized colorbar (`diverging` with `min < 0 < max`, or `"scale": "sequential"` for unidirectional data) & interaction legend, auto-placed entity boxes if `box` is omitted, and `.sources.json` provenance.
- **Path B — Surgical Source-Preserving Edit of Supplied SVG (`svg_editor.py`)**:
  1. Inspect IDs, `<text>`/`<tspan>`, styles, and layers: `python3 "$S/svg_editor.py" inspect /input/<source>.svg`
  2. Patch cleanly with untouched anchor checks (`preserve_ids`): `python3 "$S/svg_editor.py" patch /input/<source>.svg /app/work/edit_spec.json /app/output/<stem>.svg` (pass `--allow-geometry` only if geometry edits are explicitly requested).
  3. Generate visual diff strip: `python3 "$S/svg_editor.py" diff /app/work/before.png /app/output/<stem>.png /app/work/diff_preview.png`
- **Path C — Bespoke Cellular / Biological Artwork & Chart Hybrids (`figure03`)**:
  When a case requires specialized cellular/anatomical morphology or quantitative charts alongside a biological mechanism (`figure03`), author clean layered SVG directly (or embed vector chart panels from real source data, NEVER fabricated curves) using `font_utils.py`, SBGN arrow/italic conventions, unique `id`s, `<desc>` source locators, and live `<text>` elements, then run Phases 4–5 unchanged.

### Phase 4 — Multi-Backend Export & 12-Gate Biological QA Loop (Turns 19–26)
1. Export vector PDF + high-DPI PNG from the exact final SVG (`inkscape → rsvg-convert → cairosvg → pymupdf`):
   ```sh
   python3 "$S/render_export.py" /app/output/<stem>.svg --width-mm 175 --dpi 300 --out-json /app/work/export_report.json
   ```
2. Run the 12-gate biological & visual QA auditor:
   ```sh
   python3 "$S/bio_qa.py" /app/output/<stem>.svg --width-mm 175 --label "<Key Entity>" --label "<Key Gene>"
   ```
   Verifies: unique IDs, editable `<text>`, gene italic nomenclature, receptor membrane-straddling & compartment placement constraints, text overlap, canvas bounds, PDF physical mm & required labels, and non-blank PNG.
3. **Inspect the actual rendered PNG** at target viewing size for biological correctness (activation vs T-bar inhibition, membrane orientation, feedback loops, legend-vs-fill parity, label readability) and repair any defects.

### Phase 5 — Provenance Audit & `result.json` Contract Lock (Turns 27–32)
1. Audit evidence locators: `python3 "$S/provenance_audit.py" evidence /app/work/evidence.json /input`
2. Write `/app/output/result.json` matching the **exact** `output_contract` fields, paths, and `case_id` from `/input/case.json`, including honest `status`, provenance, and `uncertainties`.
3. Validate contract & files: `python3 "$S/provenance_audit.py" contract /input/case.json /app/output/result.json <artifacts...>`

---

## Exception & Edge-Case Handling

- **Ambiguous gene vs protein name**: Disambiguate explicitly by entity type (`gene` italic vs `protein` upright), `canonical_id`, and compartment; log ambiguity in `uncertainties`.
- **Missing interaction direction / unverified mechanism**: Render `kind: "undirected"` or `uncertain: true` (`?`), never fabricate a solid directional arrow.
- **Data-to-diagram contradiction**: Flag both source locators in `uncertainties` and follow the primary authoritative source table/methods.
- **Missing CJK/Greek font or renderer failure**: `font_utils.py` selects installed fonts; `render_export.py` cascades across backends and preserves the verified editable SVG if export fails.
- **Budget & escape hatch (64 turns / 900s)**: Use `pathway_builder.py` / `svg_editor.py` for structured pathways and surgical edits; if a case requires complex cellular/anatomical art (`figure03`) or bespoke chart+mechanism layouts that do not fit the JSON schema cleanly, write clean layered SVG directly in Python/SVG, then run `render_export.py`, `render_review.py`, `bio_qa.py`, and `preflight.py`—never burn turns fighting schema errors.

---

## Minimal Self-Test

Dependencies: Python 3.10+ (core builder uses stdlib), `PyMuPDF`, `lxml`, `Pillow` (optional: `openpyxl`, `python-docx`, `inkscape`/`rsvg-convert`/`cairosvg`).
```sh
python3 "$S/self_test.py" /app/work/selftest_bio
```
See `SUBMISSION.md` and `examples/` for synthetic demo schemas and verification results.

## 本版核对方法

用于常规生理教学或无害的来源图编辑。把 SVG 与导出的来源 JSON 一起交给 bio_qa.py，逐一核对实体类别、区室、关系类型、端点和来源。对照测试把关系终点改为缺失对象，检查器成功报告异常。仍须对照原文判断科学语义。

以上对照采用本地合成数据，正式评测由平台独立完成。

## 导出后逐页检查

运行 python render_review.py 成品.pdf，或查看导出报告 render_review。按页码和坐标复查越界、缺字、文字重叠和后绘制图片遮挡。遇到 review 时对照 PNG 核实，修复后重导。无可检索文字时人工逐项核对标签。no_flags 仅代表未触发几何检查，仍需核查数据和视觉效果。

### 颜色和标签复核

有正负方向的数据使用跨零的有限范围，负值蓝、零值浅色、正值红。若范围不对称，核对零刻度位置和原始数值。单向数据另用顺序色标，不强行套用发散色标。检查 sources.json 中 warnings 和 label_positions。自动标签会避让节点和已放置的标签，手工 label_at 保持原位。若仍有冲突，调整位置后重新导出。

### 分段文字编辑

局部修改先定位 id，记录原文和 preserve_ids，修改后检查差异图。保留上下标、单位及样式。跨格式的替换应分开指定各 tspan，已有独立纵坐标的多行文本可按原行数逐行替换。

## 交付前复核

按工作单填写 result.json 后运行 python preflight.py /input/case.json /app/output/result.json。artifacts 内的文件会自动核对；其他位置的交付物在命令末尾逐个追加相对路径。缺文件、打不开或合同字段错误时，修正后重跑。若状态为 review，逐项核实 manual_review。valid 仅指已实现的检查通过，另需核对自然语言要求、图文可读性和原始证据。文件哈希只证明文件身份。
