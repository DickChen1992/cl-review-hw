# CL-Review-HW

面向 OrCAD Capture 原理图的强制分阶段、可恢复、证据驱动审核 Skill。

当前版本：**1.0.0**

## 能力

- 从 EDIF 2.0 `.edn/.edf` 和完整原理图 PDF 建立可追溯输入基线；
- 按“电源 → 主控 → 主要芯片 → 接口 → 原理图 DFM → 整板审核”执行；
- 电源阶段包含可选的上下电时序专项；
- 普通电阻、电容、电感、磁珠按理想器件处理，不要求 Datasheet；
- Datasheet 按“当前项目 → 本地资料库 → 立创商城 → 贸泽中国 → 厂商官网”获取并归档；
- 强制生成 `Datasheet/index.md`、状态文件、RefDes 覆盖矩阵和逐引脚覆盖矩阵；
- 支持中断恢复、工程假设记录和可选软硬件接口对齐；
- 使用专用 `pdf` Skill 生成中文字体、宽表格和问题分级清晰的 PDF 报告。

## 安装

将仓库放到 Codex skills 目录：

```bash
git clone https://github.com/DickChen1992/cl-review-hw.git ~/.codex/skills/cl-review-hw
```

也可将已有仓库目录 Junction/软链接到 `~/.codex/skills/cl-review-hw`。

## 依赖

- Python 3.10+；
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

## 目录

```text
SKILL.md
VERSION
assets/       报告模板与 PDF 样式
references/   审核内容、资料流程、恢复机制、报告与脚本参考
scripts/      状态、EDIF 解析、资料查找、覆盖检查与 PDF 导出
tests/        最小回归样例
```

## 回归测试

```bash
python -m unittest discover -s tests -v
```

## 私有数据

审核网表、原理图 PDF、Datasheet 和生成的报告不应提交到本 Skill 仓库。`.gitignore` 默认排除常见审核产物目录；仍应在提交前检查 `git status`。
