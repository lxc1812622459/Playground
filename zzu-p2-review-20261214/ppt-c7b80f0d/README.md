# Paper-to-Academic-PPT Studio (`ppt-c7b80f0d`)

Assertion-evidence Agent Skill for **论文转学术 PPT** (ZZU Playground Station · Period 2).

## Highlights
- **Deep Paper PDF Parser (`paper_extractor.py`)**: Extracts IMRaD sections, a normalized `Fig. / Table / Scheme` index (tagging schematics vs empirical figures + embedded image `box_pt` coordinates), section-tagged quantitative claims with units, and 150 DPI page previews; cleanly flags encrypted or OCR-needed PDFs.
- **Template-Inherited PPTX Synthesis (`deck_adapter.py`, `template_inspector.py`, `native_chart.py`)**: Builds editable template-inherited decks with 250 DPI PDF figure crops, zero-stretch multi-figure layouts, themed native tables, ≥11pt readable font guard, uniform footers/slide numbers, and timed `speaker_sheet.md` with Q&A backup evidence.
- **14-Gate Paper-to-PPT QA (`paper_qa.py`)**: Audits phantom figure/table citations against the paper index, anti-prose-dump bullet conciseness, speaker-notes non-duplication (Jaccard similarity check), storyline & time-budget compliance, image stretch, overflow, and PDF/PNG parity.

## Quick Verification
```bash
python3 self_test.py ./selftest_paper_ppt
```

See [SKILL.md](SKILL.md) and [SUBMISSION.md](SUBMISSION.md) for details.
