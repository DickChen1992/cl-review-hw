# CL-Review-HW

面向 OrCAD Capture 原理图的强制分阶段、可恢复、证据驱动审核 Skill。

当前版本：**1.1.0**

## 能力

- 从 EDIF 2.0 `.edn/.edf` 和完整原理图 PDF 建立可追溯输入基线；
- 审核前确认板型（基带板 / 射频板 / 电源板 / 模块板），并以最复杂的基带板场景完成完整流程回归验证；
- 射频板拥有独立审核分支：优先核对链路增益、噪声系数、插入损耗等射频指标，强制检查电源纹波/噪声、偏置和控制退耦，并逐器件按规格书形成 RF Layout 要求矩阵；
- 电源板拥有独立审核分支：严格核对输入输出电压/电流、效率、损耗发热、纹波/稳定性和保护，强制审核输入输出接插件过流能力、输入输出测试点，并逐物理引脚列出每颗电源芯片的功能与连接；
- 模块板拥有独立审核分支：通常围绕单个模块，严格核对接口类型、电平标准、速率、线序、模块供电、I/O 域、每个模块引脚的作用、Datasheet 特别注意事项和 Layout 要求；
- 按“电源 → 主控 → 主要芯片 → 接口 → 原理图 DFM → 整板审核”执行；
- 逐颗列出主要芯片通信/控制接口；系统框图为可选输出，仅在用户明确要求时生成可编辑 draw.io 源文件和报告用 PNG；
- 电源阶段包含可选的上下电时序专项；
- 普通电阻、电容、电感、磁珠和普通/信号连接器不强制 Datasheet；有匹配资料时按资料参数审核，无资料时阻容感/磁珠按理想器件、普通信号连接器按理想接触处理，但连接器仍强制核对线序和引脚。电源板或模块板分支的输入/输出或大电流功率接插件/焊盘必须核对额定过流能力，缺少证据时保持未验证；
- 电源轨、时钟、复位及 UART/I2C/SPI/CAN 等低速通信接口强制检查测试点/可探测引出；
- 强制识别 SerDes、USB、PCIe、LVDS、以太网等高速接口，并给出阻抗、层叠、参考平面、等长、过孔、AC 耦合、保护及连接器过渡 Layout 建议；
- 提供可选测试要求，覆盖电源、上下电时序、时钟、复位、通信接口、连接器线序及按需选择的温度/EMC/ESD/浪涌项目；
- Datasheet 按“当前项目 → 本地资料库 → 立创商城 → 贸泽中国 → 厂商官网”获取并归档；
- 强制生成 `Datasheet/index.md`、状态文件、RefDes 覆盖矩阵、逐引脚覆盖矩阵、高速接口 Layout 约束和测试要求文件；
- 支持中断恢复、工程假设记录和可选软硬件接口对齐；
- 使用专用 `pdf` Skill 生成中文字体、宽表格和问题分级清晰的 PDF 报告。
- 支持局部原理图截图快速审核：将截图固定为底图，用红/橙/蓝圈注高/中/低风险，并在右侧生成中文评审意见栏和 Markdown 评审稿。

## 安装

将仓库放到 Codex skills 目录：

```bash
git clone https://github.com/DickChen1992/cl-review-hw.git ~/.codex/skills/cl-review-hw
```

也可将已有仓库目录 Junction/软链接到 `~/.codex/skills/cl-review-hw`。

## 依赖

- Python 3.10+；
- 局部截图标注需要 Pillow（`pip install Pillow`）和中文字体（Windows 微软雅黑/黑体，或 Noto Sans CJK/PingFang）；
- 可选的系统框图输出需要官方 `drawio` Skill（`jgraph/drawio-mcp`）以及 draw.io Desktop；Windows 未加入 PATH 时需在安装目录调用 `draw.io.exe`；
- PDF 导出需要 Chrome、Edge 或 Chromium；
- 浏览器化资料检索建议安装 `playwright` Skill；
- 正式 PDF 排版建议安装 `pdf` Skill。

## 快速开始

在待审核项目根目录执行：

```bash
python <skill>/scripts/review_state.py init \
  --project . \
  --schematic-name <schematic> \
  --revision <revision> \
  --scope full

python <skill>/scripts/parse_edif.py <schematic.edn> --project .
python <skill>/scripts/find_local_datasheets.py --project .
python <skill>/scripts/check_coverage.py --project . --require-complete
```

报告：

```bash
python <skill>/scripts/render_report_pdf.py \
  --input <report.md> \
  --output <report.pdf>
```

完整评审始终生成主要芯片接口清单 `review/major-chip-interfaces.md`。系统框图默认不输出；仅在用户明确要求时，使用 `drawio` Skill 输出：

```text
review/system-block-diagram.drawio
review/system-block-diagram.drawio.png
```

局部快速审核：

```bash
python <skill>/scripts/annotate_quick_review.py \
  --image <screenshot.png> \
  --findings <findings.json> \
  --output-png <quick-review.png> \
  --output-md <quick-review.md>
```

`findings.json` 格式、坐标和审核流程见 `references/quick-review.md`。

## 目录

```text
SKILL.md
VERSION
assets/       报告模板与 PDF 样式
references/   完整评审、快速审核、资料流程、恢复机制和报告参考
scripts/      状态、EDIF 解析、资料查找、覆盖检查、截图标注与 PDF 导出
tests/        最小回归样例
```

## 回归测试

```bash
python -m unittest discover -s tests -v
```

## 私有数据

审核网表、原理图 PDF、Datasheet 和生成的报告不应提交到本 Skill 仓库。`.gitignore` 默认排除常见审核产物目录；仍应在提交前检查 `git status`。
