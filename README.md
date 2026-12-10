# Playground — ZZU Station Period 2 Skills (`zzu-p2`)

Specialized, source-grounded Agent Skills for all 9 challenges of **玻尔 AI 产品周赛 · 郑州大学分站赛 · 第二期（科研绘图与学术 PPT）**.

| # | Challenge | Skill Directory | Key Specialization |
| :-: | :--- | :--- | :--- |
| 1 | 实验装置图与技术路线图 | [`zzu-p2/challenge-9034312d`](zzu-p2/challenge-9034312d) | 14 scientific equipment icons, 8 dual-encoded flows, obstacle-avoiding A* routing, multi-stage roadmaps, 10-gate visual QA |
| 2 | 学术 PPT 模板与格式适配 | [`zzu-p2/ppt-710fbc72`](zzu-p2/ppt-710fbc72) | OOXML theme/font extraction, 4:3→16:9 migration, native Excel chart transfer, zero-stretch figures, 12-gate batch consistency QA |
| 3 | 生物机制图与通路图 | [`zzu-p2/challenge-83d4f050`](zzu-p2/challenge-83d4f050) | SBGN entity shapes (italic genes vs upright proteins, complexes, receptors), phospholipid bilayers, 10 bio-arrows, `log2FC` colorbar, 12-gate bio QA |
| 4 | 论文转学术 PPT | [`zzu-p2/ppt-c7b80f0d`](zzu-p2/ppt-c7b80f0d) | IMRaD PDF parser & Figure/Table `box_pt` indexer, assertion-evidence rewrite, phantom-citation & notes-non-duplication 14-gate QA |
| 5 | 科研数据图表生成与编辑 | [`zzu-p2/challenge-1bd90d8a`](zzu-p2/challenge-1bd90d8a) | 7 chart types (`bar`/`barh`/`line`/`scatter`/`box`/`violin`/`heatmap`), Nature/Science/Cell presets, uncached Excel formula guard, 1:1 row-to-SVG audit |
| 6 | 科研示意图生成与编辑 | [`zzu-p2/challenge-98e5a474`](zzu-p2/challenge-98e5a474) | Multi-panel `A/B/C` layout, layered cross-section stacks, inset magnification rays, calibrated scale bars, surgical `<tspan>`/CSS SVG editing |
| 7 | 学术 PPT 生成与编辑 | [`zzu-p2/ppt-6ad93034`](zzu-p2/ppt-6ad93034) | Template-inherited generation, run-preserving surgical edits, slide-by-slide C14N & numeric-drift revision diffing (`deck_diff.py`) |
| 8 | 学术汇报内容组织 | [`zzu-p2/challenge-20870c35`](zzu-p2/challenge-20870c35) | 5 audience pacing profiles, CJK/EN speaking-rate check, auditable `selection_log`, evidence-strength tags, 4-category Q&A defense pack + backup slides |
| 9 | 图形摘要 (Graphical Abstract) | [`zzu-p2/graphical-abstract-7030fff2`](zzu-p2/graphical-abstract-7030fff2) | Deterministic Problem → Method → Results → Takeaway layout, 4 journal aspect presets, source-bound KPI cards & proportional mini bar charts |

Every skill directory is self-contained (pure UTF-8 text files, zero binaries, zero symlinks) and ships with a reproducible `self_test.py` covering both positive workflows and 5 negative controls.
