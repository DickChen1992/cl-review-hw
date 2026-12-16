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
    coverage-report.md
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
- 创建 `Datasheet/index.md`、`review/review-assumptions.md`、`review/sheet-index.csv`；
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

普通 `R/C/L/FB` 初步标记为 `excluded_ideal_passive` 和 `not_applicable`。`HOLE/MOUNT/FIDUCIAL/LOGO` 等机械/非电气对象标记为 `excluded_non_electrical`；它们不进入 Datasheet 门，也不要求逐电气引脚。特殊器件可人工改正，但必须记录假设。

## 5. RefDes 覆盖矩阵

`refdes-coverage.csv` 每行一个实例，至少包含：

| 字段 | 说明 |
|---|---|
| RefDes | 唯一实例编号 |
| Cell/Value | 原理图符号和值 |
| is_ideal_passive | 是否按理想阻容感/磁珠排除 |
| stage | `power/main_controller/major_chips/interface/schematic_dfm` |
| status | `pass/deviation/unverified/not_applicable` |
| datasheet | 匹配资料相对路径或 `N/A` |
| evidence | 判断依据；通过/偏差/未验证不得为空 |
| issue_ids | 关联问题编号 |

理想无源器件不得要求 Datasheet。所有非理想实例都必须有阶段和最终状态；未使用但在封装中存在的器件仍保留在矩阵中。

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

- 所有非理想器件的电源、地、信号、配置、NC、DNP、未使用和多功能引脚；
- 连接器全部触点及机械/屏蔽脚；
- 若选择“不适用”或“通过”，必须有 Datasheet/参考设计依据；
- 只有明确缺少证据时才写 `unverified`，并同时写入未验证项和恢复方法。

## 7. `sheet-index.csv`

每页一行，至少包含：

```text
sheet_no,title,revision,major_refdes,status,evidence
```

用于证明 PDF 全部页面已进入审核，并建立 RefDes 与页面的映射。全设计评审时行数必须覆盖 PDF 总页数。

## 8. `Datasheet/index.md`

强制记录所有需要 Datasheet 的器件；普通理想阻容感/磁珠不登记为缺失资料。字段：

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

## 9. 工程假设与用户覆盖

`review/review-assumptions.md` 记录不来自标准手册但影响审核的外部确认，例如：

- 兼容替代芯片；
- 用户明确指定按理想器件处理的器件；
- 固件/位流会在上电后配置的寄存器或复用功能；
- 连接器配对关系；
- 尚未量产或仅原理图阶段的意图。

至少记录：编号、对象、假设/覆盖内容、确认依据、影响范围、对最终结论的限制。

不得用不确定假设替代 Datasheet；涉及关键功能且没有证据时必须进入未验证项。

## 10. 覆盖闭环检查

草稿检查：

```bash
python scripts/check_coverage.py --project <project>
```

正式报告前强制执行：

```bash
python scripts/check_coverage.py --project <project> --require-complete
```

检查结果写入 `review/coverage-report.md`。`--require-complete` 失败时不得生成正式报告；只能生成未完成报告并更新 `next_action`。

## 11. 可选：软硬件接口对齐

仅当项目同时提供固件、DTS/设备树、FPGA 约束或位流配置时启用，不阻塞纯原理图审核。

建议产物：`review/hw-fw-alignment.md`。至少核对：

- Pinmux/DTS 引脚号 ↔ 原理图网络和 Bank；
- strapping/启动模式 ↔ 复位释放窗口；
- USB PHY `SwapDP/DM` 等初始化寄存器；
- 时钟源选择、使能、复位；
- 电源使能、Power-Good、上下电时序；
- FPGA/SoC 配置接口、Flash、DDR 和外设片选。

每项给出硬件要求、固件/位流配置、证据和结论。没有固件时必须明确记录“不适用（未提供固件/位流）”，不能猜测已实现。
