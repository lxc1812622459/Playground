---
name: academic-talk-organizer
description: "Execute 学术汇报内容组织 work orders with audience/duration storyline planning, bilingual speaking-time pacing, assertion-evidence slide-to-source mapping, backup Q&A slides, template-inherited PPTX + 150 DPI contact-sheet rendering, and numeric fact checking."
---

# 学术汇报内容组织

## 1. 先清点汇报场景、材料与模板（前 4 轮）

1. 读取 `/input/case.json`、`/input/task.md` 和 `environment/resources.yaml`，确认真实 `case_id`、受众类型（组会/开题/中期/答辩/基金评审/学术会议）、总时长（`max_seconds`）、目标页数、语言、模板与 `output_contract` 字段。
2. 一键清点源材料（150 DPI 渲染 PDF 页面并检测未缓存 Excel 公式）、目标模板与可用中英文字体：
   ```sh
   S=/skills/weekly-skill
   python3 "$S/source_inspector.py" /input --previews /app/work/source_previews --out /app/work/source_inventory.json
   python3 "$S/template_inspector.py" /input/<target_template.pptx> --out /app/work/template_spec.json
   python3 "$S/font_utils.py" --cjk
   ```

## 2. 受众适配、叙事主线与时长控制（核心评分项）

- **按受众裁剪内容与叙事重心**：
  - **组会 / 导师**：突出实验细节、对照条件、误差/失败排查与下一步计划；
  - **开题 / 答辩 / 评审**：强化科学问题缺口、核心创新点、主结果证据链、局限性与可回答的 Q&A 备用页；
  - **会议同行**：高密度一页一主张（assertion-evidence），30 秒内切入核心痛点与结论。
- **严谨计时与备用页分离（`talk_planner.py`）**：
  - 每页主讲幻灯片设定合理 `seconds`，讲稿长度与时长匹配（中文字数与英文词数分开估算朗读语速），总时长严格控制在 `max_seconds` 内。
  - 附录/答辩备用页标记 `"role": "backup", "seconds": 0`，不挤占主讲预算，且计时表保留真实页码。
- **证据映射、数值核对与非重复讲稿**：
  - 每页围绕 1 条明确 `claim`，绑定精确 `sources`（论文章节/页码/图号/数据表）；关键数值与增减幅使用 `required_labels`、`evidence_rows` 与 `changes_from_data` 防止正负号写反、基准颠倒或单位混用。
  - 优先用 `crop_ref` 嵌入 250 DPI 原论文实图或原生表格，严禁占位图与虚构曲线；`notes` 提供页间衔接、讲解重点与高频 Q&A，不逐字复读页内要点。

## 3. 一键生成大纲、幻灯片与全链路质检（约第 16 轮前产出首版）

写好 `/app/work/deck_plan.json` 后，运行**一键交付命令**完成计时审核 + `talk_outline.md` 大纲生成 + 模板继承 `.pptx`（自动清空模板示范页与空框、核验 Linux 字体）+ PDF/150 DPI PNG/`contact_sheet.png` + `render_review` + `ppt_qa` + `fact_check`：
```sh
python3 "$S/deliver_talk.py" /app/work/deck_plan.json /input /app/output/<slides.pptx> --template /input/<target_template.pptx>
```
- **预算与直接编辑兜底（64 轮 / 900 秒）**：若遇到极复杂版式，直接用 `python-pptx` 在真实模板上完成该页修改，再跑 `ppt_render.py`、`render_review.py` 和 `ppt_qa.py`。

## 4. 目视精修与合同锁死

1. 打开 `contact_sheet.png`、关键页 PNG 和 `talk_outline.md` 核验逻辑连贯性、时长分配、图注清晰度与版式无重叠/越界，必要时微调并重跑 `deliver_talk.py`。
2. 按 `/input/case.json` 原始 `output_contract` 写出 `/app/output/result.json`（含真实 `case_id`、大纲/时间预算、逐页证据映射、讲稿/Q&A 与诚实的 `uncertainties`）。
3. 交付前执行合同与文件完整性复核：
   ```sh
   python3 "$S/preflight.py" /input/case.json /app/output/result.json
   ```

## Execution contract

1. Read `/input/case.json` and `/input/task.md` before planning. Inventory actual input files and `environment/resources.yaml`.
2. Work in `/app/work`. Write provisional real deliverables to `/app/output` early, then revise after visual inspection. Never edit `/input` in place.
3. Ground every claim, number, figure, and Q&A answer in real source files; honestly record missing materials or uncertainties.
4. End with `/app/output/result.json` matching exact `case_id` and `output_contract` fields/paths under `/app/output`.

## 自测

```sh
python3 "$S/self_test.py" /app/work/selftest_talk
```
