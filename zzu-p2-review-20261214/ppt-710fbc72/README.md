# Academic PPT Template & Format Adapter (`ppt-710fbc72`)

Template-faithful Agent Skill for **学术 PPT 模板与格式适配** (ZZU Playground Station · Period 2).

## Key Capabilities
- **Deep Template & Deck Inspection (`template_inspector.py`)**: Extracts slide aspect ratios, OOXML theme colors (`a:clrScheme`), Latin + EastAsian theme fonts (`a:fontScheme`), master/layout placeholder geometry, image distortion ratios, merged tables, and native charts.
- **Unified Template Adaptation Engine (`deck_adapter.py` + `native_chart.py`)**:
  - **4:3 ↔ 16:9 Source Deck Migration**: True master/layout inheritance, explicit or automatic semantic mapping, non-destructive omission logging, zero-stretch image containment, merged-cell themed tables, embedded Excel native chart migration, and speaker notes preservation.
  - **Paper-to-Template Creation**: Adaptive readable font guard (`>= 11 pt`), 250 DPI PDF figure cropping, side-by-side multi-figure grids with captions, deck-wide footer & slide-number harmonization, and `speaker_sheet.md` generation.
  - **Surgical In-Place Editing**: Run-preserving edits with untouched-slide C14N XML verification.
- **Rendering & 12-Gate Batch Consistency QA (`ppt_render.py`, `ppt_qa.py`)**: Exports PDF + 150 DPI slide PNGs + multi-slide `contact_sheet.png` and audits master inheritance, boundary clipping, overlaps, CJK-aware overflow, minimum legibility floor, image stretch (`>3%`), deck-wide batch consistency, and PDF text parity.
- **Provenance & Contract Auditing (`provenance_audit.py`)**: Verifies primary evidence locators and validates `/app/output/result.json` against `/input/case.json`.

## Quick Verification
```bash
python3 self_test.py ./selftest_ppt
```

See [SKILL.md](SKILL.md) for the full 5-phase protocol and [SUBMISSION.md](SUBMISSION.md) for detailed design and verification results.
