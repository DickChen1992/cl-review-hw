# CL-Review-HW 主要芯片通信接口与可选系统框图

阶段 3 始终需要完成第 1 节的主要芯片通信接口清单。系统框图为可选输出，默认不生成；仅当用户明确要求系统框图时，才执行第 2～5 节，用 draw.io 生成简洁、工整、美观、直观的系统框图，并让框图成为报告的一部分。

## 1. 主要芯片通信接口清单

对主控之外每个重要有源芯片（存储器、接口/桥接、RF/模拟、时钟、电平转换、电源管理控制芯片等）逐项列出全部通信与控制接口。不能只列“主要接口”，也不能用框图代替清单。

至少检查以下类别中实际存在的接口：

- I2C、SPI、UART、CAN、RS-485 等低速串行总线；
- USB 2.0/3.x、ULPI、SDIO/eMMC、QSPI；
- RGMII/RMII、MDIO、SGMII/QSGMII、SFP/SerDes；
- LVDS、并行数据总线、DDR 地址/控制/数据总线；
- JTAG/SWD、调试下载、RF/收发器控制、GPIO 握手/中断；
- 时钟、复位、使能、片选、地址、状态和配置/strapping 信号。

每个接口至少核对：

- 器件、接口类型、主/从角色、方向和对端器件；
- 引脚号、网络名、连接器/跨页连接；
- 电平域、速率、总线宽度和时钟关系；
- 上拉/下拉、串阻、端接、耦合、电平转换和隔离；
- 片选、地址、中断、复位、使能、时钟和启动配置；
- 测试点、未使用/NC 引脚和 DNP 条件；
- Datasheet/参考原理图依据、核对结论和问题编号。

输出到 `review/major-chip-interfaces.md`，建议字段：

```text
RefDes | 芯片/功能 | 接口类型 | 对端器件 | 角色/方向 | 引脚/网络 |
电平/速率 | 上拉/端接/串阻/控制 | 测试点 | 依据/结论
```

如果设计中确实没有主要芯片，写明“未识别到主要芯片通信接口”及 EDIF/PDF 判断依据，不得只留空表。

## 2. 系统框图内容

仅在用户明确要求系统框图时执行本节。框图必须在接口清单和 EDIF/PDF 连接事实建立之后绘制，不能先画概念图再反推电路。框图内容包括：

- **主控**：MCU/SoC/FPGA/DSP，放在视觉中心或左侧主线；
- **主要功能块**：射频收发、存储、桥接/PHY、电平转换、接口芯片等；
- **外部接口和连接器**：USB、射频、调试、FPC/板对板、电源输入等，排列在框图边缘；
- **关键通信链路**：实际存在的 ULPI、USB、LVDS、DDR、SDIO、SPI、UART、I2C、JTAG、RF/中频和主要控制线；
- **时钟与电源主干**：只画主要时钟源/缓冲和主要电源轨，不堆叠全部去耦电容；
- **关系标签**：连线上写协议/方向；数据、控制、射频和电源等用少量线型区分。

框图应突出架构和接口关系，不复制全部元件、阻容值或完整网表。复杂单板可按功能分区；不确定或未实现的可选接口用虚线并标注“待确认/可选”，不得画成已验证连接。

## 3. draw.io 绘制规范

仅在用户明确要求系统框图时执行本节。必须使用已安装的 `drawio` Skill（官方来源：`jgraph/drawio-mcp` 仓库 `plugins/codex/drawio/skills/drawio`）和 draw.io Desktop CLI 生成原生文件，不用普通流程图或手绘图片冒充 draw.io 框图。若其他环境尚未安装，先用 `skill-installer` 从该仓库路径安装后再执行本流程。

### 3.1 版式

- 画布横版，A3/A4 横向比例；主控居中或左侧，外设按功能分组；
- 仅保留主要功能块，单页可读；节点文字尽量不超过 2 行；
- 使用统一的圆角矩形表示芯片/功能块、边缘框表示连接器、圆角胶囊表示时钟/电源；
- 使用 2～4 种低饱和配色：主控蓝、存储/接口青绿、RF/模拟橙、时钟/电源浅黄、连接器灰；
- 同一语义使用同一形状/颜色/字号；标题和协议标签使用中文，保留必要英文缩写；
- 连线优先正交（90°）路由，避免穿越节点和交叉；同层对齐，保持边距和留白；
- 线型：实线=已确认数据/信号，虚线=控制/可选或待确认，粗线=射频/模拟主链路；
- 图内加简短图例，说明线型/颜色；不在图上堆叠长段评审意见。

### 3.2 推荐布局

- 主控/SoC/FPGA 放在中心；
- 存储（DDR、Flash/SD NAND）放在一侧；
- RF/模拟收发链路和射频连接器放在另一侧；
- 电源与时钟放在上/下侧；
- USB、UART、JTAG/FPC 等外部接口放在边缘；
- 跨域连接使用带协议标签的正交连线，避免长距离交叉。

## 4. draw.io 工作流程

仅在用户明确要求系统框图时执行以下流程；未要求时跳到第 5 节的接口清单完成要求，不生成框图文件。

1. 读取已完成的 `review/major-chip-interfaces.md` 和 `review/net-topology.json`/PDF，确定需要出现的功能块和通信链路。
2. 按照 `drawio` Skill 编写原生 `.drawio` 文件，文件名为：

   ```text
   review/system-block-diagram.drawio
   ```

   可选择：

   - **Mermaid → drawio**：适合简单架构图，先写 `.mmd`，用 draw.io 转换为 `.drawio`，再删除 `.mmd`；
   - **draw.io XML**：适合需要精确布局、固定主控位置和复杂分区的硬件系统框图；按 `drawio` Skill 的 XML 规则生成后运行 repair 检查，可用 ELK 布局辅助。

3. 使用 draw.io Skill 定位本机 CLI；Windows 上默认安装目录命令通常为：

   ```powershell
   & "D:\Program Files\draw.io\draw.io.exe"
   ```

4. 导出报告用 PNG，必须嵌入 draw.io XML。Windows PowerShell 直接调用 GUI 可执行文件可能不会等待完成，需用 `Start-Process -Wait -WindowStyle Hidden`：

   ```powershell
   $drawio = "D:\Program Files\draw.io\draw.io.exe"
   Start-Process -FilePath $drawio -Wait -WindowStyle Hidden -ArgumentList @(
     "-x", "-f", "png", "-e", "-b", "10", "--disable-gpu",
     "-o", "review\system-block-diagram.drawio.png",
     "review\system-block-diagram.drawio"
   )
   ```

   可选同时导出 SVG/PDF：

   ```powershell
   Start-Process -FilePath $drawio -Wait -WindowStyle Hidden -ArgumentList @(
     "-x", "-f", "svg", "-e", "-b", "10", "--disable-gpu",
     "-o", "review\system-block-diagram.drawio.svg",
     "review\system-block-diagram.drawio"
   )
   ```

5. 打开 PNG/SVG 和 `.drawio` 目视检查：

   - 所有主要芯片、主要通信接口、主时钟和主要电源都在图中；
   - 连线方向、协议标签、角色与接口清单/EDIF 一致；
   - 没有穿框、交叉、重叠文字、截断标签、孤立块和多余细节；
   - 字号在报告 A4 横向页面可读，留白均匀，颜色不过多。

6. 将 `review/system-block-diagram.drawio.png` 插入评审报告的系统框图章节；报告中的框图与接口清单必须同步更新。

## 5. 完成要求

- `review/major-chip-interfaces.md` 有逐芯片接口记录，或明确记录“未识别到主要芯片通信接口”；
- 未要求系统框图时，不生成 `review/system-block-diagram.drawio` 和 `review/system-block-diagram.drawio.png`，报告不增加系统框图章节；
- 仅在用户明确要求时：`review/system-block-diagram.drawio` 是有效、可编辑的 native draw.io 文件；`review/system-block-diagram.drawio.png` 存在且可打开，已目视检查版式；
- 仅在用户明确要求时：框图节点/通信关系与 `review/major-chip-interfaces.md`、EDIF/PDF、报告一致；使用 draw.io Skill 生成和导出，不用静态截图替代可编辑源文件；
- 仅在用户明确要求时：图中不把“待确认”关系画成已确认连接，不省略真实存在的主要通信接口。
