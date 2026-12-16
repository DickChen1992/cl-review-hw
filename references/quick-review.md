# CL-Review-HW 局部快速审核模式

当用户提供某一段原理图截图，要求结合芯片 Datasheet、参考原理图或局部网络快速审核时使用本模式。快速审核是局部诊断，不等同于 EDIF + 完整 PDF 的六阶段整板评审。

## 1. 输入与边界

必需或推荐输入：

- **必需：** 清晰的局部原理图截图（PNG/JPG 等），截图中应能辨认器件位号、型号、引脚号、网络名和关键外围参数；
- **至少一项审核依据：** 芯片 Datasheet，或可信参考原理图/官方评估板原理图；
- **辅助上下文：** 芯片完整型号、目标电源/接口条件和已知设计意图。

如果只有截图而没有 Datasheet/参考原理图：

- 只指出截图本身能够证明的问题，例如明显短路、悬空、极性/线序错误、反馈拓扑缺失或参数标注矛盾；
- 涉及器件推荐外围、上下电时序、复用脚、内部偏置、额定值或寄存器行为的结论，必须标注“需对照 Datasheet 确认”，不得猜测；
- 不足以判断的内容不要为了凑数量标成高风险。

局部快速审核不要求 EDIF、完整 PDF、RefDes 覆盖矩阵和 `review-state.json`，也不得输出“整板通过”“整板审核完成”等整板结论。

## 2. 审核与标注流程

1. **读取截图尺寸并检查清晰度：** 记录原图宽高，确认截图包含待审电路和必要的引脚/网络文字。多张互不重叠截图应分别生成标注图。
2. **核对依据：** 从 Datasheet/参考原理图中提取对应页、章节或参考位号。可用 `pdftotext`、PDF 查看工具或 `$pdf` Skill；每条问题至少记录一个可追溯依据。
3. **形成问题清单：** 按以下三级划分：
   - **高（红色）：** 有明确依据证明可能不工作、损坏、超规格、关键反馈/供电/时序错误；
   - **中（橙色）：** 与手册/参考设计不一致，或存在裕量不足、保护缺失、启动/状态不确定等中等风险；
   - **低（蓝色）：** 可制造性、可测试性、可读性、标注或 Layout 建议，不直接证明当前功能失败。
4. **确定圈注位置：** 在原截图左上角为原点的像素坐标中，为每个问题给出 `[x, y, width, height]`。也可以使用 `coordinate_mode: "normalized"`，此时坐标为 0～1。
5. **生成标注图：** 运行 `scripts/annotate_quick_review.py`，生成：
   - 标注 PNG：原截图不裁切、不重绘，作为固定底图；红色/橙色/蓝色椭圆圈出一处问题，旁边以同色编号方框标识；
   - 右侧中文意见栏：标题为“评审意见（共 N 条）”，每条有同色边框/底色、级别、问题标题和中文意见；
   - Markdown 评审稿：包含摘要、依据、问题表和范围限制。
6. **检查成品：** 打开标注 PNG，确认圈注框覆盖到正确器件/网络、编号与右侧意见一一对应、中文无乱码、文字未截断；位置不准确时修改 JSON 的 `bbox` 并加 `--overwrite` 重绘。
7. **交付：** 给出 PNG 和 Markdown 路径，列出高/中/低数量和主要问题，明确这是局部快速审核及其输入限制。

## 3. findings.json 格式

```json
{
  "title": "U1 电源电路快速审核（标注版）",
  "subtitle": "依据 U1 Datasheet p.12 与参考原理图 Rev B",
  "summary": "发现 1 项高风险、1 项中风险和 1 项低风险建议。",
  "evidence": [
    "U1 Datasheet p.12，Typical Application",
    "官方评估板原理图 Rev B"
  ],
  "footnote": "截图外电路、无法辨认的网络和芯片寄存器行为需补充资料后确认。",
  "coordinate_mode": "pixels",
  "findings": [
    {
      "id": "Q-001",
      "severity": "high",
      "title": "反馈网络断开",
      "bbox": [120, 80, 240, 160],
      "comment": "FB 引脚没有连接到反馈分压节点，稳压器无法闭环。",
      "evidence": "Datasheet p.12 典型应用电路。",
      "fix": "将 FB、上分压和下分压公共端连接到同一反馈网络。"
    },
    {
      "id": "Q-002",
      "severity": "medium",
      "title": "输入去耦不足",
      "bbox": {"x": 420, "y": 140, "width": 180, "height": 120},
      "comment": "输入去耦容量低于目标负载下的推荐值。",
      "evidence": "Datasheet p.10 推荐外围。",
      "fix": "补充低 ESR 陶瓷电容，并靠近 VIN/GND 放置。"
    },
    {
      "id": "Q-003",
      "severity": "low",
      "title": "建议增加测试点",
      "bbox": [760, 120, 180, 120],
      "comment": "建议增加输出测试点，便于样机调试。"
    }
  ]
}
```

字段规则：

- `severity` 支持 `high/critical/高`、`medium/中`、`low/suggestion/低`；面板统一显示为“高 / 中 / 低”；
- `bbox` 使用 `[x, y, width, height]` 或 `{"x","y","width","height"}`；
- `coordinate_mode` 为 `pixels` 时坐标为原图像素；为 `normalized` 时 x/width 为原图宽度的 0～1，y/height 为原图高度的 0～1；
- `comment` 必填且使用中文；`evidence`、`fix` 可选，但涉及器件行为、额定值或推荐外围时应有依据；
- `title` 必填；`summary`、`subtitle`、`evidence`、`footnote` 用于 Markdown 和右侧说明。

## 4. 调用脚本

```powershell
python scripts/annotate_quick_review.py `
  --image "<schematic-crop.png>" `
  --findings "<findings.json>" `
  --output-png "<quick-review.png>" `
  --output-md "<quick-review.md>" `
  --panel-width 620
```

可选参数：

- `--font` / `--font-bold`：指定支持中文的字体文件；未指定时自动查找微软雅黑、黑体、Noto Sans CJK、PingFang 等；
- `--overwrite`：确认覆盖已有输出；
- `--title`：覆盖 JSON 中的标题。

输出文件名建议放在项目的 `quick-review/` 目录：

```text
quick-review/<对象或芯片>_quick-review_<日期>.png
quick-review/<对象或芯片>_quick-review_<日期>.md
```

同名文件已存在时追加顺序号，不静默覆盖。

## 5. 版式与证据要求

- 原截图作为固定底图，不重绘、不改变比例；
- 右侧意见栏位于底图右侧，标题显示总数，图例为红=高、橙=中、蓝=低；
- 每条意见框的颜色与底圈颜色、编号方框一致；
- 圈注范围应尽量覆盖完整器件/网络，避免只圈到电阻、导线末端或空白区域；
- 右侧每条意见至少包含“当前问题”和“修改建议”；有依据时补充 Datasheet 页码/章节；
- 超出截图的连接、不可读的位号/网络名、未提供的芯片型号不得推断为已验证；
- 若用户之后再提供完整 EDIF + PDF，应进入普通六阶段整板审核，而不是把快速审核结果冒充整板闭环。
