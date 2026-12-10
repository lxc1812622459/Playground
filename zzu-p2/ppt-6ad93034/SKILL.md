---
name: academic-ppt-gen-edit-studio
description: "Academic PPT generation, audience/language-aware content editing, source-bound figure/chart insertion, and versioned deck iteration Skill: true template master/layout inheritance, run-preserving surgical edits, slide-by-slide C14N & numeric-preservation revision diffing, LibreOffice/PowerPoint PDF+PNG contact-sheet rendering, 12-gate PPT QA, and output_contract provenance auditing."
---

# Academic PPT Generation & Versioned Editing Studio

This Skill guides the agent through **academic slide generation, targeted audience/language editing, real figure/chart insertion, and auditable multi-round iteration**—delivering an editable `.pptx`, verified PDF + 150 DPI slide PNGs + `contact_sheet.png`, revision diff audit, and contract-compliant `/app/output/result.json`.

All helper scripts live in `/skills/weekly-skill` (`$S`).

---

## 5-Phase Execution Protocol (64-Turn / 900s Budget Discipline)

### Phase 1 — Contract, Source & Starting-Deck Inspection (Turns 1–5)
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml`.
2. Inspect all primary materials (PDFs with 150 DPI previews, CSV/XLSX tables flagging uncached formulas, target template, and any starting `.pptx`):
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/template_inspector.py" /input/<template_or_starting.pptx> --out /app/work/deck_spec.json
   python3 "$S/font_utils.py" --cjk
   ```
3. Build an **Acceptance Checklist** in `/app/work/checklist.md`: `case_id`, exact `output_contract` fields/paths, target audience (advisor / reviewer / conference peers), language, slide count & duration budget, exact edit requests vs preserved slides/masters, and real chart/figure sources.

### Phase 2 — Narrative Skeleton, Audience Rewrite & Real Chart Strategy (Turns 6–10)
- **Generation (`create`)**: Define explicit slide roles (`title`, `motivation`, `method`, `results`, `comparison`, `conclusion`), one sharp claim per slide, concise spoken bullets (≥11–14 pt), non-duplicating speaker notes, and exact source locators.
- **Targeted Content Editing (`edit`)**:
  - When asked to **compress, expand, switch audience, or translate**, preserve **100% exact numeric values, units, statistical significance (`p`, `n`), and scientific terminology**—NEVER round numbers from memory!
  - Preserve target master/layout, theme colors, fonts, and untouched slides!
- **Real Figure & Chart Insertion (Zero Placeholders!)**:
  - **NEVER insert placeholder boxes or fabricated curves!**
  - Use `crop_ref` (250 DPI crop from actual paper PDF `box_pt`) for original paper figures, `native_chart` for embedded Excel PowerPoint charts, or generate a real high-DPI figure from the actual CSV/XLSX data (Matplotlib with `dpi=300`, `axes.unicode_minus=False`) and insert with strict zero-stretch containment (`contain=True`).

### Phase 3 — Execute Generation, Editing, or Versioned Iteration (Turns 11–20)
**Save a real working `.pptx` to `/app/output` early (by ~Turn 18)**, then verify and polish.
```sh
python3 "$S/deck_adapter.py" /app/work/deck_plan.json /input /app/output/<slides.pptx>
```
- **For edits on a starting deck**, immediately run slide-by-slide revision diff & numeric-preservation auditing (`deck_diff.py`):
  ```sh
  python3 "$S/deck_diff.py" pptx /input/<starting.pptx> /app/output/<slides.pptx> --allow-page 2 --out /app/work/revision_log.json
  ```
  (Pass `--allow-numeric-change` only when the work order explicitly updates numbers; verifies all untargeted slides remain C14N XML byte-identical and records rollback SHA-256!)

### Phase 4 — Office Rendering, Contact Sheet, Diff Strip & 12-Gate QA (Turns 21–28)
1. Render `.pptx` → `.pdf` + 150 DPI slide PNGs + `contact_sheet.png`:
   ```sh
   python3 "$S/ppt_render.py" /app/output/<slides.pptx> /app/output --dpi 150 --out-json /app/work/render_report.json
   ```
   (For edited slides, also build a `Before | After | Diff` visual strip with `python3 "$S/deck_diff.py" png before.png after.png /app/work/slide_diff.png`.)
2. Run 12-gate PPT QA (`ppt_qa.py`):
   ```sh
   python3 "$S/ppt_qa.py" /app/output/<slides.pptx> --template /input/<template.pptx> --pdf /app/output/<slides.pdf> --png-dir /app/output --sources-json /app/output/<slides.sources.json>
   ```
3. **Visually inspect `contact_sheet.png` and changed slide PNGs** to verify readability, layout balance, figure clarity, and zero clipping/overlap; iterate if needed.

### Phase 5 — Provenance Audit & `result.json` Contract Lock (Turns 29–34)
1. Verify evidence locators: `python3 "$S/provenance_audit.py" evidence /app/work/deck_plan.json /input`
2. Write `/app/output/result.json` matching exact `case_id` and `output_contract`, including `revision_log` (for edits), render metadata, and honest `uncertainties`.
3. Validate contract & files: `python3 "$S/provenance_audit.py" contract /input/case.json /app/output/result.json <slides.pptx> <slides.pdf> ...`

---

## Minimal Self-Test

Dependencies: Python 3.10+, `python-pptx`, `lxml`, `Pillow`, `PyMuPDF` (optional: `matplotlib`, `openpyxl`, `LibreOffice` / `PowerPoint`).
```sh
python3 "$S/self_test.py" /app/work/selftest_gen_edit
```
See `SUBMISSION.md` for full architecture and verification coverage.
