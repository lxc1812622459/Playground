# 科研数据图表生成与编辑 · 修订版

## 好任务

图表在绘制或改样式时容易失去与数据列、试验条件或误差含义的对应。这个 Skill 为每个可编辑数据图元保留原数据位置，并记录需要保留的元素和实际改动。

## 好作品

加载 `SKILL.md` 后按具体工作单使用。`chart.py` 读取 CSV、TSV 或 XLSX，覆盖单面板和多面板折线、散点及分组柱状图，生成带图元 ID 的 SVG、PDF、PNG 和来源 JSON。脚本依赖 Python 3 和 matplotlib，读 XLSX 时需 openpyxl。使用 lxml 的 `svg_audit.py` 可进行带旧值检查的 SVG 修改，并核验其余 XML 是否保持；`figure.py` 提供标准库的简单编辑方式。详细参数、异常处理和验证步骤见 `SKILL.md`。

## 好效果

较首版增加了工作表和行级定位、多面板并排、非对称误差、按系列的非颜色区分、轴范围校验和原始矢量图变更核验。合成样例用于复现接口与检查。正式得分及使用增益以平台运行结果为准。

## 最小调用示例

合成 CSV 的表头为 `group,reading,sd`，接两行 `A,3,0.2` 和 `B,4,0.5`。运行 `python3 chart.py sample.csv EXAMPLE.json demo`。预期得到两根可编辑柱、两组对称标准差线和对应源数据行记录。工作表及非对称区间示例见 `EXAMPLE_ASYMMETRIC.json`。创建 `Summary` 工作表，在第二行写 `Day,Mean,Treatment,Lower,Upper`，例如填 `1,3,Control,2,5` 和 `3,4,Sample,3.5,5.25`。运行 `python3 chart.py sample.xlsx EXAMPLE_ASYMMETRIC.json workbook-demo`。预期两组样本点及对应非对称置信区间，并能在来源记录找到 `Summary` 的第 3、4 行。


## 正式案例的交付核对

新增输入表 sample.csv，可直接运行 `python chart.py sample.csv EXAMPLE.json demo`；随后执行 `python verify.py demo/chart-sources.json . demo/chart.svg --dpi 300 --label Group`。核验命令重新读取原始 CSV/TSV/XLSX，逐行核对横纵值、系列、样本量、误差上下界、SVG 数据图元与误差图元，并验证 PNG/PDF 实际尺寸。多表时 source root 对应配置文件内的相对路径，单表时为数据文件所在目录。对原 SVG 的样式或标签定向编辑用 `python edit_chart.py ORIGINAL.svg edits.json DEST`。edits.json 的字段见 EDIT_EXAMPLE.json；按真实 SVG 的 ID 以及旧值填写 changes，source 给出真实工作单或材料定位。编辑后从同一 SVG 重导出 PDF/PNG 并核验指定标签、记录源文件及所有输出哈希。特殊字体、滤镜或外部链接资源需要使用案例指定的渲染器并查看预览。

最后按实际 /input/case.json 中的 output_contract 生成 /app/output/result.json。字段名、路径、case_id、证据与不确定性取自当前工单。可运行 `python check_result.py /input/case.json /app/output/result.json FILE [FILE ...]`。它校验常见结构的必需字段以及列出的文件；对自然语言契约逐条阅读并核实。缺少可编辑原稿、数据或软件时，保留能核实的部分并按工单说明限制。示例仅用于本地自测。验证依赖 Python 3.10+、Pillow、PyMuPDF；表格及 SVG 按原说明安装依赖。
