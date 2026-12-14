---
name: paper-to-academic-ppt
description: "Assertion-evidence Paper-to-Academic-PPT Skill: IMRaD paper PDF parsing with Figure/Table index and image box_pt extraction, schematic-vs-empirical separation, audience/time narrative planning, template-inherited editable .pptx synthesis with 250 DPI figure crops, non-duplicating speaker notes & Q&A scripts, LibreOffice/PowerPoint PDF+PNG contact-sheet rendering, and 14-gate citation/density/layout QA."
---

# Paper-to-Academic-PPT Studio

This Skill transforms a primary research paper (PDF/DOCX/text + data tables) and target template (`.pptx`) into a **speakable, assertion-evidence academic presentation**—NOT a copy-paste paragraph dump—delivering an **editable template-inherited `.pptx`**, **verified PDF + 150 DPI slide PNGs + visual contact sheet**, **non-duplicating speaker notes / `speaker_sheet.md`**, and a **contract-compliant `/app/output/result.json`**.

All helper scripts live in `/skills/weekly-skill` (`$S`).

---

## 5-Phase Execution Protocol (64-Turn / 900s Budget Discipline)

### Phase 1 — Paper Extraction, Figure Indexing & Template Inspection (Turns 1–5)
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml`.
2. Parse the entire input bundle and paper PDF in one command (detects encrypted/scanned PDFs, indexes IMRaD sections, extracts EVERY `Fig. X` / `Table X` / `Scheme X` caption + `schematic_or_overview` vs `empirical_or_table` hint + page image `box_pt`, extracts quantitative claims with units, and renders 150 DPI page previews):
   ```sh
   S=/skills/weekly-skill
   python3 "$S/paper_extractor.py" /input --previews /app/work/paper_previews --out /app/work/paper_index.json
   python3 "$S/template_inspector.py" /input/<target_template.pptx> --out /app/work/template_spec.json
   python3 "$S/font_utils.py" --cjk
   ```
3. Build an **Acceptance Checklist** in `/app/work/checklist.md`: exact `case_id`, `output_contract` fields/paths, target audience, speaking time budget (`max_seconds`), exact `slide_count`, language, template layouts & theme colors/fonts, and required figure/table coverage.

### Phase 2 — Assertion-Evidence Narrative Rewrite (Turns 6–10)
Rewrite the continuous paper into a **discrete, speakable storyline** (never paste paper paragraphs sequentially!):
- **Storyline Skeleton** (scale slide allocation to `slide_count` and `max_seconds`):
  1. `title` — Paper title, authors/affiliation (strictly from paper), core takeaway subtitle (~20–30 s).
  2. `motivation` — The concrete scientific gap / bottleneck + why prior work falls short (clearly distinguish **prior baseline numbers** from **this paper's results**!).
  3. `method` — Core mechanism/method overview (cite schematic `Fig. 1` honestly as *method overview / schematic*, NEVER as empirical performance data!).
  4. `results` (1–3 slides) — Each slide carries **ONE clear claim** backed by a real paper figure (`crop_ref` from `paper_index.json`'s `box_pt` at 250 DPI) or native themed table reproducing exact paper numbers, units, sample sizes (`n`), and significance (`p`/FDR).
  5. `conclusion` — Main contributions, **honest limitations/caveats from Discussion**, and future scope/takeaway.
- **Anti-Prose-Dump & Citation Rules**:
  - Keep bullets concise spoken phrases (3–5 bullets per box, ≤ 22 English words or ≤ 40 CJK chars per bullet; body font ≥ 11–14 pt).
  - Every `Fig. X` / `Table X` cited on a slide MUST exist in `paper_index.json` with exact matching numbering and units.
- **Non-Duplicating Speaker Notes & Q&A**:
  - **NEVER repeat on-slide bullets verbatim in speaker notes!** Write notes that add genuine spoken value:
    - Opening transition from the previous slide;
    - Experimental conditions, sample sizes, or statistical nuances omitted from the concise slide bullets;
    - Anticipated audience Q&A backup evidence (`qa: [{"question": ..., "answer": ..., "source": ...}]`).

### Phase 3 — Template-Inherited PPTX Synthesis (Turns 11–19)
**Save a real working `.pptx` to `/app/output` early (by ~Turn 18)**, then render and polish.
Write `/app/work/deck_plan.json` (with `base` set to the target template `.pptx`, `evidence` locators, `pages`, `footer_text`, `slide_numbers: true`, `speaker_sheet: true`) and run:
```sh
python3 "$S/deck_adapter.py" /app/work/deck_plan.json /input /app/output/<slides.pptx>
```
- Preserves true XML master/layout/theme inheritance from the target template.
- Crops real paper figures at 250 DPI (`crop_ref`) with zero aspect-ratio stretching (`contain=True`), builds multi-figure side-by-side grids with captions, formats native tables using template `accent1` headers, enforces ≥11pt readable font guard, and harmonizes footers/page numbers across ALL slides.
- For targeted edits to a supplied starting deck, use `page` + `edits` (verifies untouched slides stay XML C14N-identical).

### Phase 4 — Office Rendering, Contact Sheet & 14-Gate Paper-to-PPT QA (Turns 20–27)
1. Render `.pptx` → `.pdf` + 150 DPI slide PNGs + `contact_sheet.png`:
   ```sh
   python3 "$S/ppt_render.py" /app/output/<slides.pptx> /app/output --dpi 150 --out-json /app/work/render_report.json
   ```
2. Run the 14-gate Paper-to-PPT QA auditor:
   ```sh
   python3 "$S/paper_qa.py" /app/output/<slides.pptx> --paper-index /app/work/paper_index.json --template /input/<target_template.pptx> --pdf /app/output/<slides.pdf> --png-dir /app/output --sources-json /app/output/<slides.sources.json>
   ```
   Catches: phantom figure/table citations (`Fig. X` not in paper), raw prose dumps, verbatim-duplicated speaker notes (`>72%` overlap with slide text), missing notes, stretched images (`>3%`), unreadable fonts (`<10.5pt` / `<9pt`), overflow/overlap, template dimension mismatch, duration budget overrun, and missing PDF text labels.
3. **Visually inspect `contact_sheet.png` and individual slide PNGs** for readability, figure legibility, and storyline flow; repair and re-verify.

### Phase 5 — Provenance Audit & `result.json` Contract Lock (Turns 28–33)
1. Audit evidence locators: `python3 "$S/provenance_audit.py" evidence /app/work/deck_plan.json /input`
2. Write `/app/output/result.json` matching the **exact** `output_contract` fields, paths, and `case_id` from `/input/case.json`, including per-slide paper citations, render status, font substitutions, and honest uncertainties.
3. Validate contract & deliverables: `python3 "$S/provenance_audit.py" contract /input/case.json /app/output/result.json <slides.pptx> <slides.pdf> ...`

---

## Exception & Edge-Case Handling

| Condition | Required Action |
| --- | --- |
| Scanned / image-only PDF (`needs_ocr: true`) | Use sandbox `ocr-tool` + rendered page PNGs (`paper_previews/`); verify every number visually before citing and note OCR provenance in `uncertainties`. |
| Password-encrypted PDF (`encrypted: true`) | Do not fabricate content; report exact blocked state honestly in `result.json`. |
| Figure cannot be extracted or equation is raster | Crop cleanly at 250 DPI from the rendered PDF page (`box_pt`) without stretching, or retain verified quantitative findings and note missing graphic in `uncertainties`. |
| Template lacks 2-column / picture placeholder | Keep target template master, use nearest semantic layout, place figure in safe `box_ratio` with zero overlap, and run `paper_qa.py`. |
| Slide count / speaking duration tight | Prioritize core problem, method, key empirical findings, and limitations; move secondary ablation details to speaker notes/Q&A. |

---

## Minimal Self-Test

Dependencies: Python 3.10+, `python-pptx`, `lxml`, `Pillow`, `PyMuPDF` (optional: `openpyxl`, `python-docx`, `LibreOffice` / `PowerPoint`).
```sh
python3 "$S/self_test.py" /app/work/selftest_paper_ppt
```
See `SUBMISSION.md` for full design rationale, synthetic test coverage, and limits.

## 本版核对方法

给关键结果页添加 facts 数组，每项填写 source 和 literal，来源键也应列入该页 sources。仅对可提取的原文事实使用该功能。先核实引文位置，再确认数字出现在成稿原生文字或表格及导出 PDF 中，图片内文字另行检查。对照测试把已引用的百分比替换为 99.9%，检查器识别出其与成稿不符。

以上对照采用本地合成数据，正式评测由平台独立完成。
