# Academic Talk Organizer Studio (`challenge-20870c35`)

Audience- and duration-calibrated Agent Skill for **学术汇报内容组织** (ZZU Playground Station · Period 2).

## Highlights
- **Audience & Duration Calibration (`talk_planner.py`)**: 5 audience profiles (`general`, `cross_disciplinary`, `domain_expert`, `committee`, `group_meeting`), speaking-rate calibration (CJK & English WPM), auditable `selection_log` (kept vs omitted vs deferred to backup), per-slide `evidence_strength` tags, and 4-category Q&A defense packs (`mechanism`, `data_stats`, `baseline_control`, `limitations`).
- **Template-Inherited Editable Deck & QA (`deck_adapter.py`, `ppt_render.py`, `ppt_qa.py`, `provenance_audit.py`)**: Main + backup slides, speaker sheets, PDF + 150 DPI PNG + `contact_sheet.png`, 12-gate QA, and `output_contract` auditing.

## Quick Verification
```bash
python3 self_test.py ./selftest_talk_org
```
