---
name: cl-review-hw
description: Run staged, resumable, evidence-backed schematic reviews of OrCAD Capture designs from readable EDIF 2.0 netlists and complete schematic PDFs. Cover power, main controllers, major chips, interfaces, schematic-stage DFM, whole-board closure, optional power sequencing and hardware-firmware alignment, then produce Markdown and professionally typeset PDF reports. Treat general R/C/L/ferrite beads as ideal devices and resolve datasheets locally before SZLCSC, Mouser China, or manufacturer fallback. Use for .edn/.edf OrCAD schematic review. Do not accept encoded DSN/PST as readable netlists or treat schematic DFM as PCB sign-off.
metadata:
  version: "1.0.0"
  short-description: Resumable, evidence-backed OrCAD schematic review
---

# CL-Review-HW

先建立可追溯输入、全板连接事实和可恢复的审核状态，再按固定顺序完成证据审核并输出正式报告。

## 适用边界

- 本 Skill 用于 OrCAD Capture 的 `.edn/.edf` 可读网表 + 原理图 PDF。
- 不把 `.dsn`、`.opj`、编码/二进制 Allegro `.dat` 或截图当作可解析连接数据。
- 原理图阶段 DFM 不等于 PCB DFM；间距、走线、铜皮、焊盘、钢网、机械、热和 EMC 实测必须留给 PCB/样机阶段。
- `.epro2`、`.kicad_sch`、`.SchDoc` 等非 OrCAD 项目优先使用 `hw-review`。OrCAD `.edn/.edf` 正式评审使用本 Skill 的六阶段和理想阻容感/磁珠规则。

## 必需输入

| 输入 | 接受格式 | 最低要求 |
|---|---|---|
| 可读网表 | 纯文本 EDIF 2.0，`.edn` 或 `.edf` | 以 `(edif` 开头，含 `instance`、`net`、`portRef` |
| 原理图 PDF | 从当前设计导出的完整 PDF | 页面清晰，可识别工程名、图名、版本、总页数 |
| 审核范围 | 用户说明 | 全设计或明确页码/图名/对象 |

可选用输入：OrCAD 日志、原始 DSN/OPJ（仅溯源）、Datasheet、参考设计、固件/DTS/FPGA 约束或位流。

用户尚未提供输入时，只询问缺少的网表、PDF 和审核范围；已经提供的文件不重复要求。

## 普通阻容感和磁珠

普通 `R`、`C`、`L`、`FB` 只要存在 Value 和 Footprint，就按理想器件处理：

- 不要求、不查找 Datasheet，不阻塞电源/主控/主要芯片资料门；
- 仍检查连接拓扑、极性/方向（适用时）、单位、Value 与功能、反馈分压和基本标称计算；
- 不把 ESR/ESL、偏压降额、饱和电流、温升、Q 值、寄生参数、容差或真实料号作为审核问题；
- 晶振/谐振器、射频变压器/巴伦、双工器/滤波器、共模扼流圈、保险丝、TVS/ESD 等依赖具体型号的器件，不自动进入理想器件例外；
- 用户明确指定某个无源器件按理想器件处理时，以用户指定为准，并写入工程假设记录。

## 强制流程

### 1. 初始化与输入基线

1. 在项目根目录运行 `review_state.py init`，创建 `Datasheet/`、`review/`、状态和强制产物骨架。
2. 检查 EDIF 和 PDF 实际内容，记录路径、大小、SHA-256、EDIF 统计和 PDF 页数。
3. 用 `parse_edif.py` 生成组件清单、网络拓扑、未连接引脚和覆盖矩阵种子。
4. 将 PDF 每页写入 `review/sheet-index.csv`。
5. 输入检查状态只能是：可进入下一步 / 输入不完整 / 仅可局部目检。

输入检查输出至少包含：结论、已接受文件、工程/版本/页数覆盖、EDIF 统计、RefDes 对应情况、缺失限制和下一步。

### 2. 六阶段定向审核

严格按以下顺序执行，不得跳过适用阶段：

| 顺序 | 阶段 | 核心对象 |
|---:|---|---|
| 1 | 电源 | 输入、转换、反馈、EN/PG、滤波、去耦、保护、负载；主芯片有明确要求时增加上下电时序专项 |
| 2 | 主控 | MCU/SoC/FPGA/DSP 的电源、复位、启动、时钟、调试、strapping、特殊引脚和 IO 电平域 |
| 3 | 主要芯片 | 存储、模拟、通信、时钟、桥接、RF/USB、主要离散器件和关键非普通无源器件 |
| 4 | 接口 | 连接器/配对件、额定电流电压、引脚映射、电平、上下拉、端接、保护、热插拔与浪涌 |
| 5 | 原理图 DFM | RefDes、Value/MPN、封装配对、极性、NC/DNP、替代料互斥和 BOM 一致性 |
| 6 | 整板审核 | 页面、RefDes、引脚、网络与阶段结果闭环；跨页、跨域、跨阶段一致性 |

每个阶段必须给出 `通过 / 偏差 / 未验证 / 不适用` 之一，并更新 `review-state.json`。

可选的上下电时序专项只在主芯片或关键器件 Datasheet 明确给出电源轨顺序、延时、复位释放/拉低等要求时启用；没有明确要求时标记“不适用（未发现明确上下电时序要求）”。

### 3. Datasheet 输入门

资料规则以 [references/datasheet-acquisition.md](references/datasheet-acquisition.md) 为准：

```text
当前项目目录及 Datasheet/
→ 本机名称含 Datasheet/datasheets/规格书 的资料目录
→ https://www.szlcsc.com/
→ https://www.mouser.cn/
→ 厂商官网补充
```

- 当前项目没有 `Datasheet/` 时立即创建；
- 命中和下载的原始 PDF 全部保存到当前项目 `Datasheet/`；
- 强制维护 `Datasheet/index.md`，记录来源、版本、级别、SHA-256 和匹配结果；
- 完整 PDF（L1）是常规证据；只有多渠道确认 L1 不可得的非关键器件才允许受控使用 L2～L4，关键器件原则上必须 L1；
- 不得用产品摘要、模型记忆或“典型值”代替手册依据。

### 4. 状态、覆盖和恢复

正式审核必须持续维护：

```text
Datasheet/index.md
review/review-state.json
review/component-inventory.csv
review/net-topology.json
review/unconnected-pins.csv
review/sheet-index.csv
review/refdes-coverage.csv
review/pin-verification.csv
review/review-assumptions.md
review/coverage-report.md
```

- 所有非理想器件进入 RefDes 覆盖矩阵并分配到明确阶段；
- 所有非理想器件引脚进入逐引脚矩阵，含电源、地、NC、DNP、未连接和多功能脚；
- 每个 `pass/deviation/unverified` 结论都必须有证据；
- 中断恢复先读取 `review-state.json` 和 `next_action`，不得依赖聊天历史；
- 每个阶段完成后立即写回状态、问题、假设和下一动作。

详细 schema、断点恢复和可选软硬件对齐见 [references/artifacts-and-resume.md](references/artifacts-and-resume.md)。

### 5. 强制闭环检查

正式报告前运行：

```bash
python scripts/check_coverage.py --project <project> --require-complete
```

命令失败时不得生成正式报告；只能生成 `hw-review-incomplete.md/.pdf` 并记录恢复条件。

## 报告输出

正式报告命名：

```text
<原理图名>_<版本号>_hw-review-report.md
<原理图名>_<版本号>_hw-review-report.pdf
```

未完成报告命名：

```text
<原理图名>_<版本号>_hw-review-incomplete.md
<原理图名>_<版本号>_hw-review-incomplete.pdf
```

Markdown 是证据源；PDF 必须使用已安装的专用 `pdf` Skill（`$pdf`）和共享报告样式/脚本生成与验证。文件名、报告结构、问题表达、PDF 排版及导出检查统一读取 [references/report-generation.md](references/report-generation.md)。

## 可选：软硬件接口对齐

当项目提供固件、DTS、FPGA 约束或位流时，输出 `review/hw-fw-alignment.md`，检查 pinmux、strapping、USB/PHY 模式、时钟/复位、电源使能、上下电时序和配置接口。没有固件时标记“不适用（未提供固件/位流）”，不得猜测已实现。

## 自动化脚本

| 脚本 | 用途 |
|---|---|
| `scripts/review_state.py` | 初始化、记录输入、更新阶段/资料门/问题/假设、断点恢复 |
| `scripts/parse_edif.py` | 解析 EDIF，生成清单、拓扑、未连接脚和覆盖矩阵 |
| `scripts/find_local_datasheets.py` | 当前项目优先、本地资料库次之的 PDF 候选扫描 |
| `scripts/check_coverage.py` | RefDes、引脚、资料索引、阶段状态和闭环检查 |
| `scripts/render_report_pdf.py` | 用共享 CSS 和 Chrome/Edge/Chromium 导出并验证 PDF |

命令和参数见 [references/tool-usage.md](references/tool-usage.md)。

## 参考文件路由

| 文件 | 何时读取 |
|---|---|
| [references/review-content.md](references/review-content.md) | 输入检查通过后，执行六阶段、时序专项、软硬件对齐和整板审核 |
| [references/datasheet-acquisition.md](references/datasheet-acquisition.md) | 阶段 1～3 资料输入门 |
| [references/artifacts-and-resume.md](references/artifacts-and-resume.md) | 初始化、长期审核、中断恢复、覆盖矩阵 |
| [references/report-generation.md](references/report-generation.md) | 生成报告、命名、PDF 排版与验证 |
| [references/tool-usage.md](references/tool-usage.md) | 运行脚本和回归测试 |
| [assets/review-report-template.md](assets/review-report-template.md) | 报告 Markdown 骨架 |
| [assets/report-style.css](assets/report-style.css) | PDF 固定排版样式 |

## 执行底线

- 没有证据来源，不得写入问题清单。
- 任何阶段不得静默省略；不适用必须有 EDIF/PDF/器件清单依据。
- 关键电源、主控和接口不能在最终结论中停留于未验证。
- 前一阶段发现偏差，仍完成后续阶段；整板审核只做收口，不替代专项阶段。
- 没有匹配资料且需要其判断时，保持 `unverified`，不得凭常识猜测通过。
- 普通理想阻容感/磁珠不因缺少 Datasheet 被判未验证。
- 最终结论只能是“整板通过 / 整板存在偏差 / 整板审核未完成”；局部范围只能叫“局部范围闭环”。
- 阶段 1～6 与覆盖检查完成前，不得声称设计无问题或报告已交付。
- 对话交付时给出报告路径、最终结论、问题数量，以及严重和中等问题的精简列表（含摘要、严重程度和修改意见）；完整证据保存在报告中。
