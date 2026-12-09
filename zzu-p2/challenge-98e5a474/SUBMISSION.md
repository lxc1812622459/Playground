# 科研示意图生成与编辑

## 好任务

先从材料识别对象、空间层级、尺度、先后关系与流向。空间包含关系用有名分区，时间顺序用单独的箭头，因果箭头需要原文依据。对照组共用尺寸编码；量纲不一致的量不共用色阶。编辑任务先复制起始 SVG，枚举需改的标签、属性和应保留项目。需要改变拓扑时在副本中更新对象与连线并复核相邻边。

## 好作品

工作目录可为 /app/work。用 `python /skills/weekly-skill/deliver.py JOB_JSON MATERIAL_ROOT OUTPUT_DIR`。按实际任务生成 job，模式为 create 或 edit。evidence 中每项指向实际文件：PDF 用页号和引文或页内 box_pt 加 observation；文本用起止行和引文；SVG 用元素 ID 和引文。节点、边、修改、数据行的 source 均引用相应键。用 panels 和各实体的 panel 表达空间包含，边的 kind 见示例，折线拐点可显式指定。编辑时传 starting_svg 和 changes（id、field、before、after、source），几何类修改还需 allow_geometry。导出指定实际版芯宽度、DPI 与必需标签，生成 SVG、PDF、PNG 和含文件哈希的 audit.json。输出目录与源目录分开。负对照：将任一摘录改成同页中不存在的文本，运行应报错，且不得将失败输出登记为成功。

以实际导出的 PNG 检查所有对象、边端点、线条遮挡和图例；与源材料逐项复核语义。脚本仅验证摘录位置或图框可渲染，科学判断由执行者完成。复杂已有 AI/PPTX 文件使用案例环境原生工具保留原对象。必要时替换渲染器以保留特定字体、透明背景或满足嵌字要求。

## 好效果

本地合成案例可复跑。例子和逐项预期见 example.py 和 CHECKS.md。对照方式是保持同一输入，仅改错一个来源摘录，检查工具能否识别。正式三例上的质量、效率及相对基础 Agent 的增益由平台评分。

## 本次改进及复核范围

对源图或工艺说明列出实体、层级、相对位置及必须保留的图面元素。对照已有 SVG 时优先编辑稳定 ID；新图显式核对连线两端。真实显微图或有标定的面板支持 diagram.scale_bars，指定 at、value、units、canvas_units_per_unit、calibration_note 和 source。换算按标定与图像最终缩放求出；示意图不具有真实比例时应标明示意并省略比例尺。图面注释和标尺可独立编辑。

对于 Word 来源可用 locator={"paragraph":1} 或 {"table":1,"row":1,"column":1}（正文段落或表格 XML 单元，从 1 起）；Excel 使用 {"sheet":"实际表名","cell":"B3"} 并提供实际引文。Excel 读取需要 openpyxl。带有未缓存公式的空单元格须从原工作簿核实。

实际固定案例及白板增益由平台运行。公开目录见 GITHUB_URL.txt。
