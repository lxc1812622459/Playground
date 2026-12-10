# Apparatus & Technical Roadmap Studio (`challenge-9034312d`)

Publication-grade Agent Skill for **实验装置图与技术路线图** (ZZU Playground Station · Period 2).

## What This Skill Does
- **Multi-format Primary Source Ingestion (`source_inspector.py`)**: Reads `/input/case.json`, `task.md`, PDFs (text + caption detection + rendered page previews), SVGs, CSV/TSV/XLSX (with uncached Excel formula detection), and DOCX.
- **Dual-Mode Layered SVG Authoring (`diagram_builder.py` + `routing.py`)**:
  - `apparatus`: 14 vector scientific equipment icons, typed ports, parameter badges, 7 colorblind-safe dual-encoded flows (`material`, `energy`, `signal`, `sequence`, `feedback`, `waste`, `undirected`, `inhibits`), obstacle-avoiding orthogonal A* routing with parallel-lane separation.
  - `roadmap`: Multi-phase swimlanes, numbered step cards, decision diamonds, parallel branches, feedback loops, milestones, and CJK-aware text wrapping + auto-layout.
- **Source-Preserving Surgical SVG Editing (`svg_editor.py`)**: Inspects any SVG, patches `<text>`/`<tspan>` and complex CSS `style="..."` without altering untouched XML nodes, verifies preserved anchors (`preserve_ids`), and generates `Before | After | Diff` comparison strips.
- **Multi-Backend Export & 10-Gate Visual QA (`font_utils.py`, `render_export.py`, `visual_qa.py`)**: Discovers installed CJK/Latin fonts, cascades across `inkscape → rsvg-convert → cairosvg → pymupdf`, and audits IDs, editable text, overlap, clipping, contrast, PDF labels/dimensions, and PNG integrity.
- **Provenance & Contract Verification (`provenance_audit.py`)**: Audits element-to-source locators and validates `/app/output/result.json` against `/input/case.json`'s `output_contract`.

## Quick Verification
```bash
python3 self_test.py ./selftest_out
```

See [SKILL.md](SKILL.md) for the full 5-phase agent execution protocol and [SUBMISSION.md](SUBMISSION.md) for detailed design rationale and test coverage.
