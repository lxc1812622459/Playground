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

## 导出后逐页检查

运行 python render_review.py 成品.pdf，或查看导出报告 render_review。按页码和坐标复查越界、缺字、文字重叠和后绘制图片遮挡。遇到 review 时对照 PNG 核实，修复后重导。无可检索文字时人工逐项核对标签。no_flags 仅代表未触发几何检查，仍需核查数据和视觉效果。

## 数值与表格核对

对论文中的核心比较逐条声明 facts。保留原文的单位、正负号及不等号。例如 {"source":"E_ABS","literal":"94.2%","table_cell":{"row":"10% Z-Scheme","column":"60-min Removal"}}。table_cell 采用表格首列行名与首行列名，重复时补充 shape_id。先对照原文确认行列含义，再生成并复查保存后的 PPTX、导出 PDF。数值出现在错误行列时即使其他位置也写了相同数值仍需修复。复杂合并表头、图中数字和未声明的事实需人工逐项比对。

## 交付前复核

按工作单填写 result.json 后运行 python preflight.py /input/case.json /app/output/result.json。artifacts 内的文件会自动核对；其他位置的交付物在命令末尾逐个追加相对路径。缺文件、打不开或合同字段错误时，修正后重跑。若状态为 review，逐项核实 manual_review。valid 仅指已实现的检查通过，另需核对自然语言要求、图文可读性和原始证据。文件哈希只证明文件身份。

## 按证据组织正文

新建浅底页时，若有 2 至 4 组可核对的结果，可用 evidence_rows 代替正文项目符号。页面使用标题加正文版式，fields 只填写标题 idx 0，body_idx 默认 1。原页局部编辑、整页迁移、深色模板或需保留正文样式时沿用原 fields。正文例子如下。

    "evidence_rows": [{"source":"E1","label":"91.4%","text":"300 次循环后的容量保持率。","literals":["91.4%","300"]}]

按材料替换示例。source 必须已列入本页 sources，对应原文摘录需包含 literals 全部实测值和单位。short_name 可在 evidence 各条目中指定可读来源简称。自动核对摘录、原生文本和来源位置后，仍需检查文字含义、比较基准、条件和推算过程。投影预览里检查各行对齐和数字可读性。复杂表格与图像另用显式布局。

遇到推算值可在页面声明 changes_from_data。每项填写 before 和 after，二者各自包含 source 和带单位的 literal。kind 为 percentage_points 时从两个百分数相减，relative_percent 则按正基准计算相对变化率。decimals 默认 1，中文百分点设 lang 为 zh。正文注明推算依据，原始条件、单位和分组需人工判断是否可比。
