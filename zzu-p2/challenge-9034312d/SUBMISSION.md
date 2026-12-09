# 实验装置与技术路线图

## 好任务

当一张图同时表示物料排出和计数信号时，混用一种箭头会使读者误解物料的去向。图中哪些连接由材料支持、编辑时改动了哪些标签，也应能由下一位使用者复核。本作品覆盖装置拓扑与局部编辑。

## 好作品

先从真实材料形成证据清单，再为装置和接口建立来源索引。一次运行生成可编辑 SVG、物理尺寸确定的 PDF、指定分辨率的 PNG 及审计记录。PDF 文字可按页和摘录校验；图中证据使用从页面左上角计算的点坐标矩形 `box_pt`、页码及审阅者观察。程序记录裁切图像的哈希，科学含义由读图者判断。缺失依据、端口方向冲突、原图旧值不符等均会报出具体原因。

## 好效果

本地验证覆盖公开雨量计装置、合成并行技术路线、从原 SVG 定向编辑标签。测试检查图元与端口、PDF 与 PNG 尺寸、修改范围。故意使用错误原文行、反向端口和错误标签旧值时，三项均触发错误。尚无这版与基础 Agent 在正式案例上的对照分数。

## 复现实例

从 Skill 根目录执行，Python 3.10+，本地验证环境使用 PyMuPDF 2.1、Pillow 12.2.0 和 lxml 6.1.1。图形助手仅用标准库，依赖安装和离线替代入口见 SKILL.md。

```sh
python3 deliver.py examples/create.json examples demo
cp examples/source.txt demo/source.txt
python3 deliver.py examples/edit.json demo demo
```

第一步把观测记录分送两条并行审核路径再汇合。第二步使用同一 SVG，把 Report 改为 Review summary，生成独立的新文件及变更记录。均为示例。

公开装置实例使用美国国家气象局的 [Choosing a Personal Weather Station，第 4 页](https://www.weather.gov/media/epz/mesonet/CWOP-PWSintro.pdf#page=4)。将该 PDF 保存为 demo/nws.pdf，然后运行 `python3 deliver.py examples/nws-demo.json demo demo`。示例将漏斗、翻斗、排水口、磁铁和干簧开关、计数器整理为功能连接图。原始 PDF 中第 4 页右上角的小图是图元和连接的视觉依据。输出宽 165 mm，分辨率 300 dpi，元素位置为示意。

复杂原图、中文字体和特殊单位需要逐案查看最终渲染。助手不自动识别论文中的部件，也不自动验证科学解释。正式输出请使用实际 case.json 所列字段和文件名，案例示例仅用于说明调用方式。


## 正式案例的交付核对

在材料已明确起点、终点、接口方向后，可对无 via 的边设置 auto_route=true。路由器寻找避开已有部件的正交线路并优先减少转弯，保留固定端口；图例位置和不同线之间的视觉间距仍要看成图。手工 via 优先。生成后运行 `python verify.py demo/review.audit.json examples demo/review.svg`，根据工单补 --width-mm / --dpi / --label。它重新打开三个导出件，校验来源哈希、图元 ID、端口地址以及实际 PDF 尺寸与 PNG 像素。编辑任务还独立从原 SVG 重放改动，与最终 SVG 逐项对照。

最后按实际 /input/case.json 中的 output_contract 生成 /app/output/result.json。字段名、路径、case_id、证据与不确定性取自当前工单。可运行 `python check_result.py /input/case.json /app/output/result.json FILE [FILE ...]`。它校验常见结构的必需字段以及列出的文件；对自然语言契约逐条阅读并核实。缺少可编辑原稿、数据或软件时，保留能核实的部分并按工单说明限制。示例仅用于本地自测。验证依赖 Python 3.10+、Pillow、PyMuPDF；表格及 SVG 按原说明安装依赖。
