# CL-Review-HW 脚本使用

脚本只依赖 Python 标准库；PDF 导出需要 Chrome、Edge 或 Chromium。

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

输出 `<project>/review/coverage-report.md`。非零退出码表示仍有覆盖、证据、资料门、时序专项或阶段状态缺口。

## 5. PDF 导出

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

## 6. 回归测试

```bash
python -m unittest discover -s tests -v
```

回归测试验证：

- EDIF 多实例、匿名网络、重命名属性、未连接引脚；
- 理想 `R/C/L/FB` 标记和 Datasheet 门排除；
- 状态初始化、阶段/资料门更新和断点持久化；
- 全覆盖通过 `check_coverage.py --require-complete`；
- Markdown 表格、严重程度标记和嵌套列表转换。
