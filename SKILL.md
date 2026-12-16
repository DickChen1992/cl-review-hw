---
name: cl-review-hw
description: Review OrCAD schematics from EDIF 2.0 and PDFs through six staged checks with resumable evidence and optional sequencing/HW-FW alignment. Emit Markdown/PDF reports. Support screenshot quick reviews with fixed base image, red/orange/blue callouts and Chinese comments. Confirm board type before review, with RF, power, and module branches for RF metrics, rail/thermal checks, and interface/pinout review. List major-chip interfaces and create draw.io system block diagrams only when requested. Treat R/C/L/FB and signal connectors as datasheet-optional with ideal fallback; verify pinouts and standard interfaces. Provide high-speed layout guidance and selectable tests. Resolve mandatory datasheets locally first. For OrCAD and screenshot reviews; reject DSN/PST as full netlists and do not treat schematic DFM as PCB sign-off.
metadata:
  version: "1.1.0"
  short-description: Resumable, evidence-backed OrCAD schematic review
---

# CL-Review-HW

先建立可追溯输入、全板连接事实和可恢复的审核状态，再按固定顺序完成证据审核并输出正式报告。

## 适用边界

- 本 Skill 用于 OrCAD Capture 的 `.edn/.edf` 可读网表 + 原理图 PDF。
- 不把 `.dsn`、`.opj`、编码/二进制 Allegro `.dat` 或截图当作完整、可解析网表；截图仅可用于单独的局部快速审核模式。
- 原理图阶段 DFM 不等于 PCB DFM；间距、走线、铜皮、焊盘、钢网、机械、热和 EMC 实测必须留给 PCB/样机阶段。
- `.epro2`、`.kicad_sch`、`.SchDoc` 等非 OrCAD 项目优先使用 `hw-review`。OrCAD `.edn/.edf` 正式评审使用本 Skill 的六阶段、可选资料和连接器线序核验规则。

## 审核模式

- **完整评审：** 使用可读 EDIF 网表 + 完整原理图 PDF，执行六阶段定向审核、覆盖矩阵、资料门和正式报告。
- **局部快速审核：** 用户提供需要审核的原理图局部截图，并尽可能提供芯片 Datasheet 或参考原理图；按 [references/quick-review.md](references/quick-review.md) 执行，输出标注 PNG 和 Markdown。最终图必须把原截图固定为底图，用红/橙/蓝分别对应高/中/低风险，圈出问题位置，并在右侧生成中文“评审意见”栏和同编号方框。快速审核不建立整板覆盖闭环，不得输出整板结论；若用户后续提供完整输入，再转入完整评审。

## 审核前确认板型

开始完整评审或任何准备输出板级结论的评审前，必须先确认评审对象属于以下哪一类：

- 基带板
- 射频板
- 电源板
- 模块板

用户未明确板型时，在首次输入检查时一次性询问，不得仅凭文件名或器件数量猜测。基带板通常同时包含主控、存储、射频收发、时钟、电源和外部接口，是四类中复杂度最高的一类，默认按完整六阶段执行。板型用于确定审核范围和深度，不得因为分类简化而跳过实际存在的电源、主控、高速接口或射频风险。确认结果写入输入检查输出和工程假设/用户覆盖记录；用户后续更正板型时，同步更新记录并重新评估审核范围。

局部快速审核不因板型缺失阻塞单点审核，但不得据此输出整板结论。

### 板型分支路由

- **基带板：** 按通用完整六阶段执行；系统复杂度最高，不得因流程简化遗漏实际存在的射频、电源或高速接口。
- **射频板：** 执行 [references/rf-board-review.md](references/rf-board-review.md) 的射频板分支。优先完成射频链路增益、噪声系数、插入损耗及其他适用指标；电源阶段强制且侧重纹波/噪声、PSRR、偏置和去耦；控制信号必须检查退耦和隔离；RF Layout 要求必须逐器件追溯 Datasheet/参考设计。
- **电源板：** 执行 [references/power-board-review.md](references/power-board-review.md) 的电源板分支。严格审核输入输出电压/电流、效率、损耗发热、纹波/稳定性、保护与测试点；输入输出大电流接插件必须核对过流能力；每颗电源芯片的每个物理引脚都必须逐项列出功能、连接和 Datasheet 对照。
- **模块板：** 执行 [references/module-board-review.md](references/module-board-review.md) 的模块板分支。通常围绕单个模块，严格审核接口类型、电平标准、速率、线序、模块供电、每个模块引脚的作用与连接、特别注意事项和 Datasheet/参考设计驱动的 Layout；存在多个模块时必须逐个审核。

## 必需输入（完整评审）

| 输入 | 接受格式 | 最低要求 |
|---|---|---|
| 评审对象类型 | 基带板 / 射频板 / 电源板 / 模块板 | 完整评审开始前由用户确认；未提供时询问，不得猜测 |
| 可读网表 | 纯文本 EDIF 2.0，`.edn` 或 `.edf` | 以 `(edif` 开头，含 `instance`、`net`、`portRef` |
| 原理图 PDF | 从当前设计导出的完整 PDF | 页面清晰，可识别工程名、图名、版本、总页数 |
| 审核范围 | 用户说明 | 全设计或明确页码/图名/对象 |

可选用输入：OrCAD 日志、原始 DSN/OPJ（仅溯源）、Datasheet、参考设计、固件/DTS/FPGA 约束或位流。

完整评审尚未提供输入或板型时，只询问缺少的板型、网表、PDF 和审核范围；局部快速审核只询问缺少的原理图截图，以及可用的 Datasheet 或参考原理图。已经提供的信息不重复要求。

## Datasheet 资料边界

资料获取与证据级别以 [references/datasheet-acquisition.md](references/datasheet-acquisition.md) 为准。

- 需要 Datasheet 才能判断的器件必须先通过对应阶段资料门；关键器件原则上使用完整 L1 PDF。
- 普通 `R/C/L/FB` 和普通/信号连接器无匹配资料时可按理想器件/理想接触处理，但仍完成拓扑、引脚、线序和标准接口审核；有匹配资料时按实际参数审核。
- 电源板或模块板分支中，输入/输出或大电流功率接插件/焊盘必须核对额定过流能力，不能按理想接触回退。
- 晶振、巴伦、滤波器、双工器、共模扼流圈、保险丝、TVS/ESD 等依赖型号特性的器件不适用普通无源/连接器回退。

## 强制流程

### 1. 初始化与输入基线

1. 在项目根目录运行 `review_state.py init`，创建 `Datasheet/`、`review/`、状态和强制产物骨架。
2. 检查 EDIF 和 PDF 实际内容，记录路径、大小、SHA-256、EDIF 统计和 PDF 页数。
3. 用 `parse_edif.py` 生成组件清单、网络拓扑、未连接引脚和覆盖矩阵种子。
4. 将 PDF 每页写入 `review/sheet-index.csv`。
5. 输入检查状态只能是：可进入下一步 / 输入不完整 / 仅可局部目检。

输入检查输出至少包含：结论、已接受文件、工程/版本/页数覆盖、EDIF 统计、RefDes 对应情况、缺失限制和下一步。

### 2. 六阶段定向审核

严格按以下顺序执行，不得跳过适用阶段。板型为射频板时同时读取 [references/rf-board-review.md](references/rf-board-review.md)；板型为电源板时同时读取 [references/power-board-review.md](references/power-board-review.md)；板型为模块板时同时读取 [references/module-board-review.md](references/module-board-review.md)，按分支映射写回以下六阶段状态：

| 顺序 | 阶段 | 核心对象 |
|---:|---|---|
| 1 | 电源 | 输入、转换、反馈、EN/PG、滤波、去耦、保护、负载；主芯片有明确要求时增加上下电时序专项 |
| 2 | 主控 | MCU/SoC/FPGA/DSP 的电源、复位、启动、时钟、调试、strapping、特殊引脚、IO 电平域及可测性 |
| 3 | 主要芯片 | 存储、模拟、通信、时钟、桥接、RF/USB、主要离散器件和关键非普通无源器件；逐芯片列出并核对全部通信接口 |
| 4 | 接口 | 连接器引脚编号与线序、标准接口规范、高速接口识别与 Layout 约束、配对方向、网络映射、电平、上下拉、端接、保护、热插拔与浪涌；已有资料时核对额定值 |
| 5 | 原理图 DFM | RefDes、Value/MPN、封装配对、极性、NC/DNP、替代料互斥和 BOM 一致性 |
| 6 | 整板审核 | 页面、RefDes、引脚、网络与阶段结果闭环；跨页、跨域、跨阶段一致性 |

每个阶段必须给出 `通过 / 偏差 / 未验证 / 不适用` 之一，并更新 `review-state.json`。

- **可测性（强制）：** 电源轨、时钟、复位及 UART/I2C/SPI/CAN 等低速接口必须有专用 TP、测试焊盘或明确引出的调试/连接器引脚；仅网络名或器件引脚不算测点。高速线不得随意增加 stub，缺少测点时记录问题和补测方案。
- **高速接口（强制）：** 实际存在 SerDes、USB、PCIe、LVDS、以太网等链路时，写入 `review/high-speed-layout.md`，按 [references/high-speed-layout.md](references/high-speed-layout.md) 给出协议/速率、阻抗、层叠、回流、等长、过孔、端接和保护建议；无高速接口时写明依据。
- **主要芯片接口（强制）：** 在 `review/major-chip-interfaces.md` 逐颗列出实际通信/控制接口的角色、方向、对端、引脚、网络、电平、速率、外围和测试点；无主要芯片时写明依据。
- **系统框图（可选，默认不输出）：** 仅当用户明确要求时，按 [references/system-block-diagram.md](references/system-block-diagram.md) 使用 draw.io 输出 `.drawio` 和 `.drawio.png` 并嵌入报告；未要求时不生成，也不作为报告缺项。
- **测试要求（可选配置）：** 在 `review/test-requirements.md` 按用户选择或设计适用性标记“纳入 / 不纳入 / 不适用 / 待确认”，纳入项写明条件、判定依据、测试点/夹具和方法；不得把计划测试写成已执行。
- **上下电时序（可选专项）：** 仅 Datasheet 有明确时序要求时启用；没有时记录“不适用”及依据。

### 3. Datasheet 输入门

资料规则、证据级别和板型例外以 [references/datasheet-acquisition.md](references/datasheet-acquisition.md) 及各板型分支参考为准：

```text
当前项目目录及 Datasheet/
→ 本机名称含 Datasheet/datasheets/规格书 的资料目录
→ https://www.szlcsc.com/
→ https://www.mouser.cn/
→ 厂商官网补充
```

- 当前项目没有 `Datasheet/` 时创建；命中或下载的原始 PDF 保存到当前项目 `Datasheet/`，并维护 `Datasheet/index.md` 的来源、版本、证据级别、SHA-256 和匹配结论。
- 关键器件原则上使用完整 L1 PDF；只有确认 L1 不可得的非关键器件才可使用受控降级证据。
- 需要 Datasheet 才能判断而证据不足时，资料门保持阻塞或对象保持 `unverified`；不得用产品摘要、模型记忆或“典型值”代替。
- 普通 `R/C/L/FB`、普通/信号连接器和功率接插件/大电流焊盘的例外按“Datasheet 资料边界”和各板型参考处理。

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
review/major-chip-interfaces.md
review/high-speed-layout.md
review/test-requirements.md
review/coverage-report.md
```

按触发条件额外维护：

| 触发条件 | 专项产物 |
|---|---|
| 用户明确要求系统框图 | `review/system-block-diagram.drawio`、`review/system-block-diagram.drawio.png` |
| 射频板 | `review/rf-chain-review.md`、`review/rf-power-review.md`、`review/rf-layout-requirements.md` |
| 电源板 | `review/power-rail-review.md`、`review/power-chip-pin-review.md`、`review/power-connector-review.md` |
| 模块板 | `review/module-interface-review.md`、`review/module-pin-review.md`、`review/module-integration-review.md` |

- 所有连接器进入 RefDes 覆盖矩阵并分配到接口阶段，即使没有 Datasheet；
- 有匹配 Datasheet 的普通 `R/C/L/FB` 按实际器件进入 RefDes 和逐引脚矩阵；无匹配 Datasheet 的理想回退项保留在矩阵中并标记 `excluded_ideal_passive/not_applicable`；
- 所有已纳入审核的器件引脚进入逐引脚矩阵，含电源、地、NC、DNP、未连接和多功能脚；连接器必须覆盖全部触点及机械/屏蔽脚；
- 所有主要芯片通信接口进入 `review/major-chip-interfaces.md`；若启用系统框图，接口清单与框图、EDIF/PDF 连接关系一致；
- 启用系统框图时必须保留原生 `.drawio` 源文件并导出嵌入 XML 的 `.drawio.png`，报告内容与框图同步；未启用时不创建这些文件；
- 所有高速接口进入 `review/high-speed-layout.md` 和报告；没有高速接口时也必须记录不适用依据；
- 已选板型分支的专项检查、逐引脚/线序/指标和专项产物必须按对应参考完成，并同步到问题清单、覆盖矩阵和报告；
- 测试要求按用户选择或设计适用性维护在 `review/test-requirements.md`，每个未纳入项写明理由；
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
| `scripts/annotate_quick_review.py` | 将局部截图固定为底图，叠加红/橙/蓝圈注和右侧中文评审意见栏，生成 PNG/Markdown |

命令和参数见 [references/tool-usage.md](references/tool-usage.md)。

## 参考文件路由

| 文件 | 何时读取 |
|---|---|
| [references/quick-review.md](references/quick-review.md) | 用户提供局部原理图截图并要求快速审核时；包含输入、findings JSON、坐标和标注版式 |
| [references/review-content.md](references/review-content.md) | 输入检查通过后，执行六阶段、时序专项、软硬件对齐和整板审核 |
| [references/rf-board-review.md](references/rf-board-review.md) | 板型确认为射频板时；执行射频指标、强制电源质量/退耦、控制接口和 Datasheet 驱动的 RF Layout 审核分支 |
| [references/power-board-review.md](references/power-board-review.md) | 板型确认为电源板时；执行输入输出电压/电流、效率、纹波、发热、连接器过流、测试点和电源芯片逐引脚审核分支 |
| [references/module-board-review.md](references/module-board-review.md) | 板型确认为模块板时；执行模块通信接口、电平/速率/线序、供电、逐引脚、特别注意事项和 Layout 审核分支 |
| [references/high-speed-layout.md](references/high-speed-layout.md) | 阶段 4 识别高速接口并形成阻抗、层叠和 Layout 约束建议 |
| [references/system-block-diagram.md](references/system-block-diagram.md) | 用户明确要求系统框图时，在主要芯片接口清单建立后用 draw.io 绘制框图和导出 PNG |
| [references/datasheet-acquisition.md](references/datasheet-acquisition.md) | 阶段 1～3 资料输入门 |
| [references/artifacts-and-resume.md](references/artifacts-and-resume.md) | 初始化、长期审核、中断恢复、覆盖矩阵 |
| [references/report-generation.md](references/report-generation.md) | 生成报告、命名、PDF 排版与验证 |
| [references/tool-usage.md](references/tool-usage.md) | 运行脚本和回归测试 |
| [assets/review-report-template.md](assets/review-report-template.md) | 报告 Markdown 骨架 |
| [assets/report-style.css](assets/report-style.css) | PDF 固定排版样式 |

## 执行底线

- 没有证据来源，不得写入问题清单。
- 任何阶段不得静默省略；“不适用”必须有 EDIF/PDF/器件清单依据，前一阶段偏差不能阻止后续阶段继续审核。
- 没有匹配资料且需要其判断时，保持 `unverified`，不得凭常识猜测通过。
- 普通理想阻容感/磁珠与普通/信号连接器不因缺少 Datasheet 被判未验证，但线序和引脚映射仍必须核验；电源板/模块板中的大电流接插件或功率焊盘必须核对额定过流证据。
- 高速接口必须逐项列出并给出 Layout 约束建议；不能因原理图连接看似正常而省略，也不能把建议表述为 PCB/SI 已通过。
- 已选板型分支的指标、逐引脚、供电、接口、特别注意事项、Layout 和专项产物按对应参考执行；通用经验、典型接法或主芯片摘要不能替代分支强制检查。
- 主要芯片通信接口必须逐颗核对列出；系统框图默认不输出，启用后必须与接口清单/EDIF/PDF 一致且经人工检查，未启用时不作为报告缺项。
- 测试要求必须给出测试点、判定依据和方法；不得把尚未执行的样机/单板测试写成已通过。
- 局部快速审核必须保留原截图为底图、使用红/橙/蓝三色圈注并在右侧给出中文意见；没有 Datasheet/参考依据时不得把猜测标成“高”风险，也不得宣称整板结论。
- 最终结论只能是“整板通过 / 整板存在偏差 / 整板审核未完成”；局部范围只能叫“局部范围闭环”。
- 阶段 1～6 与覆盖检查完成前，不得声称设计无问题或报告已交付。
- 对话交付时给出报告路径、最终结论、问题数量，以及严重和中等问题的精简列表（含摘要、严重程度和修改意见）；完整证据保存在报告中。
