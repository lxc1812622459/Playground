# Academic PPT Generation & Versioned Editing (`ppt-6ad93034`)

Source-bound academic slide generation, audience-aware content editing, real figure/table insertion, and auditable multi-round iteration.

## Files

- `SKILL.md` — Execution protocol, narrative & figure insertion rules, and Harbor contract.
- `source_inspector.py`, `template_inspector.py`, `font_utils.py` — 1-command PDF/CSV/XLSX/PPTX inspection (150 DPI previews + uncached formula flags) and installed CJK/Latin font discovery.
- `deliver.py` — End-to-end runner (`evidence` verification -> `deck.py` build/edit -> XML C14N protection check -> Office PDF + 150 DPI PNG + `contact_sheet.png` render -> `render_review.py` -> `slides.audit.json`).
- `deck.py` — Native `.pptx` builder, template/master inheritance (auto-clears template sample slides & ghost placeholders, supports `box_ratio` fallback and CJK `a:ea` fonts), `transfer` mapper, and run/cell-preserving surgical editor.
- `layout_fit.py` — Font-size & table-fit helper keeping readable academic hierarchy (`fit` + `column_ratios`).
- `evidence.py` & `fact_check.py` — Exact source locator verification and numeric/unit/table-cell fact matching.
- `render_review.py` & `preflight.py` — Post-export PDF geometric review (clipping, missing glyph, overlap, image cover) and `result.json` contract preflight.
- `example.py` & `examples/` — Synthetic self-contained demo and sample contract/data files.

## Quick Verification

```bash
python -B example.py /tmp/demo_ppt6ad
python -B deliver.py /tmp/demo_ppt6ad/job.json /tmp/demo_ppt6ad /tmp/demo_ppt6ad_out
python -B render_review.py /tmp/demo_ppt6ad_out/slides.pdf
```
