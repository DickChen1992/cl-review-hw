# CL-Review-HW 脚本使用

完整评审脚本只依赖 Python 标准库；局部截图标注需要 Pillow 和中文字体；PDF 导出需要 Chrome、Edge 或 Chromium。

以下命令路径相对本 Skill 根目录。

## 0. OrCAD EDIF 导出设置

在 OrCAD Capture 的 **Create Netlist > EDIF 2 0 0** 中：

- Part Value 使用 `{Value}`；
- PCB Footprint 使用 `{PCB Footprint}`；
- 保留引脚号，不勾选 `Output pin names`；
- 勾选 `Output net properties`、`Output part properties`、`Output pin properties`；
- 勾选 `Output buses as scalars`；
- 首份机器解析文件不勾选 `Allow non-EDIF characters`。

导出后确认文件是纯文本且以 `(edif` 开头；出现 `%TSD-Header-###%` 视为不合格。

## 1. 初始化/恢复工作区

```bash
python scripts/review_state.py init \
  --project <project> \
  --schematic-name <name> \
  --revision <revision> \
  --scope full
```

初始化同时创建 `review/major-chip-interfaces.md`（主要芯片通信接口清单）、`review/high-speed-layout.md`（高速接口与 Layout 约束）和 `review/test-requirements.md`（可选测试要求）；重新执行 `init` 只补充缺失骨架，不覆盖已有内容。

查看当前状态：

```bash
python scripts/review_state.py show --project <project>
```

记录输入并生成哈希：

```bash
python scripts/review_state.py add-input \
  --project <project> --type edif --path <file.edn>
python scripts/review_state.py add-input \
  --project <project> --type schematic_pdf --path <schematic.pdf>
```

更新阶段、Datasheet 门、时序专项、问题或假设：

```bash
python scripts/review_state.py set-gate --project <project> \
  --gate power --status passed --summary "..."
python scripts/review_state.py set-stage --project <project> \
  --stage power --status deviation --summary "..."
python scripts/review_state.py set-sequencing --project <project> \
  --status not_applicable --summary "未发现明确上下电时序要求"
python scripts/review_state.py add-issue --project <project> \
  --id PWR-001 --stage power --severity critical \
  --summary "..." --fix "..."
python scripts/review_state.py add-assumption --project <project> \
  --id A-001 --object "U1" --assumption "..." \
  --confirmer "用户" --impact "..." --limit "..."
```

断点恢复前更新：

```bash
python scripts/review_state.py set-next --project <project> --text "..."
```

## 2. EDIF 解析与矩阵生成

```bash
python scripts/parse_edif.py <file.edn> --project <project>
```

输出到 `<project>/review/`：

- `component-inventory.csv`
- `net-topology.json`
- `unconnected-pins.csv`
- `refdes-coverage.csv`
- `pin-verification.csv`

## 3. 本地 Datasheet 查找

本步骤服务于需要 Datasheet 才能判断的器件。普通 `R/C/L/FB` 和普通/信号连接器没有强制资料要求；已有匹配资料时可在索引中登记或由人工确认后加入覆盖矩阵，但不要仅为这些可选器件启动大范围本地检索或外网下载。连接器即使没有规格书，也必须继续完成接口阶段和逐引脚线序核验。电源板或模块板分支的输入/输出或大电流功率接插件/焊盘必须补查额定过流证据，缺失时保持未验证。

```bash
python scripts/find_local_datasheets.py \
  --project <project> \
  --root "<local-datasheet-library>" \
  --terms "TPS7A,SGM2049"
```

不传 `--root` 时，会自动扫描当前项目和各本地磁盘顶层名称包含 `Datasheet`/`规格书` 的资料目录。输出：

```text
<project>/review/datasheet-local-candidates.csv
```

脚本只列出候选；必须逐个打开 PDF、核对型号/封装/订货表和 SHA-256。

## 4. 覆盖闭环检查

草稿：

```bash
python scripts/check_coverage.py --project <project>
```

正式报告前：

```bash
python scripts/check_coverage.py --project <project> --require-complete
```

输出 `<project>/review/coverage-report.md`。非零退出码表示仍有覆盖、证据、资料门、高速接口 Layout、测试要求选项、时序专项或阶段状态缺口。

## 5. 局部快速审核（截图标注）

详细流程、findings JSON 和范围限制见 [quick-review.md](quick-review.md)。

```powershell
python scripts/annotate_quick_review.py `
  --image "<schematic-crop.png>" `
  --findings "<findings.json>" `
  --output-png "<quick-review.png>" `
  --output-md "<quick-review.md>" `
  --panel-width 620
```

- 原截图固定为底图，不重绘、不改变比例；
- 红=高、橙=中、蓝=低；编号方框和右侧中文意见一一对应；
- 右侧意见栏显示“评审意见（共 N 条）”；
- 输出 PNG 和 Markdown；不创建整板覆盖矩阵，不输出整板结论。

已确认要覆盖旧输出时加 `--overwrite`。

## 6. 主要芯片接口与可选 draw.io 系统框图

阶段 3 根据 EDIF/PDF 和主要芯片 Datasheet 填写：

```text
<project>/review/major-chip-interfaces.md
```

主要芯片接口清单始终需要维护。系统框图为可选输出，默认不生成；仅当用户明确要求系统框图时，按 [system-block-diagram.md](system-block-diagram.md) 使用已安装的 `drawio` Skill 和 draw.io Desktop CLI 生成原生源文件：

板型为射频板时，另按 [rf-board-review.md](rf-board-review.md) 维护 `review/rf-chain-review.md`、`review/rf-power-review.md` 和 `review/rf-layout-requirements.md`；这些分支产物不替代主要芯片接口清单，也不强制生成系统框图。

板型为电源板时，按 [power-board-review.md](power-board-review.md) 维护 `review/power-rail-review.md`、`review/power-chip-pin-review.md` 和 `review/power-connector-review.md`；这些产物不替代逐引脚覆盖矩阵。

板型为模块板时，按 [module-board-review.md](module-board-review.md) 维护 `review/module-interface-review.md`、`review/module-pin-review.md` 和 `review/module-integration-review.md`；多个模块必须逐个建立记录。

```text
<project>/review/system-block-diagram.drawio
```

导出报告用 PNG，必须用 `-e` 嵌入 draw.io XML：

```powershell
$drawio = "D:\Program Files\draw.io\draw.io.exe"
Start-Process -FilePath $drawio -Wait -WindowStyle Hidden -ArgumentList @(
  "-x", "-f", "png", "-e", "-b", "10", "--disable-gpu",
  "-o", "<project>\review\system-block-diagram.drawio.png",
  "<project>\review\system-block-diagram.drawio"
)
```

draw.io 不在默认目录时，先按 `drawio` Skill 的 Windows 查找规则定位 `draw.io.exe`。PowerShell 用 `Start-Process -Wait` 确保导出完成；生成后必须实际打开 PNG 检查框图是否简洁、工整、无遮挡且与 `major-chip-interfaces.md` 一致。

## 7. PDF 导出

```bash
python scripts/render_report_pdf.py \
  --input <report.md> \
  --output <report.pdf> \
  --title "<原理图名> <版本号> 原理图评审报告"
```

覆盖明确指定且已确认的旧 PDF：

```bash
python scripts/render_report_pdf.py ... --overwrite
```

## 8. 回归测试

```bash
python -m unittest discover -s tests -v
```

回归测试验证：

- EDIF 多实例、匿名网络、重命名属性、未连接引脚；
- 理想 `R/C/L/FB` 默认回退，以及存在匹配规格书时必须转入正常审核；
- 连接器不被自动排除，仍进入 RefDes 和逐引脚覆盖矩阵；
- 状态初始化、阶段/资料门更新和断点持久化；
- 高速接口 Layout 文件和测试要求文件为强制产物；
- 全覆盖通过 `check_coverage.py --require-complete`；
- 主要芯片接口清单强制检查，以及系统框图默认可选、生成后的 `.drawio`/PNG 格式检查；
- 报告 Markdown 图片可嵌入为离线 PDF，缺失图片会明确显示；
- Markdown 表格、严重程度标记和嵌套列表转换。
- 快速审核原截图不被修改、三色圈注与中文意见栏正确生成、归一化坐标和覆盖保护有效。
