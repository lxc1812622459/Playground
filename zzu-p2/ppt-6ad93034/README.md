# Academic PPT Generation & Versioned Editing Studio (`ppt-6ad93034`)

Template-faithful Agent Skill for **学术 PPT 生成与编辑** (ZZU Playground Station · Period 2).

## Highlights
- **Generation & Real Chart Insertion (`deck_adapter.py`, `template_inspector.py`, `native_chart.py`)**: True master/layout inheritance, zero-stretch real figure insertion, themed tables, embedded Excel chart migration, ≥11pt legibility guard, and `speaker_sheet.md`.
- **Auditable Versioned Iteration (`deck_diff.py`)**: Slide-by-slide C14N XML diff, unauthorized-slide edit blocking, automatic numeric/unit drift detection during audience/language rewrites, rollback SHA-256 logging, and `Before | After | Diff` slide strips.
- **Office Rendering & 12-Gate QA (`ppt_render.py`, `ppt_qa.py`, `provenance_audit.py`)**.

## Quick Verification
```bash
python3 self_test.py ./selftest_gen_edit
```
