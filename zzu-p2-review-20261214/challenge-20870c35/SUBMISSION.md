# 按听众与时长组织学术汇报的 Skill（Academic Talk Organizer Studio）

## 好任务
学术汇报成败的关键不仅是排版，更在于**面向特定听众与严格时长的内容组织、取舍透明与答辩追问准备**。基础 Agent 往往按论文目录平铺、不懂按听众调整背景与实证比例、页数与讲稿时长失配、缺少取舍说明和 Q&A 备答。

## 好作品
- **`talk_planner.py`（核心听众与时长组织引擎）**：
  - 内置 5 类学术听众画像（`general` / `cross_disciplinary` / `domain_expert` / `committee` / `group_meeting`），自动校验背景铺垫与核心方法/结果时间占比是否匹配听众；
  - 自动估算中英文演讲备注朗读耗时（中文 ~220 字/分，英文 ~135 词/分），拦截讲稿超预算或页时失配；
  - 强制记录 **`selection_log`（保留 / 删减 / 下沉备用页的取舍理由与原文定位）** 与每页 **`evidence_strength`（证据强度标注）**，让取舍过程完全可复核；
  - 校验 4 类答辩追问矩阵（`mechanism` / `data_stats` / `baseline_control` / `limitations`），并自动输出 `talk_outline.md`、`qa_defense_pack.md` 与 `talk_plan_audit.json`。
- **`deck_adapter.py` + `template_inspector.py` + `ppt_render.py` + `ppt_qa.py` + `provenance_audit.py`**：继承目标模板输出含主报告页 + 备用答辩页的可编辑 `.pptx`、PDF + 150 DPI PNG + `contact_sheet.png` 及 `output_contract` 强校验。

## 好效果
运行 `python3 self_test.py ./selftest_talk_org` 实测通过（合成示例不代表平台正式测试分）：
- 正对照：针对 `committee`（答辩委员会）与 300s 时长，组织 4 页主报告 + 1 页备用答辩页（含 `selection_log` 与 4 类 Q&A 备答包），`talk_planner.py` + PowerPoint 实渲 + 12 项 `ppt_qa.py` 全部 `pass`；
- 5 项负对照全部精准拦截：时长超预算、专家/委员会听众背景铺垫过度（>25%）、演讲备注字数严重超时、Q&A 缺失原文溯源、错误 `case_id`。

## 本版核对方法

检查问答的答案、来源编号与引用页码。对要求逐字引用的数字，在 qa_bank 或页面 qa 的条目中填 facts 数组，每项包含 source 和 literal。literal 必须同时出现在引用的 quote 与答复中。复核原文后再填写证据，图像证据另行读图。对照测试覆盖不存在的编号、超出页数和引文数值不符。

以上对照采用本地合成数据，正式评测由平台独立完成。
