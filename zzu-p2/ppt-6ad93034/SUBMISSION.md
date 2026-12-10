# 学术 PPT 生成与编辑（Academic PPT Generation & Versioned Editing Studio）

## 好任务

科研人员在汇报迭代中，既需要从零基于模板生成结构完整的学术演示稿，更需要**针对已有演示稿进行多轮可控编辑**（压缩篇幅、切换受众/语言、更新真实数据图与表格），同时杜绝“改一页坏整册、数字被按印象取整、插入占位假图、导出 PDF 后塌版漏字且无法回退”等高频问题。

## 好作品

本 Skill 以纯 UTF-8 文本形式提供全套学术 PPT 生成、真实图表插入与版本化迭代工具链（不含任何二进制文档）：

- **`deck_adapter.py` + `template_inspector.py` + `native_chart.py`**：继承真实模板母版/版式/主题色与中英文字体；支持新建页面、真实 PDF 250 DPI 图框裁切/实数据图插入（零拉伸）、主题色原生表格、内嵌 Excel 图表保真迁移、run 级样式保留手术编辑及 `speaker_sheet.md` 输出。
- **`deck_diff.py`（核心迭代差分与防篡改模块）**：对 `before.pptx` 与 `after.pptx` 做逐页 C14N XML 差分，严格拦截**误改未指定页**；自动提取前后数值与单位（`%`、`°C`、`MPa`、`p<`、`n=`）防止改写文案时意外改动或四舍五入实验数据；输出含原版 SHA-256 回退记录的 `revision_log.json` 与逐页 `Before | After | Diff` 三联对比图。
- **`ppt_render.py` + `ppt_qa.py` + `source_inspector.py` + `provenance_audit.py`**：LibreOffice/PowerPoint 高清导出 PDF + 150 DPI PNG + `contact_sheet.png` 总览，12 项自动版面/拉伸/字号/一致性门禁及 `output_contract` 校验。

## 好效果

运行 `python3 self_test.py ./selftest_gen_edit` 完成正对照 + 5 项负对照本地实测（合成演示不代表平台正式测试分）：

1. **正对照**：基于 16:9 模板新建 4 页含真实实数据图表的学术 PPT → 定向改写第 2 页为“评审压缩版”（保留所有精确数值与单位）→ `deck_diff.py` 确认未改动页 `1, 3, 4` C14N 零改动且数值零漂移、PowerPoint 实渲与 12 项 `ppt_qa.py` 全部 `pass` 并输出三联视觉 Diff 图。
2. **5 项负对照全部拦截**：误改未授权页（`--allow-page 2` 却改动第 3 页）→ `deck_diff.py` 报错拦截；未授权改动实验数值 → `deck_diff.py` 报数值漂移告警；拉伸图表 >3% → `ppt_qa.py` 报错；7.5pt 压字 → `ppt_qa.py` 报错；错误 `case_id` → `provenance_audit.py` 报错。
