from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

try:
    from PIL import Image, ImageDraw

    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@unittest.skipUnless(PIL_AVAILABLE, "Pillow is required for quick review tests")
class QuickReviewTests(unittest.TestCase):
    def _make_screenshot(self, path: Path, size: tuple[int, int] = (800, 500)) -> None:
        image = Image.new("RGB", size, (255, 255, 255))
        draw = ImageDraw.Draw(image)
        draw.rectangle((80, 80, 260, 180), outline=(40, 40, 40), width=3)
        draw.line((260, 130, 350, 130), fill=(40, 40, 40), width=2)
        draw.rectangle((350, 180, 510, 300), outline=(40, 40, 40), width=3)
        draw.line((510, 240, 620, 240), fill=(40, 40, 40), width=2)
        image.save(path, format="PNG")

    def test_number_marker_background_is_translucent(self) -> None:
        import annotate_quick_review

        font_path = annotate_quick_review.find_font(
            None,
            annotate_quick_review.FONT_CANDIDATES_BOLD,
        )
        font = annotate_quick_review.load_font(font_path, 18)
        overlay = Image.new("RGBA", (80, 60), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        color = (211, 47, 47)
        annotate_quick_review.draw_number_box(draw, 5, 5, 1, color, font)

        colored_pixels = [
            pixel
            for pixel in (
                overlay.getpixel((x, y))
                for y in range(overlay.height)
                for x in range(overlay.width)
            )
            if pixel[:3] == color
        ]
        self.assertTrue(colored_pixels)
        self.assertEqual(
            {pixel[3] for pixel in colored_pixels},
            {annotate_quick_review.MARKER_FILL_ALPHA},
        )
        self.assertLess(annotate_quick_review.MARKER_FILL_ALPHA, 255)

    def test_marker_position_avoids_ellipse_and_schematic_content(self) -> None:
        import annotate_quick_review

        image = Image.new("RGB", (180, 120), (255, 255, 255))
        draw = ImageDraw.Draw(image)
        draw.line((0, 55, 179, 55), fill=(30, 30, 30), width=2)
        draw.rectangle((55, 35, 95, 70), outline=(30, 30, 30), width=2)

        target = (50, 30, 100, 75)
        marker_size = (30, 28)
        content_mask = annotate_quick_review.build_annotation_content_mask(image)
        position = annotate_quick_review.find_clear_marker_position(
            content_mask,
            [target],
            [],
            target,
            marker_size,
        )

        self.assertIsNotNone(position)
        x, y = position
        marker_box = (x, y, x + marker_size[0], y + marker_size[1])
        self.assertFalse(
            annotate_quick_review.rectangles_overlap(
                marker_box,
                target,
                annotate_quick_review.MARKER_ELLIPSE_GAP,
            )
        )
        self.assertIsNone(content_mask.crop(marker_box).getbbox())

    def test_render_quick_review_png_and_markdown_with_three_severities(self) -> None:
        import annotate_quick_review

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            screenshot = base / "screenshot.png"
            self._make_screenshot(screenshot)
            original_hash = file_hash(screenshot)
            findings = base / "findings.json"
            findings.write_text(
                json.dumps(
                    {
                        "title": "U1 电源局部快速审核（标注版）",
                        "subtitle": "U1 数据手册与参考电路对照",
                        "summary": "发现 1 项高风险、1 项中风险和 1 项低风险建议。",
                        "evidence": ["U1 Datasheet p.12", "参考原理图 Rev B"],
                        "footnote": "截图外电路和无法辨认的网络需补充网表后确认。",
                        "findings": [
                            {
                                "id": "Q-001",
                                "severity": "critical",
                                "title": "反馈网络断开",
                                "bbox": [80, 80, 180, 100],
                                "comment": "FB 引脚未连接反馈分压节点，稳压器无法闭环。",
                                "evidence": "Datasheet 第 12 页典型应用电路。",
                                "fix": "将 FB、上分压和下分压连接至同一反馈节点。",
                            },
                            {
                                "id": "Q-002",
                                "severity": "medium",
                                "title": "输入去耦不足",
                                "bbox": {"x": 350, "y": 180, "width": 160, "height": 120},
                                "comment": "按目标负载估算，输入电容低于手册推荐。",
                                "fix": "补充低 ESR 陶瓷电容并靠近 VIN 放置。",
                            },
                            {
                                "id": "Q-003",
                                "severity": "suggestion",
                                "title": "测试点建议",
                                "bbox": [620, 180, 120, 120],
                                "comment": "建议增加输出电压测试点，便于样机调试。",
                            },
                        ],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            output_png = base / "quick-review.png"
            output_md = base / "quick-review.md"
            result = annotate_quick_review.main(
                [
                    "--image",
                    str(screenshot),
                    "--findings",
                    str(findings),
                    "--output-png",
                    str(output_png),
                    "--output-md",
                    str(output_md),
                    "--panel-width",
                    "620",
                ]
            )
            self.assertEqual(result, 0)
            self.assertEqual(file_hash(screenshot), original_hash)

            annotated = Image.open(output_png).convert("RGB")
            self.assertGreater(annotated.width, 800)
            self.assertGreaterEqual(annotated.height, 500)
            colors = {color for _, color in annotated.getcolors(maxcolors=10_000_000)}
            self.assertIn((211, 47, 47), colors)
            self.assertIn((238, 108, 0), colors)
            self.assertIn((25, 118, 210), colors)
            schematic_region = annotated.crop((0, 0, 830, annotated.height))
            schematic_colors = {
                color
                for _, color in schematic_region.getcolors(maxcolors=10_000_000)
            }
            self.assertNotIn((211, 47, 47), schematic_colors)
            self.assertNotIn((238, 108, 0), schematic_colors)
            self.assertNotIn((25, 118, 210), schematic_colors)

            markdown = output_md.read_text(encoding="utf-8")
            self.assertIn("# U1 电源局部快速审核（标注版）", markdown)
            self.assertIn("![快速审核标注图](quick-review.png)", markdown)
            self.assertIn("| 1 | 高 |", markdown)
            self.assertIn("| 2 | 中 |", markdown)
            self.assertIn("| 3 | 低 |", markdown)
            self.assertIn("反馈网络断开", markdown)
            self.assertIn("红色=高，橙色=中，蓝色=低", markdown)

    def test_normalized_bbox_and_overwrite_protection(self) -> None:
        import annotate_quick_review

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            screenshot = base / "screen.png"
            self._make_screenshot(screenshot, (400, 300))
            findings = base / "findings.json"
            findings.write_text(
                json.dumps(
                    {
                        "title": "局部审核",
                        "coordinate_mode": "normalized",
                        "findings": [
                            {
                                "severity": "高",
                                "title": "高风险问题",
                                "bbox": [0.10, 0.20, 0.25, 0.20],
                                "comment": "高风险中文意见。",
                            },
                            {
                                "severity": "低",
                                "title": "低风险建议",
                                "bbox": [0.60, 0.50, 0.20, 0.20],
                                "comment": "低风险中文建议。",
                            },
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            output_png = base / "out.png"
            output_md = base / "out.md"
            args = [
                "--image",
                str(screenshot),
                "--findings",
                str(findings),
                "--output-png",
                str(output_png),
                "--output-md",
                str(output_md),
            ]
            self.assertEqual(annotate_quick_review.main(args), 0)
            markdown = output_md.read_text(encoding="utf-8")
            self.assertIn("x=40, y=60, w=100, h=60", markdown)
            self.assertIn("| 1 | 高 |", markdown)
            self.assertIn("| 2 | 低 |", markdown)

            self.assertEqual(annotate_quick_review.main(args), 2)
            self.assertEqual(annotate_quick_review.main(args + ["--overwrite"]), 0)

    def test_zero_findings_renders_an_explicit_no_issue_panel(self) -> None:
        import annotate_quick_review

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            screenshot = base / "screen.png"
            self._make_screenshot(screenshot, (480, 300))
            findings = base / "findings.json"
            findings.write_text(
                json.dumps(
                    {
                        "title": "局部快速审核",
                        "summary": "本次截图范围内未发现可确认问题。",
                        "findings": [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            output_png = base / "out.png"
            output_md = base / "out.md"
            self.assertEqual(
                annotate_quick_review.main(
                    [
                        "--image",
                        str(screenshot),
                        "--findings",
                        str(findings),
                        "--output-png",
                        str(output_png),
                        "--output-md",
                        str(output_md),
                    ]
                ),
                0,
            )
            self.assertTrue(output_png.exists())
            markdown = output_md.read_text(encoding="utf-8")
            self.assertIn("| 编号 | 级别 |", markdown)
            self.assertIn("未发现可确认问题", markdown)


if __name__ == "__main__":
    unittest.main()
