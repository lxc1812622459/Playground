# Scientific Schematic Studio (`challenge-98e5a474`)

Source-grounded Agent Skill for **科研示意图生成与编辑** (ZZU Playground Station · Period 2).

## Highlights
- **Multi-Panel & Cross-Section Schematic Engine (`schematic_builder.py`)**: Bold panel badges (`A`/`B`/`C`), layered device/tissue stacks with thickness callouts, dotted inset-magnification projection rays, leader-line callouts, strictly calibrated scale bars (or automatic schematic disclaimer), and 7 dual-encoded semantic link types.
- **Resilient Surgical SVG Editing (`svg_editor.py`)**: Handles `<tspan>` and quoted CSS `style`, verifies untouched anchors via C14N, and outputs `Before | After | Diff` PNG strips.
- **Multi-Backend Export & 10-Gate Visual QA (`font_utils.py`, `render_export.py`, `visual_qa.py`, `provenance_audit.py`)**.

## Quick Verification
```bash
python3 self_test.py ./selftest_schematic
```
