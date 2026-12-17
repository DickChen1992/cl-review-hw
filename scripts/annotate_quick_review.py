#!/usr/bin/env python3
"""Render a quick schematic screenshot review with fixed base image and Chinese comment panel."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps
except ImportError as exc:  # pragma: no cover - exercised only without Pillow
    raise SystemExit(
        "Pillow is required for quick review annotation. Install with: pip install Pillow"
    ) from exc


SEVERITIES = {
    "high": {
        "label": "高",
        "order": 0,
        "color": (211, 47, 47),
    },
    "medium": {
        "label": "中",
        "order": 1,
        "color": (238, 108, 0),
    },
    "low": {
        "label": "低",
        "order": 2,
        "color": (25, 118, 210),
    },
}

SEVERITY_ALIASES = {
    "high": "high",
    "critical": "high",
    "severe": "high",
    "严重": "high",
    "高": "high",
    "medium": "medium",
    "中": "medium",
    "中等": "medium",
    "suggestion": "low",
    "low": "low",
    "建议": "low",
    "低": "low",
}

ELLIPSE_FILL_ALPHA = 18
MARKER_FILL_ALPHA = 72
MARKER_TEXT_ALPHA = 250
MARKER_ELLIPSE_GAP = 4
MARKER_MARKER_GAP = 3
MARKER_SEARCH_STEP = 3
CONTENT_MASK_TOLERANCE = 24

FONT_CANDIDATES_REGULAR = [
    Path(r"C:\Windows\Fonts\msyh.ttc"),
    Path(r"C:\Windows\Fonts\simhei.ttf"),
    Path(r"C:\Windows\Fonts\simsun.ttc"),
    Path(r"/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path(r"/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf"),
    Path(r"/System/Library/Fonts/PingFang.ttc"),
]

FONT_CANDIDATES_BOLD = [
    Path(r"C:\Windows\Fonts\msyhbd.ttc"),
    Path(r"C:\Windows\Fonts\simhei.ttf"),
    Path(r"/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
    Path(r"/usr/share/fonts/opentype/noto/NotoSansCJKsc-Bold.otf"),
    Path(r"/System/Library/Fonts/PingFang.ttc"),
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def normalize_severity(value: str) -> str:
    key = str(value).strip().lower()
    if key not in SEVERITY_ALIASES:
        supported = ", ".join(sorted(SEVERITY_ALIASES))
        raise ValueError(f"Unsupported severity '{value}'. Supported: {supported}")
    return SEVERITY_ALIASES[key]


def tint(color: tuple[int, int, int], amount: float = 0.12) -> tuple[int, int, int]:
    amount = max(0.0, min(1.0, amount))
    return tuple(round(c * amount + 255 * (1.0 - amount)) for c in color)


def find_font(explicit: str | None, candidates: list[Path]) -> Path:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"Font not found: {path}")
        return path
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(
        "No Chinese-capable font found. Pass --font and optionally --font-bold."
    )


def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size=max(8, int(size)))


def resolve_bbox(
    raw_bbox: Any,
    image_size: tuple[int, int],
    normalized: bool,
) -> tuple[int, int, int, int]:
    if isinstance(raw_bbox, dict):
        if {"x", "y", "width", "height"} <= set(raw_bbox):
            values = [
                raw_bbox["x"],
                raw_bbox["y"],
                raw_bbox["width"],
                raw_bbox["height"],
            ]
        elif {"x1", "y1", "x2", "y2"} <= set(raw_bbox):
            x1, y1, x2, y2 = (
                raw_bbox["x1"],
                raw_bbox["y1"],
                raw_bbox["x2"],
                raw_bbox["y2"],
            )
            values = [x1, y1, float(x2) - float(x1), float(y2) - float(y1)]
        else:
            raise ValueError(
                "bbox object must contain x/y/width/height or x1/y1/x2/y2"
            )
    elif isinstance(raw_bbox, (list, tuple)) and len(raw_bbox) == 4:
        values = list(raw_bbox)
    else:
        raise ValueError("bbox must be [x, y, width, height] or a coordinate object")

    try:
        x, y, width, height = [float(value) for value in values]
    except (TypeError, ValueError) as exc:
        raise ValueError(f"bbox contains non-numeric value: {raw_bbox!r}") from exc

    image_width, image_height = image_size
    if normalized:
        x *= image_width
        y *= image_height
        width *= image_width
        height *= image_height

    x0 = max(0.0, min(float(image_width), x))
    y0 = max(0.0, min(float(image_height), y))
    x1 = max(0.0, min(float(image_width), x + max(0.0, width)))
    y1 = max(0.0, min(float(image_height), y + max(0.0, height)))
    if x1 - x0 < 1 or y1 - y0 < 1:
        raise ValueError(
            f"bbox is outside or too small for image {image_width}x{image_height}: {raw_bbox!r}"
        )
    return round(x0), round(y0), round(x1 - x0), round(y1 - y0)


def normalize_findings(
    payload: dict[str, Any],
    image_size: tuple[int, int],
) -> list[dict[str, Any]]:
    normalized = str(payload.get("coordinate_mode", "pixels")).strip().lower() in {
        "normalized",
        "normalised",
    }
    raw_findings = payload.get("findings")
    if not isinstance(raw_findings, list):
        raise ValueError("findings JSON must contain a 'findings' list")

    findings: list[dict[str, Any]] = []
    for source_index, item in enumerate(raw_findings):
        if not isinstance(item, dict):
            raise ValueError(f"finding #{source_index + 1} must be an object")
        severity = normalize_severity(item.get("severity", ""))
        comment = str(item.get("comment") or item.get("review") or "").strip()
        if not comment:
            raise ValueError(f"finding #{source_index + 1} has no comment/review text")
        raw_bbox = item.get("bbox", item.get("region"))
        if raw_bbox is None:
            raise ValueError(f"finding #{source_index + 1} has no bbox/region")
        bbox = resolve_bbox(raw_bbox, image_size, normalized)
        title = str(item.get("title") or item.get("id") or f"问题 {source_index + 1}").strip()
        findings.append(
            {
                "id": str(item.get("id") or f"Q-{source_index + 1:03d}"),
                "severity": severity,
                "title": title,
                "comment": comment,
                "evidence": str(item.get("evidence") or "").strip(),
                "fix": str(item.get("fix") or item.get("suggestion") or "").strip(),
                "bbox": bbox,
                "_order": source_index,
            }
        )

    findings.sort(
        key=lambda item: (SEVERITIES[item["severity"]]["order"], item["_order"])
    )
    for number, finding in enumerate(findings, start=1):
        finding["number"] = number
    return findings


def text_line_height(font: ImageFont.FreeTypeFont, factor: float = 1.42) -> int:
    return max(1, round(font.size * factor))


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> list[str]:
    text = str(text).strip()
    if not text:
        return []
    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        paragraph = paragraph.strip()
        if not paragraph:
            lines.append("")
            continue
        tokens = re.findall(r"[A-Za-z0-9_./%+\-]+|\s+|.", paragraph)
        current = ""
        for token in tokens:
            if token.isspace():
                if current and not current.endswith(" "):
                    current += " "
                continue
            candidate = current + token
            if draw.textlength(candidate, font=font) <= max_width:
                current = candidate
                continue
            if current.strip():
                lines.append(current.rstrip())
                current = ""
            if draw.textlength(token, font=font) <= max_width:
                current = token
                continue
            piece = ""
            for char in token:
                test = piece + char
                if piece and draw.textlength(test, font=font) > max_width:
                    lines.append(piece)
                    piece = char
                else:
                    piece = test
            current = piece
        lines.append(current.rstrip())
    return lines or [""]


def draw_lines(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    lines: list[str],
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
    line_factor: float = 1.42,
) -> int:
    step = text_line_height(font, line_factor)
    for line in lines:
        if line:
            draw.text((x, y), line, font=font, fill=fill)
        y += step
    return y


def measure_lines(
    lines: list[str],
    font: ImageFont.FreeTypeFont,
    line_factor: float = 1.42,
) -> int:
    return len(lines) * text_line_height(font, line_factor)


def load_image(path: Path) -> Image.Image:
    image = Image.open(path)
    image = ImageOps.exif_transpose(image)
    if image.mode in {"RGBA", "LA"} or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def build_fonts(
    regular_path: Path,
    bold_path: Path,
    scale: float,
) -> dict[str, ImageFont.FreeTypeFont]:
    return {
        "title": load_font(bold_path, round(30 * scale)),
        "subtitle": load_font(regular_path, round(17 * scale)),
        "panel_header": load_font(bold_path, round(22 * scale)),
        "legend": load_font(regular_path, round(15 * scale)),
        "card_title": load_font(bold_path, round(18 * scale)),
        "body": load_font(regular_path, round(16 * scale)),
        "small": load_font(regular_path, round(14 * scale)),
        "marker": load_font(bold_path, round(18 * scale)),
        "footnote": load_font(regular_path, round(14 * scale)),
    }


def prepare_card(
    finding: dict[str, Any],
    draw: ImageDraw.ImageDraw,
    fonts: dict[str, ImageFont.FreeTypeFont],
    text_width: int,
) -> dict[str, Any]:
    severity = SEVERITIES[finding["severity"]]
    title = f"{finding['number']}. 【{severity['label']}】{finding['title']}"
    blocks: list[dict[str, Any]] = [
        {
            "kind": "title",
            "font": fonts["card_title"],
            "color": (31, 41, 55),
            "lines": wrap_text(draw, title, fonts["card_title"], text_width),
            "gap_before": 0,
        }
    ]
    if finding["comment"]:
        blocks.append(
            {
                "kind": "body",
                "font": fonts["body"],
                "color": (31, 41, 55),
                "lines": wrap_text(draw, finding["comment"], fonts["body"], text_width),
                "gap_before": 5,
            }
        )
    if finding["evidence"]:
        blocks.append(
            {
                "kind": "small",
                "font": fonts["small"],
                "color": (75, 85, 99),
                "lines": wrap_text(
                    draw,
                    f"依据：{finding['evidence']}",
                    fonts["small"],
                    text_width,
                ),
                "gap_before": 4,
            }
        )
    if finding["fix"]:
        blocks.append(
            {
                "kind": "small",
                "font": fonts["small"],
                "color": (55, 65, 81),
                "lines": wrap_text(
                    draw,
                    f"建议：{finding['fix']}",
                    fonts["small"],
                    text_width,
                ),
                "gap_before": 4,
            }
        )
    return {
        "finding": finding,
        "blocks": blocks,
        "padding_x": 12,
        "padding_y": 10,
    }


def card_height(card: dict[str, Any]) -> int:
    height = card["padding_y"] * 2
    for block in card["blocks"]:
        height += block["gap_before"] + measure_lines(block["lines"], block["font"])
    return height


def draw_card(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    width: int,
    card: dict[str, Any],
) -> int:
    finding = card["finding"]
    color = SEVERITIES[finding["severity"]]["color"]
    height = card_height(card)
    draw.rounded_rectangle(
        (x, y, x + width, y + height),
        radius=8,
        fill=tint(color, 0.10),
        outline=color,
        width=2,
    )
    text_x = x + card["padding_x"]
    cursor_y = y + card["padding_y"]
    for block in card["blocks"]:
        cursor_y += block["gap_before"]
        cursor_y = draw_lines(
            draw,
            text_x,
            cursor_y,
            block["lines"],
            block["font"],
            block["color"],
        )
    return y + height


def draw_legend(
    draw: ImageDraw.ImageDraw,
    right_x: int,
    center_y: int,
    font: ImageFont.FreeTypeFont,
) -> None:
    items = [("高", "high"), ("中", "medium"), ("低", "low")]
    gap = 16
    dot_radius = 5
    total_width = 0
    widths: list[int] = []
    for label, _ in items:
        label_width = round(draw.textlength(label, font=font))
        widths.append(label_width)
        total_width += dot_radius * 2 + 5 + label_width + gap
    total_width -= gap
    x = right_x - total_width
    for (label, key), label_width in zip(items, widths):
        color = SEVERITIES[key]["color"]
        draw.ellipse(
            (x, center_y - dot_radius, x + dot_radius * 2, center_y + dot_radius),
            fill=color,
        )
        x += dot_radius * 2 + 5
        draw.text((x, center_y - font.size * 0.62), label, font=font, fill=(55, 65, 81))
        x += label_width + gap


def number_box_size(
    draw: ImageDraw.ImageDraw,
    number: int,
    font: ImageFont.FreeTypeFont,
) -> tuple[int, int]:
    label = str(number)
    text_box = draw.textbbox((0, 0), label, font=font)
    width = max(30, (text_box[2] - text_box[0]) + 16)
    height = max(28, (text_box[3] - text_box[1]) + 12)
    return width, height


def draw_number_box(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    number: int,
    color: tuple[int, int, int],
    font: ImageFont.FreeTypeFont,
) -> None:
    label = str(number)
    text_box = draw.textbbox((0, 0), label, font=font)
    width, height = number_box_size(draw, number, font)
    draw.rounded_rectangle(
        (x, y, x + width - 1, y + height - 1),
        radius=4,
        fill=(*color, MARKER_FILL_ALPHA),
    )
    text_x = x + (width - (text_box[2] - text_box[0])) / 2
    text_y = y + (height - (text_box[3] - text_box[1])) / 2 - text_box[1]
    draw.text(
        (text_x, text_y),
        label,
        font=font,
        fill=(17, 24, 39, MARKER_TEXT_ALPHA),
    )


def estimate_background_color(image: Image.Image) -> tuple[int, int, int]:
    sample = image.copy()
    sample.thumbnail((400, 400))
    colors = sample.getcolors(maxcolors=sample.width * sample.height)
    if not colors:
        return (255, 255, 255)
    return max(colors, key=lambda item: item[0])[1]


def build_annotation_content_mask(image: Image.Image) -> Image.Image:
    """Mark pixels that differ enough from the dominant schematic background."""
    background = estimate_background_color(image)
    channel_differences = []
    for channel, background_value in zip(image.split(), background):
        background_channel = Image.new("L", image.size, background_value)
        channel_differences.append(ImageChops.difference(channel, background_channel))
    raw_difference = ImageChops.lighter(
        ImageChops.lighter(channel_differences[0], channel_differences[1]),
        channel_differences[2],
    )
    return raw_difference.point(
        lambda value: 255 if value > CONTENT_MASK_TOLERANCE else 0
    )


def rectangles_overlap(
    first: tuple[int, int, int, int],
    second: tuple[int, int, int, int],
    gap: int = 0,
) -> bool:
    return (
        first[0] < second[2] + gap
        and first[2] + gap > second[0]
        and first[1] < second[3] + gap
        and first[3] + gap > second[1]
    )


def rectangle_distance(
    first: tuple[int, int, int, int],
    second: tuple[int, int, int, int],
) -> int:
    horizontal = max(second[0] - first[2], first[0] - second[2], 0)
    vertical = max(second[1] - first[3], first[1] - second[3], 0)
    return horizontal + vertical


def marker_box_is_clear(
    box: tuple[int, int, int, int],
    content_mask: Image.Image,
    ellipse_rects: list[tuple[int, int, int, int]],
    marker_rects: list[tuple[int, int, int, int]],
) -> bool:
    image_width, image_height = content_mask.size
    if box[0] < 0 or box[1] < 0 or box[2] > image_width or box[3] > image_height:
        return False
    if any(
        rectangles_overlap(box, ellipse, MARKER_ELLIPSE_GAP)
        for ellipse in ellipse_rects
    ):
        return False
    if any(
        rectangles_overlap(box, marker, MARKER_MARKER_GAP)
        for marker in marker_rects
    ):
        return False
    return content_mask.crop(box).getbbox() is None


def ordered_marker_anchors(
    low: int,
    high: int,
    desired: int,
) -> list[int]:
    if low > high:
        return []
    desired = max(low, min(high, desired))
    values = {desired}
    for offset in range(MARKER_SEARCH_STEP, max(desired - low, high - desired) + 1, MARKER_SEARCH_STEP):
        left = desired - offset
        right = desired + offset
        if left >= low:
            values.add(left)
        if right <= high:
            values.add(right)
    for value in range(low, high + 1, MARKER_SEARCH_STEP):
        values.add(value)
    values.add(low)
    values.add(high)
    return sorted(
        values,
        key=lambda value: (abs(value - desired), value),
    )


def candidate_marker_positions(
    target: tuple[int, int, int, int],
    size: tuple[int, int],
    image_size: tuple[int, int],
):
    image_width, image_height = image_size
    width, height = size
    left, top, right, bottom = target
    center_x = round((left + right) / 2)
    center_y = round((top + bottom) / 2)

    horizontal_low = max(0, left - width // 2)
    horizontal_high = min(image_width - width, right - width // 2)
    horizontal_anchors = ordered_marker_anchors(
        horizontal_low,
        horizontal_high,
        center_x - width // 2,
    )
    vertical_low = max(0, top - height // 2)
    vertical_high = min(image_height - height, bottom - height // 2)
    vertical_anchors = ordered_marker_anchors(
        vertical_low,
        vertical_high,
        center_y - height // 2,
    )

    max_distance = max(image_width, image_height)
    for distance in range(
        MARKER_ELLIPSE_GAP,
        max_distance + 1,
        MARKER_SEARCH_STEP,
    ):
        upper_y = top - height - distance
        lower_y = bottom + distance
        if 0 <= upper_y <= image_height - height:
            for x in horizontal_anchors:
                yield (x, upper_y)
        if 0 <= lower_y <= image_height - height:
            for x in horizontal_anchors:
                yield (x, lower_y)

        left_x = left - width - distance
        right_x = right + distance
        if 0 <= left_x <= image_width - width:
            for y in vertical_anchors:
                yield (left_x, y)
        if 0 <= right_x <= image_width - width:
            for y in vertical_anchors:
                yield (right_x, y)


def find_clear_marker_position(
    content_mask: Image.Image,
    ellipse_rects: list[tuple[int, int, int, int]],
    marker_rects: list[tuple[int, int, int, int]],
    target: tuple[int, int, int, int],
    size: tuple[int, int],
) -> tuple[int, int] | None:
    width, height = size
    for x, y in candidate_marker_positions(target, size, content_mask.size):
        box = (x, y, x + width, y + height)
        if marker_box_is_clear(box, content_mask, ellipse_rects, marker_rects):
            return x, y

    image_width, image_height = content_mask.size
    best: tuple[int, int] | None = None
    best_distance: int | None = None
    for y in range(0, image_height - height + 1, MARKER_SEARCH_STEP):
        for x in range(0, image_width - width + 1, MARKER_SEARCH_STEP):
            box = (x, y, x + width, y + height)
            if not marker_box_is_clear(
                box,
                content_mask,
                ellipse_rects,
                marker_rects,
            ):
                continue
            distance = rectangle_distance(box, target)
            if best_distance is None or distance < best_distance:
                best = (x, y)
                best_distance = distance
    return best


def render_annotated_image(
    image: Image.Image,
    payload: dict[str, Any],
    findings: list[dict[str, Any]],
    regular_font: Path,
    bold_font: Path,
    panel_width: int | None,
    title_override: str | None = None,
) -> Image.Image:
    image_width, image_height = image.size
    margin = 18
    gap = 18
    if panel_width is None:
        panel_width = max(480, min(760, round(image_width * 0.32)))
    else:
        panel_width = max(480, panel_width)

    scale = max(0.85, min(1.20, panel_width / 620.0))
    fonts = build_fonts(regular_font, bold_font, scale)

    title = str(title_override or payload.get("title") or "原理图局部快速审核").strip()
    subtitle = str(payload.get("subtitle") or payload.get("summary") or "").strip()

    temp = Image.new("RGB", (max(image_width, panel_width, 10), 10), "white")
    temp_draw = ImageDraw.Draw(temp)

    title_lines = wrap_text(temp_draw, title, fonts["title"], image_width)
    subtitle_lines = (
        wrap_text(temp_draw, subtitle, fonts["subtitle"], image_width)
        if subtitle
        else []
    )
    title_height = measure_lines(title_lines, fonts["title"], 1.35)
    subtitle_height = measure_lines(subtitle_lines, fonts["subtitle"], 1.38)
    top_height = title_height + (subtitle_height + 6 if subtitle_lines else 0) + 10

    card_text_width = panel_width - 24
    cards = [
        prepare_card(finding, temp_draw, fonts, card_text_width)
        for finding in findings
    ]
    header_height = round(50 * scale)
    card_gap = round(9 * scale)
    panel_cursor = margin + header_height + 10
    for card in cards:
        panel_cursor += card_height(card) + card_gap
    empty_box_height = round(62 * scale) if not cards else 0
    if not cards:
        panel_cursor += empty_box_height + 12

    footnote = str(payload.get("footnote") or "").strip()
    footnote_lines: list[str] = []
    if footnote:
        footnote_lines = wrap_text(
            temp_draw,
            f"注：{footnote}",
            fonts["footnote"],
            panel_width - 24,
        )
        panel_cursor += (
            len(footnote_lines) * text_line_height(fonts["footnote"], 1.40) + 22
        )
    panel_bottom = panel_cursor

    left_y = margin + top_height
    ellipse_geometries: list[dict[str, Any]] = []
    ellipse_rects_local: list[tuple[int, int, int, int]] = []
    for finding in findings:
        x, y, width, height = finding["bbox"]
        padding = max(3, round(min(max(width, height) * 0.06, 6)))
        left = max(margin + 1, margin + x - padding)
        top = max(left_y + 1, left_y + y - padding)
        right = min(margin + image_width - 1, margin + x + width + padding)
        bottom = min(left_y + image_height - 1, left_y + y + height + padding)
        if right - left < 28:
            center = (left + right) / 2
            left = max(margin + 1, center - 14)
            right = min(margin + image_width - 1, center + 14)
        if bottom - top < 28:
            center = (top + bottom) / 2
            top = max(left_y + 1, center - 14)
            bottom = min(left_y + image_height - 1, center + 14)
        ellipse_geometries.append(
            {
                "finding": finding,
                "box": (left, top, right, bottom),
            }
        )
        ellipse_rects_local.append(
            (
                round(left - margin),
                round(top - left_y),
                round(right - margin),
                round(bottom - left_y),
            )
        )

    marker_sizes = [
        number_box_size(temp_draw, finding["number"], fonts["marker"])
        for finding in findings
    ]
    content_mask = build_annotation_content_mask(image)
    marker_positions: list[tuple[int, int] | None] = []
    placed_marker_rects_local: list[tuple[int, int, int, int]] = []
    for finding, size, ellipse_rect in zip(
        findings,
        marker_sizes,
        ellipse_rects_local,
    ):
        local_position = find_clear_marker_position(
            content_mask,
            ellipse_rects_local,
            placed_marker_rects_local,
            ellipse_rect,
            size,
        )
        if local_position is None:
            marker_positions.append(None)
            continue
        local_x, local_y = local_position
        placed_marker_rects_local.append(
            (
                local_x,
                local_y,
                local_x + size[0],
                local_y + size[1],
            )
        )
        marker_positions.append((margin + local_x, left_y + local_y))

    if any(position is None for position in marker_positions):
        gap = max(gap, max(size[0] for size in marker_sizes) + 16)

    canvas_height = max(left_y + image_height + margin, panel_bottom + margin)
    canvas_width = margin + image_width + gap + panel_width + margin
    canvas = Image.new("RGB", (canvas_width, canvas_height), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    cursor_y = margin
    cursor_y = draw_lines(
        draw,
        margin,
        cursor_y,
        title_lines,
        fonts["title"],
        (17, 24, 39),
        1.35,
    )
    if subtitle_lines:
        cursor_y += 6
        draw_lines(
            draw,
            margin,
            cursor_y,
            subtitle_lines,
            fonts["subtitle"],
            (75, 85, 99),
            1.38,
        )

    gutter_x = margin + image_width + 8
    gutter_marker_rects: list[tuple[int, int, int, int]] = []
    for index, position in enumerate(marker_positions):
        if position is not None:
            continue
        size = marker_sizes[index]
        ellipse_rect = ellipse_rects_local[index]
        desired_y = (
            left_y
            + round((ellipse_rect[1] + ellipse_rect[3]) / 2)
            - size[1] // 2
        )
        minimum_y = left_y
        maximum_y = canvas_height - size[1] - margin
        desired_y = max(minimum_y, min(maximum_y, desired_y))
        step = size[1] + MARKER_MARKER_GAP
        candidates = [desired_y]
        for offset in range(step, canvas_height, step):
            candidates.extend((desired_y - offset, desired_y + offset))
        for y in candidates:
            if y < minimum_y or y > maximum_y:
                continue
            candidate_rect = (
                gutter_x,
                y,
                gutter_x + size[0],
                y + size[1],
            )
            if any(
                rectangles_overlap(
                    candidate_rect,
                    placed,
                    MARKER_MARKER_GAP,
                )
                for placed in gutter_marker_rects
            ):
                continue
            marker_positions[index] = (gutter_x, y)
            gutter_marker_rects.append(candidate_rect)
            break

    canvas.paste(image, (margin, left_y))
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(overlay)

    for geometry in ellipse_geometries:
        finding = geometry["finding"]
        color = SEVERITIES[finding["severity"]]["color"]
        overlay_draw.ellipse(
            geometry["box"],
            fill=(*color, ELLIPSE_FILL_ALPHA),
        )

    for finding, marker_position in zip(findings, marker_positions):
        if marker_position is None:
            continue
        color = SEVERITIES[finding["severity"]]["color"]
        draw_number_box(
            overlay_draw,
            marker_position[0],
            marker_position[1],
            finding["number"],
            color,
            fonts["marker"],
        )

    canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(canvas)

    panel_x = margin + image_width + gap
    panel_top = margin
    panel_right = panel_x + panel_width
    draw.rounded_rectangle(
        (panel_x, panel_top, panel_right, panel_top + header_height),
        radius=6,
        fill=(237, 244, 250),
        outline=(157, 179, 200),
        width=2,
    )
    header_text = f"评审意见（共 {len(findings)} 条）"
    draw.text(
        (panel_x + 14, panel_top + (header_height - fonts["panel_header"].size) / 2 - 2),
        header_text,
        font=fonts["panel_header"],
        fill=(31, 41, 55),
    )
    legend_y = panel_top + header_height // 2
    draw_legend(draw, panel_right - 14, legend_y, fonts["legend"])

    cursor_y = panel_top + header_height + 10
    if not cards:
        draw.rounded_rectangle(
            (panel_x, cursor_y, panel_right, cursor_y + empty_box_height),
            radius=6,
            fill=(243, 246, 248),
            outline=(156, 163, 175),
            width=2,
        )
        empty_text = "本次截图范围内未发现可确认问题。"
        draw.text(
            (panel_x + 14, cursor_y + (empty_box_height - fonts["body"].size) / 2 - 3),
            empty_text,
            font=fonts["body"],
            fill=(75, 85, 99),
        )
        cursor_y += empty_box_height + 12
    for card in cards:
        cursor_y = draw_card(draw, panel_x, cursor_y, panel_width, card)
        cursor_y += card_gap

    if footnote_lines:
        box_height = (
            len(footnote_lines) * text_line_height(fonts["footnote"], 1.40) + 20
        )
        draw.rounded_rectangle(
            (panel_x, cursor_y, panel_right, cursor_y + box_height),
            radius=6,
            fill=(255, 251, 230),
            outline=(214, 196, 138),
            width=2,
        )
        draw_lines(
            draw,
            panel_x + 12,
            cursor_y + 10,
            footnote_lines,
            fonts["footnote"],
            (75, 85, 99),
            1.40,
        )

    return canvas


def markdown_cell(value: Any) -> str:
    return str(value).replace("|", r"\|").replace("\n", "<br>").strip()


def render_markdown(
    payload: dict[str, Any],
    findings: list[dict[str, Any]],
    source_image: Path,
    source_hash: str,
    image_size: tuple[int, int],
    output_png: Path,
    output_md: Path,
) -> str:
    title = str(payload.get("title") or "原理图局部快速审核").strip()
    subtitle = str(payload.get("subtitle") or "").strip()
    summary = str(payload.get("summary") or "").strip()
    footnote = str(payload.get("footnote") or "").strip()
    evidence = payload.get("evidence") or []
    if isinstance(evidence, str):
        evidence = [evidence]

    relative_image = os.path.relpath(
        output_png.resolve(), output_md.parent.resolve()
    ).replace("\\", "/")
    lines = [f"# {title}", ""]
    if subtitle:
        lines.extend([f"> {subtitle}", ""])
    lines.extend(
        [
            f"![快速审核标注图]({relative_image})",
            "",
            "## 评审摘要",
            "",
            summary or "本次仅对截图范围内原理图进行快速审核。",
            "",
            "## 审核依据",
            "",
        ]
    )
    if evidence:
        lines.extend(f"- {item}" for item in evidence)
    else:
        lines.append("- 用户提供的局部原理图截图与芯片数据手册/参考原理图")
    lines.extend(
        [
            "",
            "## 评审结果",
            "",
            "| 编号 | 级别 | 圈注位置（原图像素） | 问题 | 评审意见 | 依据 | 修改建议 |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for finding in findings:
        severity = SEVERITIES[finding["severity"]]["label"]
        x, y, width, height = finding["bbox"]
        row = [
            str(finding["number"]),
            severity,
            f"x={x}, y={y}, w={width}, h={height}",
            finding["title"],
            finding["comment"],
            finding["evidence"],
            finding["fix"],
        ]
        lines.append("| " + " | ".join(markdown_cell(cell) for cell in row) + " |")

    lines.extend(
        [
            "",
            "## 范围与限制",
            "",
            f"- 底图：`{source_image.name}`，{image_size[0]}×{image_size[1]}，SHA-256 `{source_hash}`。",
            "- 标注颜色：红色=高，橙色=中，蓝色=低。",
            "- 本结果为局部截图快速审核，仅覆盖截图中可见连接和已提供依据；不等同于整板 EDIF/PDF 全量覆盖审核。",
            "- 截图中不可辨认的型号、网络、引脚号及截图外电路需要补充清晰截图或完整网表后确认。",
        ]
    )
    if footnote:
        lines.extend(["", f"> 注：{footnote}"])
    lines.append("")
    return "\n".join(lines)


def ensure_output_available(path: Path, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(
            f"Output already exists: {path}. Use --overwrite after confirming the target."
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, help="Schematic screenshot image")
    parser.add_argument("--findings", required=True, help="Quick-review findings JSON")
    parser.add_argument("--output-png", required=True, help="Annotated PNG output")
    parser.add_argument("--output-md", help="Optional Markdown review output")
    parser.add_argument("--panel-width", type=int, help="Right comment panel width in pixels")
    parser.add_argument("--font", help="Chinese-capable regular font path")
    parser.add_argument("--font-bold", help="Chinese-capable bold font path")
    parser.add_argument("--title", help="Override report title")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing outputs")
    args = parser.parse_args(argv)

    image_path = Path(args.image).resolve()
    findings_path = Path(args.findings).resolve()
    output_png = Path(args.output_png).resolve()
    output_md = Path(args.output_md).resolve() if args.output_md else None
    try:
        if not image_path.exists():
            raise FileNotFoundError(f"Screenshot not found: {image_path}")
        if not findings_path.exists():
            raise FileNotFoundError(f"Findings JSON not found: {findings_path}")
        ensure_output_available(output_png, args.overwrite)
        if output_md:
            ensure_output_available(output_md, args.overwrite)

        payload = json.loads(findings_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Findings JSON root must be an object")
        image = load_image(image_path)
        findings = normalize_findings(payload, image.size)

        regular_font = find_font(args.font, FONT_CANDIDATES_REGULAR)
        bold_font = find_font(
            args.font_bold or args.font,
            FONT_CANDIDATES_BOLD,
        )
        canvas = render_annotated_image(
            image=image,
            payload=payload,
            findings=findings,
            regular_font=regular_font,
            bold_font=bold_font,
            panel_width=args.panel_width,
            title_override=args.title,
        )

        output_png.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(output_png, format="PNG", optimize=True)
        if output_md:
            source_hash = sha256_file(image_path)
            markdown = render_markdown(
                payload=payload,
                findings=findings,
                source_image=image_path,
                source_hash=source_hash,
                image_size=image.size,
                output_png=output_png,
                output_md=output_md,
            )
            output_md.parent.mkdir(parents=True, exist_ok=True)
            output_md.write_text(markdown, encoding="utf-8", newline="\n")
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    counts = {
        key: sum(1 for finding in findings if finding["severity"] == key)
        for key in ("high", "medium", "low")
    }
    print(f"Annotated PNG: {output_png}")
    if output_md:
        print(f"Review Markdown: {output_md}")
    print(
        f"Findings: {len(findings)} (高={counts['high']}, 中={counts['medium']}, 低={counts['low']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
