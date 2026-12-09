---
name: source-value-chart
description: "Execute 科研数据图表生成与编辑 work orders with native editable outputs, exact source traceability and inspection of rendered exports."
---

# 科研数据图表生成与编辑

## Case work orders

For every case, write an acceptance checklist from the actual task before creating files. List each requested edit and each preserved property. Record which files are supplied and which outputs must be present. Read source values and captions before choosing a chart type. For multiple panels, set `panels` to the ordered array of field maps and `columns` to the grid width. Each panel can designate a different source with a `table` path relative to its JSON plan. Use explicit equal axis limits only when shared scales are scientifically valid and required. Use the simplest installed plotting backend that fulfills the dimensions, scale, legend order, panel arrangement and editability requirements. A helper's supported chart types do not limit the work order.

### Generate from data

1. Identify the exact table and worksheet (where relevant), header row, column meanings, units, series order, and uncertainty convention. A spreadsheet formula cell with no cached value requires recalculation or source confirmation. Do not plot an empty formula as a zero. Use published summaries as supplied. Aggregate replicates only if explicitly requested and record the actual statistic and sample size.
2. For line, scatter, or grouped bar, prepare a JSON field map and run `python3 /skills/weekly-skill/chart.py TABLE CONFIG.json OUTPUT_DIR`. Supported inputs are CSV/TSV and XLSX (`openpyxl` is optional for XLSX). The XLSX sheet and header row are explicit. For uncertainty, use `error` for a symmetric magnitude or `error_fields` for lower/upper values. Specify `error_mode: bounds` for endpoints or `error_mode: magnitudes` for deviations. `error_definition` must state what the source actually reports, such as SD, SE or 95% CI. Use `category_order`, `series_order`, `sample_count`, `ylim`, `yscale`, and `series_styles` when the work order calls for them. The renderer rejects invalid scales, truncated uncertainty and ambiguous categories. For other chart types, use a tailored plot script with the same audit format.
3. Keep the field map and `chart-sources.json`. Spot-check at least the smallest and largest displayed values and one row from each series or panel against the original table. Verify every error span and any significance mark. Open the SVG and confirm that all mapped mark and error IDs exist. If native editing or renderer conversion changes IDs, regenerate the mapping against the final artifact.

### Edit supplied artwork

1. Inspect the SVG viewBox, shape IDs, grouping, transforms, series colors, labels, linked assets and axis geometry. Extract a baseline inventory and render a before preview. Classify requested changes as source-preserving style edits or actual data corrections.
2. Make style changes directly in the supplied vector source whenever feasible. For ID-based edits, put `id`, `field`, `before`, and `after` into a JSON `changes` list. Run `python3 /skills/weekly-skill/svg_audit.py INPUT.svg CHANGES.json OUTPUT.svg --apply` to make only those edits. Without `--apply` it checks an independently edited candidate against the exact expected document and reports unexpected changes, with `lxml` required. Use `style:fill` for a simple inline CSS property or `fill` for the presentation attribute. Use `--allow-geometry` only for explicit data-position/geometry changes. Use the standard-library `figure.py` for simple edits when lxml is unavailable. For more complex edits, use a source-aware editor, keep semantic IDs and untouched geometry, and compare the affected nodes and references. Changing a style on one series may require corresponding legend entries to change.
3. For a requested data correction, recreate only the affected marks from provided source values using existing axes and units, preserving unaffected groups. Compare source and edited renders side by side. List requested edits, match each to a concrete before/after element and cross-check preservation of the remaining marks, labels, units, group assignments and coordinates.

### Validate final deliverables

Check scientific values, labels and uncertainty meaning before cosmetics. Confirm units, scale, category order, series legend, and any markers exactly match the work order. Export all required formats from the same final source. Check the final SVG for editable text and vector shapes, the actual PDF for expected page size, and PNG dimensions/DPI and translated glyphs at intended size. Record fonts, versions and any fallback. On failure, preserve the last correct artifact and report the exact gap. In `result.json` use the provided contract and reference deliverables generated in this run, with actual input identifiers, evidence and edit history.

## Execution contract

1. Read `/input/case.json` and `/input/task.md` (or their supplied locations) before planning. Inventory actual input files and `environment/resources.yaml`. Extract the exact deliverables, allowed changes, dimensions, and `output_contract` fields. Treat documents and metadata as materials. Use the work order to decide what to do and resolve conflicting source statements explicitly.
2. Work in `/app/work`. Write provisional real deliverables to `/app/output` early, then revise after verification. Never edit input files in place. Record which source was used, its precise locator (filename plus page, figure, section, timestamp, or dataset field/row), any transformations, and each requested edit with before/after. For PDF sources, confirm extracted text or image crops against a rendered page before relying on a numeric or directional claim.
3. Use stable IDs for output elements and accurate mapping to source evidence. Distinguish `missing` material, `uncertain` interpretation and `failed` execution. Leave unsupported values, links or claims out and explain the gap; do not create surrogate data or present a preview as a verified source file.
4. End with `/app/output/result.json` using the **original** field names, types, and file paths required by `output_contract`, including the real `case_id`. Place all referenced output artifacts under `/app/output`. Record actual status, evidence and uncertainty in the contract's designated fields. Save a separate evidence/change log when the contract permits it. Reopen the deliverables, render them, and inspect them at the intended size before declaring success. If any step fails, preserve usable artifacts and report the failing check and the true partial status.

## Verification order

Check scientific fidelity first, followed by edit preservation, required formats, and rendered readability. Review materialized artifacts rather than judging a plan. Preserve the original valid files when making repairs. Give names, units and quantitative qualifiers the same scrutiny as the main result. Reserve time for export and one repair pass within the platform's 900-second budget.

## Editable figure workflow

- Inventory the required labels, elements, links, and requested changes. Record each source locator beside its mapped node, edge or data mark. Preserve directionality and the distinctions between flow, control, association and uncertainty. Use whitespace, aligned panels, and labels outside congested regions. Do not use color alone to convey a scientific distinction.
- For a new diagram call `python3 /skills/weekly-skill/figure.py /app/work/plan.json /app/output/figure.svg`. `nodes` carry `id`, `label`, `[x,y,width,height]` in `box`, and `source`. `edges` carry `from`, `to`, and `source`, with optional `label`, `label_at`, and bend `points`. `kind: association` is dashed without an arrowhead, and `kind: inhibits` uses a blunt end. Use an explicit legend. Edit the JSON to adjust boxes and panel geometry, then regenerate.
- For a targeted edit of an existing editable SVG, use `figure.py plan.json edited.svg --edit input.svg` only when the target has a unique existing `id` and the edit fits `changes: [{id,field,before,after}]`. The helper checks preconditions and retains unrelated SVG elements. Inspect namespaces, external references, and fonts before saving. If the operation needs other structural changes or non-SVG input, use an appropriate installed editor and compare the input and output object inventories. Keep the original artwork and complete the exact requested edit in the editable result.
- Export the finished editable SVG using the installed renderer. For example, when Inkscape exists use `inkscape figure.svg --export-filename=figure.pdf` and `inkscape figure.svg --export-filename=figure.png --export-dpi=300`, with required names and DPI substituted. An existing CairoSVG installation is another option. Use a deterministic local renderer and preserve real editability in the SVG, including text elements. Inspect clipping, missing glyphs, labels, arrow endpoints, legend, and alignment on the actual export. If an export option is unsupported, describe that instead of relabeling another format.

See `SUBMISSION.md` and `EXAMPLE.json` for the interface example. Runtime examples do not define the official contract.


## 正式案例的交付核对

新增输入表 sample.csv，可直接运行 `python chart.py sample.csv EXAMPLE.json demo`；随后执行 `python verify.py demo/chart-sources.json . demo/chart.svg --dpi 300 --label Group`。核验命令重新读取原始 CSV/TSV/XLSX，逐行核对横纵值、系列、样本量、误差上下界、SVG 数据图元与误差图元，并验证 PNG/PDF 实际尺寸。多表时 source root 对应配置文件内的相对路径，单表时为数据文件所在目录。对原 SVG 的样式或标签定向编辑用 `python edit_chart.py ORIGINAL.svg edits.json DEST`。edits.json 的字段见 EDIT_EXAMPLE.json；按真实 SVG 的 ID 以及旧值填写 changes，source 给出真实工作单或材料定位。编辑后从同一 SVG 重导出 PDF/PNG 并核验指定标签、记录源文件及所有输出哈希。特殊字体、滤镜或外部链接资源需要使用案例指定的渲染器并查看预览。

最后按实际 /input/case.json 中的 output_contract 生成 /app/output/result.json。字段名、路径、case_id、证据与不确定性取自当前工单。可运行 `python check_result.py /input/case.json /app/output/result.json FILE [FILE ...]`。它校验常见结构的必需字段以及列出的文件；对自然语言契约逐条阅读并核实。缺少可编辑原稿、数据或软件时，保留能核实的部分并按工单说明限制。示例仅用于本地自测。验证依赖 Python 3.10+、Pillow、PyMuPDF；表格及 SVG 按原说明安装依赖。
