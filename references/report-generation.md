# CL-Review-HW 评审报告与 PDF 排版

阶段 1～6 完成后读取本文件。Markdown 是证据源，PDF 是正式交付成品。

## 1. 命名规则

正式报告：

```text
<原理图名>_<版本号>_hw-review-report.md
<原理图名>_<版本号>_hw-review-report.pdf
```

审核未完成：

```text
<原理图名>_<版本号>_hw-review-incomplete.md
<原理图名>_<版本号>_hw-review-incomplete.pdf
```

规则：

- 原理图名取当前原理图文件主名，或 PDF 标题栏/工程属性中的明确工程名；
- 版本号取 PDF 标题栏 Rev/Revision 字段，去掉 `Rev`/`Revision` 前缀，例如 `Rev VA.01` → `VA.01`；
- 空格和非法文件字符替换为 `-`，保留版本主体；
- 无法确认版本号时先询问用户，不得编造；
- 同名文件已存在时，在末尾追加评审日期或顺序号，不静默覆盖。

示例：

```text
EXAMPLE_BOARD_RevA_hw-review-report.pdf
```

## 2. 报告骨架

使用 [review-report-template.md](../assets/review-report-template.md)。

正式报告必须包含：

1. 评审对象、原理图名、版本、范围、日期；
2. 最终结论及严重/中等/建议/未验证数量；
3. **当前问题总表**，按“严重 → 中等 → 建议”排序；
4. 每个问题：证据、现状、应有设计、影响、严重程度、具体修改、复核方式；
5. 输入文件基线、SHA-256、页数/实例数/网络数；
6. 阶段 1～3 的 Datasheet 输入门；
7. 六个阶段的状态和摘要；
8. 上下电时序专项状态；无要求时写“不适用（未发现明确上下电时序要求）”；
9. RefDes/逐引脚覆盖统计和 `review/coverage-report.md` 结果；
10. 工程假设与用户覆盖记录；
11. 可选的软硬件接口对齐结果；
12. 未验证项、不适用项、整板闭环和范围限制；
13. Datasheet 与证据索引。

## 3. 问题表达

每个问题必须能直接回答：

1. 当前哪里有问题；
2. 严重程度是多少；
3. 原理图具体应该怎样改。

不得只写“请确认”。若设计意图未明，应给出可选修改方向，以及选择方向时需要确认的事实。

## 4. PDF 生成

最终 PDF 使用已安装的专用 `pdf` Skill（`$pdf`）完成排版、导出和检查。若 Skill 不可用，先用 `skill-installer` 安装 `anthropics/skills` 的 `skills/pdf`。

本 Skill 提供固定排版资产：

- [report-style.css](../assets/report-style.css)
- `scripts/render_report_pdf.py`

在 Windows 上可使用 Chrome/Edge；在 Linux/macOS 上自动寻找 Chromium。显式指定浏览器：

```powershell
$env:CL_REVIEW_BROWSER = "C:\Program Files\Google\Chrome\Application\chrome.exe"
python scripts/render_report_pdf.py `
  --input <report.md> `
  --output <report.pdf> `
  --title "<原理图名> <版本号> 原理图评审报告" `
  --overwrite
```

脚本会：

- 将 Markdown 转为带固定样式的 HTML；
- 用 A4 横向版式打印为 PDF；
- 对严重/中等/建议添加视觉标记；
- 允许宽表跨页并重复表头；
- 输出后检查 PDF 头和文字层。

## 5. 排版要求

- 中文字体清晰且可检索；
- 标题层级统一；
- 问题总表靠前；
- 严重程度有明显视觉区分；
- 标题不悬在页尾；
- 表格行尽量不拆分，跨页重复表头；
- 代码、型号、文件名不截断；
- 页脚/页码统一；
- 最终 PDF 应保留文本层，便于复制和审核。

## 6. 导出后验证

必须确认：

```bash
pdfinfo <report.pdf>
pdftotext -layout <report.pdf> -
```

人工或渲染检查：

- PDF 可打开且不是空白；
- 页数、页幅合理；
- 中文正常显示；
- 标题、问题总表、六阶段、未验证项和证据索引均存在；
- 最后一段完整，无表格截断；
- 报告名与原理图名、版本号一致；
- 将 PDF SHA-256 和生成日期记录到状态文件或报告输入基线。

## 7. 状态规则

- `--require-complete` 通过且最终结论为“整板通过/整板存在偏差”时，生成正式报告；
- 关键证据或必需阶段未完成时，只能生成 `hw-review-incomplete.md/.pdf`；
- 报告不得把 `unverified` 算作通过；
- 用户确认的假设必须与正式证据分开；
- PDF 未生成或验证失败时，不得宣称报告交付完成。
