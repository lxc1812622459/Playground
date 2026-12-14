---
name: academic-talk-organizer-studio
description: "Audience- and duration-calibrated academic presentation content organization Skill: goal/audience pacing calibration, assertion-evidence storyline design, auditable kept-vs-omitted selection rationale, evidence-strength tagging, 4-category Q&A defense matrix with backup slides, template-inherited editable .pptx synthesis, Office PDF+PNG rendering, and 12-gate QA."
---

# Audience- & Duration-Calibrated Academic Talk Organizer

This Skill organizes primary research materials into a **target-audience-calibrated, time-budgeted academic presentation** with **auditable editorial selection rationale**, **explicit evidence-strength tags**, **a 4-category Q&A defense pack + backup slides**, **template-inherited editable `.pptx`**, **PDF + 150 DPI PNG previews**, and a **contract-compliant `/app/output/result.json`**.

All helper scripts live in `/skills/weekly-skill` (`$S`).

---

## 5-Phase Execution Protocol (64-Turn / 900s Budget Discipline)

### Phase 1 — Goal, Audience, Duration, Template & Source Inspection (Turns 1–5)
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml`.
2. Inventory ALL primary materials and target template in one step:
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/template_inspector.py" /input/<target_template.pptx> --out /app/work/template_spec.json
   python3 "$S/font_utils.py" --cjk
   ```
3. Build an **Acceptance Checklist** in `/app/work/checklist.md`: `case_id`, exact `output_contract` fields/paths, **talk goal** (defense / conference / group meeting / grant pitch), **target audience** (`general` / `cross_disciplinary` / `domain_expert` / `committee` / `group_meeting`), **strict speaking duration (`max_seconds`)**, exact `slide_count`, and language.

### Phase 2 — Audience-Calibrated Narrative Blueprint & Selection Log (Turns 6–10)
Write `/app/work/talk_plan.json` and audit it BEFORE building slides:
```sh
python3 "$S/talk_planner.py" /app/work/talk_plan.json --out-dir /app/work
```
- **Audience & Time Calibration**:
  - `general` / `cross_disciplinary`: 18–35% Motivation/Background with jargon unpacked; focus on core insight & real-world impact.
  - `domain_expert` / `committee` / `group_meeting`: concise background (≤22%), ≥45% Methods, Empirical Results, Controls/Ablations & Honest Limitations.
  - Keep main slides strictly within `max_seconds`, and match speaker-notes word count to each slide's allocated seconds (~135 English words/min or ~220 CJK chars/min).
- **Auditable Editorial Trade-offs (`selection_log`)**:
  - Explicitly document what was **kept in main slides**, what was **omitted**, and what was **deferred to backup/appendix slides**—with primary source locators and rationale so any reviewer can audit your curation!
- **One Verifiable Claim + Evidence Strength per Slide**:
  - Tag every slide with `claim`, `sources`, and `evidence_strength` (`direct_empirical` | `supporting` | `preliminary` | `limitation` | `context`).
- **4-Category Q&A Defense Matrix (`qa_bank` + optional `role: "backup"` slides)**:
  - Anticipate reviewer/audience follow-ups across **`mechanism`**, **`data_stats`**, **`baseline_control`**, and **`limitations`**, each bound to an exact primary source locator and slide/backup reference!

### Phase 3 — Template-Inherited PPTX & Talk Pack Synthesis (Turns 11–19)
**Save real working `.pptx` + `talk_outline.md` + `qa_defense_pack.md` + `speaker_sheet.md` early (by ~Turn 18)**:
```sh
python3 "$S/deck_adapter.py" /app/work/talk_plan.json /input /app/output/<slides.pptx>
python3 "$S/talk_planner.py" /app/work/talk_plan.json --out-dir /app/output
```
(Copy/rename only the deliverables permitted by `output_contract` under `/app/output`.)

### Phase 4 — Office Rendering, Contact Sheet & 12-Gate QA (Turns 20–27)
1. Render `.pptx` → `.pdf` + 150 DPI PNGs + `contact_sheet.png`:
   ```sh
   python3 "$S/ppt_render.py" /app/output/<slides.pptx> /app/output --dpi 150 --out-json /app/work/render_report.json
   ```
2. Run 12-gate PPT QA (`ppt_qa.py`) and inspect `contact_sheet.png` + slide PNGs visually:
   ```sh
   python3 "$S/ppt_qa.py" /app/output/<slides.pptx> --template /input/<target_template.pptx> --pdf /app/output/<slides.pdf> --png-dir /app/output --sources-json /app/output/<slides.sources.json>
   ```

### Phase 5 — Provenance Audit & `result.json` Contract Lock (Turns 28–33)
1. Audit evidence locators: `python3 "$S/provenance_audit.py" evidence /app/work/talk_plan.json /input`
2. Write `/app/output/result.json` matching exact `case_id` and `output_contract`, including audience/time calibration summary, selection log, Q&A pack references, and honest uncertainties.
3. Validate contract & files: `python3 "$S/provenance_audit.py" contract /input/case.json /app/output/result.json <artifacts...>`

---

## Minimal Self-Test

Dependencies: Python 3.10+, `python-pptx`, `lxml`, `Pillow`, `PyMuPDF`.
```sh
python3 "$S/self_test.py" /app/work/selftest_talk_org
```

## 本版核对方法

检查问答的答案、来源编号与引用页码。对要求逐字引用的数字，在 qa_bank 或页面 qa 的条目中填 facts 数组，每项包含 source 和 literal。literal 必须同时出现在引用的 quote 与答复中。复核原文后再填写证据，图像证据另行读图。对照测试覆盖不存在的编号、超出页数和引文数值不符。

以上对照采用本地合成数据，正式评测由平台独立完成。
