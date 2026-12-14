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

## 导出后逐页检查

运行 python render_review.py 成品.pdf，或查看导出报告 render_review。按页码和坐标复查越界、缺字、文字重叠和后绘制图片遮挡。遇到 review 时对照 PNG 核实，修复后重导。无可检索文字时人工逐项核对标签。no_flags 仅代表未触发几何检查，仍需核查数据和视觉效果。

## 口头陈述与彩排

逐字稿设 notes_mode 为 script，提示性备注用 outline。cjk_cpm 和 english_wpm 可按彩排实测速率设置，默认每分钟 220 字和 135 词。各页 pause_seconds 是翻页、演示与停顿用时，包含在该页 seconds 内。核对 talk_outline.md 中的实际页码、计划结束时间和需要压缩的秒数。先压缩重复背景，保留核心比较与限制。备用页不占用主讲时间。提纲的朗读时间只反映已写出的内容。为口头关键数字在页内声明 facts，例如 [{"source":"E3","literal":"91.4%"}]，确保引用摘录与 claim 或 notes 匹配，并另用 provenance_audit.py 对照原始材料。

## 交付前复核

按工作单填写 result.json 后运行 python preflight.py /input/case.json /app/output/result.json。artifacts 内的文件会自动核对；其他位置的交付物在命令末尾逐个追加相对路径。缺文件、打不开或合同字段错误时，修正后重跑。若状态为 review，逐项核实 manual_review。valid 仅指已实现的检查通过，另需核对自然语言要求、图文可读性和原始证据。文件哈希只证明文件身份。

## 按证据组织正文

新建浅底页时，若有 2 至 4 组可核对的结果，可用 evidence_rows 代替正文项目符号。页面使用标题加正文版式，fields 只填写标题 idx 0，body_idx 默认 1。原页局部编辑、整页迁移、深色模板或需保留正文样式时沿用原 fields。正文例子如下。

    "evidence_rows": [{"source":"E1","label":"91.4%","text":"300 次循环后的容量保持率。","literals":["91.4%","300"]}]

按材料替换示例。source 必须已列入本页 sources，对应原文摘录需包含 literals 全部实测值和单位。short_name 可在 evidence 各条目中指定可读来源简称。自动核对摘录、原生文本和来源位置后，仍需检查文字含义、比较基准、条件和推算过程。投影预览里检查各行对齐和数字可读性。复杂表格与图像另用显式布局。

遇到推算值可在页面声明 changes_from_data。每项填写 before 和 after，二者各自包含 source 和带单位的 literal。kind 为 percentage_points 时从两个百分数相减，relative_percent 则按正基准计算相对变化率。decimals 默认 1，中文百分点设 lang 为 zh。正文注明推算依据，原始条件、单位和分组需人工判断是否可比。
