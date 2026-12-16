# CL-Review-HW 产物、覆盖矩阵与中断恢复

进入正式审核、跨多轮继续审核或模型上下文可能被压缩时读取本文件。

## 1. 强制工作目录

当前评审项目必须包含：

```text
<project>/
  Datasheet/
    index.md
    *.pdf
  review/
    review-state.json
    component-inventory.csv
    net-topology.json
    unconnected-pins.csv
    sheet-index.csv
    refdes-coverage.csv
    pin-verification.csv
    review-assumptions.md
    major-chip-interfaces.md
    high-speed-layout.md
    test-requirements.md
    coverage-report.md
```

仅当用户明确要求系统框图时，额外生成：

```text
review/system-block-diagram.drawio
review/system-block-diagram.drawio.png
```

仅当评审对象类型为射频板时，额外生成：

```text
review/rf-chain-review.md
review/rf-power-review.md
review/rf-layout-requirements.md
```

仅当评审对象类型为电源板时，额外生成：

```text
review/power-rail-review.md
review/power-chip-pin-review.md
review/power-connector-review.md
```

仅当评审对象类型为模块板时，额外生成：

```text
review/module-interface-review.md
review/module-pin-review.md
review/module-integration-review.md
```

报告 Markdown/PDF 仍位于项目根目录。不得用临时对话内容代替上述持久化产物。

## 2. 初始化与继续

首次进入项目：

```bash
python scripts/review_state.py init \
  --project <project> \
  --schematic-name <schematic> \
  --revision <revision> \
  --scope full
```

初始化脚本必须：

- 创建 `Datasheet/` 和 `review/`；
- 创建 `Datasheet/index.md`、`review/review-assumptions.md`、`review/sheet-index.csv`、`review/major-chip-interfaces.md`、`review/high-speed-layout.md`、`review/test-requirements.md`；
- 创建 `review/review-state.json`；
- 按原理图名和版本号计算正式/未完成报告名称。

已存在状态文件时不得覆盖。

中断后继续审核时：

1. 读取 `review/review-state.json`；
2. 检查输入路径、大小和 SHA-256 是否变化；
3. 运行 `scripts/review_state.py show --project <project>`；
4. 从 `next_action` 指向的阶段/产物恢复；
5. 每完成一个阶段、资料门、问题或假设，立即更新状态和对应矩阵；
6. 不得仅依赖聊天历史恢复已完成的审核。

## 3. `review-state.json`

至少保存：

- 项目、原理图名、版本号、审核范围；
- 输入文件列表及 SHA-256；
- 六个阶段的 `not_started/pass/deviation/unverified/not_applicable` 状态和摘要；
- 可选上下电时序专项状态；
- 电源、主控、主要芯片三个 Datasheet 门状态；
- 问题列表；
- 工程假设/用户覆盖列表；
- 产物路径、正式/未完成报告名；
- 下一次可恢复动作 `next_action`。

更新命令示例：

```bash
python scripts/review_state.py add-input --project <project> --type edif --path <file.edn>
python scripts/review_state.py set-gate --project <project> --gate power --status passed --summary "..."
python scripts/review_state.py set-stage --project <project> --stage power --status deviation --summary "..."
python scripts/review_state.py set-sequencing --project <project> --status not_applicable --summary "..."
python scripts/review_state.py add-issue --project <project> --id PWR-001 --stage power --severity critical --summary "..." --fix "..."
python scripts/review_state.py set-next --project <project> --text "..."
```

## 4. EDIF 解析产物

运行：

```bash
python scripts/parse_edif.py <file.edn> --project <project>
```

脚本生成：

- `component-inventory.csv`：RefDes、Cell、Value、Manufacturer、Footprint、理想无源器件标记、引脚统计；
- `net-topology.json`：设计名、统计、全部实例、全部网络和端点；
- `unconnected-pins.csv`：声明存在但未进入任何网络的引脚；
- `refdes-coverage.csv`：全板 RefDes 覆盖矩阵；
- `pin-verification.csv`：全部已声明/已连接引脚的逐引脚覆盖矩阵。

解析器先把普通 `R/C/L/FB` 作为“可按理想器件回退”的候选，初始填写 `is_ideal_passive=true`、`excluded_ideal_passive` 和 `not_applicable`。这只是初始状态：若 `Datasheet/index.md` 或覆盖矩阵的 `datasheet` 字段记录了匹配规格书，必须把该器件改到实际审核阶段并填写状态、证据和逐引脚结果，不得继续排除。

普通/信号连接器无规格书时按理想连接/接触处理，但不得被自动排除：即使没有 Datasheet，也必须保留在 RefDes 和逐引脚矩阵中，分配到 `interface` 阶段并核对线序、引脚编号、方向、屏蔽和地。电源板或模块板分支中的输入/输出或大电流功率接插件/焊盘必须核对额定过流能力，缺少证据时保持未验证。`HOLE/MOUNT/FIDUCIAL/LOGO` 等机械/非电气对象标记为 `excluded_non_electrical`；它们不进入 Datasheet 门，也不要求逐电气引脚。特殊器件可人工改正，但必须记录假设。

## 5. RefDes 覆盖矩阵

`refdes-coverage.csv` 每行一个实例，至少包含：

| 字段 | 说明 |
|---|---|
| RefDes | 唯一实例编号 |
| Cell/Value | 原理图符号和值 |
| is_ideal_passive | 是否属于可按理想器件回退的普通阻容感/磁珠；为 `true` 不代表一定排除，存在匹配规格书时必须正常审核 |
| stage | `power/main_controller/major_chips/interface/schematic_dfm` |
| status | `pass/deviation/unverified/not_applicable` |
| datasheet | 匹配资料相对路径或 `N/A` |
| evidence | 判断依据；通过/偏差/未验证不得为空 |
| issue_ids | 关联问题编号 |

无匹配 Datasheet 的普通理想阻容感/磁珠不得要求 Datasheet；有匹配规格书时应进入实际审核。所有连接器和其他非理想实例都必须有阶段和最终状态；电源板功率接插件的过流能力不得因连接器属于通常可选资料类别而跳过；未使用但在封装中存在的器件仍保留在矩阵中。

## 6. 逐引脚覆盖矩阵

`pin-verification.csv` 每个物理/逻辑引脚一行，至少包含：

| 字段 | 说明 |
|---|---|
| RefDes/Pin | 引脚主键 |
| Cell/Value | 符号和值 |
| is_ideal_passive | 理想无源标记 |
| net | 网络名；未连接为空 |
| connection_status | `connected/unconnected` |
| stage/status/evidence/notes | 阶段、结论、证据和说明 |

必须覆盖：

- 所有纳入实际审核器件的电源、地、信号、配置、NC、DNP、未使用和多功能引脚；
- 所有连接器全部触点及机械/屏蔽脚，无论是否提供连接器 Datasheet；
- 已有匹配 Datasheet 的普通 `R/C/L/FB` 全部相关引脚；
- 若选择“不适用”或“通过”，必须有 Datasheet、接口规范、连接器引脚定义、参考设计或已声明的理想回退规则依据；
- 只有明确缺少证据时才写 `unverified`，并同时写入未验证项和恢复方法。

## 7. `sheet-index.csv`

每页一行，至少包含：

```text
sheet_no,title,revision,major_refdes,status,evidence
```

用于证明 PDF 全部页面已进入审核，并建立 RefDes 与页面的映射。全设计评审时行数必须覆盖 PDF 总页数。

## 8. `review/major-chip-interfaces.md`

阶段 3 必须维护的主要芯片通信/控制接口清单。每颗主要芯片逐项列出，至少包含：

```text
RefDes | 芯片/功能 | 接口类型 | 对端器件 | 角色/方向 | 引脚/网络 |
电平/速率 | 上拉/端接/串阻/控制 | 测试点 | 依据/结论
```

要求：

- 检查 I2C、SPI、UART、CAN、USB/ULPI、SDIO、QSPI、RGMII/SGMII、LVDS/SerDes、并行总线、JTAG/SWD、RF 控制、GPIO 握手、时钟/复位/片选/配置等实际存在的接口；
- 每项必须有对端、引脚/网络、电平/速率、外围控制、依据和结论；
- 没有主要芯片时写明“未识别到主要芯片通信接口”及 EDIF/PDF 依据；
- `--require-complete` 要求至少一条接口记录，或上述明确不适用依据。

## 9. 可选：`review/system-block-diagram.drawio`

系统框图默认不输出。仅当用户明确要求系统框图时，才在主要芯片接口清单完成后用已安装的 `drawio` Skill 和 draw.io Desktop CLI 生成：

- `review/system-block-diagram.drawio`：原生可编辑 draw.io 源文件；
- `review/system-block-diagram.drawio.png`：嵌入 draw.io XML 的 PNG，供评审报告使用。

框图要求：

- 采用简洁的横版布局，以主控为中心，按存储、接口、RF、时钟和电源分区；
- 只保留主要功能块和关键通信链路，不复制全部阻容和网表；
- 框图与 `review/major-chip-interfaces.md`、EDIF/PDF 连接一致；
- 统一配色、形状、字体和正交连线，标签简洁，避免穿框、交叉、遮挡和文字截断；
- 待确认/可选连接用虚线，不得画成已确认连接；
- 生成后必须实际打开 PNG 目视检查，并关闭影响系统框图准确性的未决问题后再定稿。

详细版式和 draw.io 导出流程见 [system-block-diagram.md](system-block-diagram.md)。

用户未要求时不创建上述两个文件，不增加报告系统框图章节，也不作为完成条件或缺口。

## 10. 板型分支产物

### 10.1 射频板

板型确认为射频板时，强制维护：

- `review/rf-chain-review.md`：TX/RX/LO 链路拓扑、链路增益、插损、噪声系数、输出/线性度及适用射频指标；
- `review/rf-power-review.md`：电源纹波/噪声、PSRR、瞬态、偏置、去耦、PA/LNA/PLL/VCO 供电隔离及控制信号退耦；
- `review/rf-layout-requirements.md`：逐器件追溯 Datasheet/参考设计的 RF Layout 约束矩阵。

三个文件必须在整板收口前与 `review/high-speed-layout.md`、问题清单和报告同步。系统框图仍为可选输出，不因射频板分支自动生成。详细审核项、表头和证据边界见 [rf-board-review.md](rf-board-review.md)。

### 10.2 电源板

板型确认为电源板时，强制维护：

- `review/power-rail-review.md`：输入/输出电压与电流、功率预算、效率、损耗、热、纹波/噪声、稳定性、保护、时序和输入输出测试点；
- `review/power-chip-pin-review.md`：每颗电源芯片每个物理引脚的功能、工作条件、推荐连接、实际网络、NC/EPAD 处理和 Datasheet 对照；
- `review/power-connector-review.md`：输入、输出、板间和大电流接插件的额定过流、温度/并联降额、配对端、压降、保护和测试接入。

三个文件必须在整板收口前与问题清单、测试要求、覆盖矩阵和报告同步。系统框图仍为可选输出，不因电源板分支自动生成。详细审核项、表头和计算边界见 [power-board-review.md](power-board-review.md)。

### 10.3 模块板

板型确认为模块板时，强制维护：

- `review/module-interface-review.md`：接口类型/协议、方向、电平标准、速率、引脚编号/线序、外围、启动复用和测试点；
- `review/module-pin-review.md`：模块每个物理引脚的作用、类型、电平/额定值、内部上下拉、连接要求、NC/DNC/预留和实际网络；
- `review/module-integration-review.md`：模块供电与 I/O 域、特别注意事项、Datasheet/参考设计驱动的 Layout 要求、测试与验证边界。

存在多个模块时，每个模块分别维护完整记录。三个文件必须在整板收口前与问题清单、覆盖矩阵、`review/high-speed-layout.md`（适用时）和报告同步。系统框图仍为可选输出，不因模块板分支自动生成。详细审核项和表头见 [module-board-review.md](module-board-review.md)。

## 11. `review/high-speed-layout.md`

阶段 4 必须维护的高速接口识别与 Layout 约束文件。读取 [high-speed-layout.md](high-speed-layout.md) 生成，每行至少包含：

```text
接口 | 协议/代际/速率 | 相关 RefDes/连接器 | 物理链路 | 目标阻抗 |
层叠与参考平面建议 | 等长/间距/过孔要求 | 耦合/端接/保护 | 依据与状态
```

要求：

- 每个实际存在的 SerDes、USB、PCIe、LVDS、以太网或其他高速接口都必须占一行，不能因未发现连接问题而省略；
- 每项必须给出目标阻抗、层叠/参考平面、等长/间距/过孔、AC 耦合/端接/保护和连接器过渡建议；
- 数值来源必须是适用接口规范、器件 Datasheet 或已确认叠层；没有叠层时明确标注待 PCB/叠层验证；
- 文件与报告都必须明确区分“原理图/Layout 建议”和“PCB/SI 已完成验证”，不得把建议写成 PCB 签核；
- 如果整板没有高速接口，写明“未识别到高速接口”及 EDIF/PDF/器件依据。

正式报告前，`check_coverage.py --require-complete` 会检查该文件至少有一条接口记录，或包含“未识别到高速接口”的明确判断。

## 12. `review/test-requirements.md`

测试要求建议文件，在阶段 4 和整板收口时更新，并同步到报告“测试要求建议”章节。测试类别是可选项，根据单板实际电路和用户选择填写“纳入 / 不纳入 / 不适用 / 待确认”：

- 电源；
- 上下电时序；
- 时钟；
- 复位；
- 低速通信接口；
- 高速接口；
- 连接器/线序；
- 温度/热；
- EMC/ESD/浪涌；
- 用户自定义项目。

每个纳入项至少记录：适用对象、测试项目/条件、判定要求、测试点/接口、方法/设备、证据来源。判定要求必须来自 Datasheet、接口规范、设计目标或用户确认。没有纳入的项目必须写明理由。测试要求是后续样机/单板验证输入，不得写成测试已经完成。

正式报告前，所有测试类别的“是否纳入”必须改为“纳入 / 不纳入 / 不适用”，不得保留“待确认”。

## 13. `Datasheet/index.md`

强制记录所有需要 Datasheet 的器件；有匹配规格书的普通 `R/C/L/FB` 或连接器也登记并按其参数审核。无匹配资料的普通 `R/C/L/FB` 和连接器不登记为“缺失资料”，不作为资料门阻塞项。字段：

```text
RefDes | MPN | Manufacturer | Document | Revision/Date | Evidence Level |
Acquisition | Source URL | SHA-256 | Match | Status
```

`Acquisition` 使用：

- 当前目录命中；
- 本地资料库命中；
- 立创商城；
- 贸泽中国；
- 厂商官网补充；
- 用户提供。

## 14. 工程假设与用户覆盖

`review/review-assumptions.md` 记录不来自标准手册但影响审核的外部确认，例如：

- 兼容替代芯片；
- 用户明确指定按理想器件处理的器件；
- 无匹配规格书而按理想器件处理的普通 `R/C/L/FB` 汇总范围；
- 固件/位流会在上电后配置的寄存器或复用功能；
- 连接器配对关系；
- 尚未量产或仅原理图阶段的意图。

至少记录：编号、对象、假设/覆盖内容、确认依据、影响范围、对最终结论的限制。

不得用不确定假设替代 Datasheet；涉及关键功能且没有证据时必须进入未验证项。

## 15. 覆盖闭环检查

草稿检查：

```bash
python scripts/check_coverage.py --project <project>
```

正式报告前强制执行：

```bash
python scripts/check_coverage.py --project <project> --require-complete
```

检查结果写入 `review/coverage-report.md`。`--require-complete` 同时确认主要芯片接口清单有记录或明确不适用依据、高速接口文件已有接口记录或明确的不适用依据、测试要求类别不存在“待确认”。系统框图不强制存在；若生成了任一框图文件，则检查已存在文件的格式，并要求成对完成。失败时不得生成正式报告；只能生成未完成报告并更新 `next_action`。

## 16. 可选：软硬件接口对齐

仅当项目同时提供固件、DTS/设备树、FPGA 约束或位流配置时启用，不阻塞纯原理图审核。

建议产物：`review/hw-fw-alignment.md`。至少核对：

- Pinmux/DTS 引脚号 ↔ 原理图网络和 Bank；
- strapping/启动模式 ↔ 复位释放窗口；
- USB PHY `SwapDP/DM` 等初始化寄存器；
- 时钟源选择、使能、复位；
- 电源使能、Power-Good、上下电时序；
- FPGA/SoC 配置接口、Flash、DDR 和外设片选。

每项给出硬件要求、固件/位流配置、证据和结论。没有固件时必须明确记录“不适用（未提供固件/位流）”，不能猜测已实现。
