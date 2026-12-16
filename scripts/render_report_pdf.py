#!/usr/bin/env python3
"""Render a CL-Review-HW Markdown report to PDF with the shared report stylesheet."""

from __future__ import annotations

import argparse
import base64
import html
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def inline_markdown(text: str) -> str:
    escaped = html.escape(text, quote=False)
    escaped = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: f'<a href="{html.escape(m.group(2), quote=True)}">{m.group(1)}</a>',
        escaped,
    )
    escaped = re.sub(r"`([^`]+)`", lambda m: f"<code>{m.group(1)}</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", lambda m: f"<strong>{m.group(1)}</strong>", escaped)
    return escaped


def split_table_row(line: str) -> list[str]:
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|"):
        text = text[:-1]
    return [cell.strip() for cell in text.split("|")]


def is_separator_row(cells: list[str]) -> bool:
    nonempty = [cell.replace(" ", "") for cell in cells if cell.strip()]
    return bool(nonempty) and all(re.fullmatch(r":?-{3,}:?", cell) for cell in nonempty)


def table_cell_html(raw: str) -> str:
    value = raw.strip()
    if value == "严重":
        return '<span class="badge severe">严重</span>'
    if value == "中等":
        return '<span class="badge medium">中等</span>'
    if value == "建议":
        return '<span class="badge suggestion">建议</span>'
    return inline_markdown(raw)


def standalone_image_html(line: str, base_dir: Path | None) -> str | None:
    match = re.match(r"^\s*!\[([^\]]*)\]\(([^)]+)\)\s*$", line)
    if not match:
        return None
    alt = match.group(1).strip()
    source = match.group(2).strip()
    if source.startswith("<") and source.endswith(">"):
        source = source[1:-1].strip()

    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", source):
        alt_attr = html.escape(alt, quote=True)
        src_attr = html.escape(source, quote=True)
        caption = f"<figcaption>{html.escape(alt)}</figcaption>" if alt else ""
        return (
            f'<figure class="report-figure"><img src="{src_attr}" alt="{alt_attr}">'
            f"{caption}</figure>"
        )

    source_path = Path(source).expanduser()
    if not source_path.is_absolute():
        source_path = (base_dir or Path.cwd()) / source_path
    source_path = source_path.resolve()
    if not source_path.exists():
        return (
            '<p class="missing-figure">'
            f"[图像未找到：{html.escape(source)}]"
            "</p>"
        )

    mime, _ = mimetypes.guess_type(source_path.name)
    if mime not in {
        "image/png",
        "image/jpeg",
        "image/svg+xml",
        "image/gif",
        "image/webp",
    }:
        mime = "image/png"
    encoded = base64.b64encode(source_path.read_bytes()).decode("ascii")
    alt_attr = html.escape(alt, quote=True)
    data_uri = f"data:{mime};base64,{encoded}"
    caption = f"<figcaption>{html.escape(alt)}</figcaption>" if alt else ""
    return (
        f'<figure class="report-figure"><img src="{html.escape(data_uri, quote=True)}" '
        f'alt="{alt_attr}">{caption}</figure>'
    )


def markdown_to_html(markdown: str, base_dir: Path | None = None) -> str:
    lines = markdown.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        if line.startswith("```"):
            i += 1
            code_lines: list[str] = []
            while i < len(lines) and not lines[i].startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < len(lines):
                i += 1
            out.append("<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre>")
            continue

        image_block = standalone_image_html(line, base_dir)
        if image_block is not None:
            out.append(image_block)
            i += 1
            continue

        if line.strip().startswith("|"):
            block: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                block.append(lines[i])
                i += 1
            rows = [split_table_row(item) for item in block]
            if len(rows) >= 2 and is_separator_row(rows[1]):
                header = rows[0]
                body = rows[2:]
            else:
                header = rows[0]
                body = rows[1:]
            out.append('<div class="table-wrap"><table><thead><tr>')
            out.extend(f"<th>{inline_markdown(cell)}</th>" for cell in header)
            out.append("</tr></thead><tbody>")
            for row in body:
                out.append("<tr>")
                out.extend(f"<td>{table_cell_html(cell)}</td>" for cell in row)
                out.append("</tr>")
            out.append("</tbody></table></div>")
            continue

        heading = re.match(r"^(#{1,4})\s+(.*)$", line)
        if heading:
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline_markdown(heading.group(2))}</h{level}>")
            i += 1
            continue

        if line.lstrip().startswith("> "):
            quote_lines: list[str] = []
            while i < len(lines) and lines[i].lstrip().startswith("> "):
                quote_lines.append(lines[i].lstrip()[2:])
                i += 1
            out.append("<blockquote>" + "<br>".join(inline_markdown(x) for x in quote_lines) + "</blockquote>")
            continue

        if re.match(r"^\s*(?:[-*]|\d+\.)\s+", line):
            ordered = bool(re.match(r"^\s*\d+\.\s+", line))
            tag = "ol" if ordered else "ul"
            items: list[list[Any]] = []
            while i < len(lines) and re.match(r"^\s*(?:[-*]|\d+\.)\s+", lines[i]):
                match = re.match(r"^(\s*)(?:[-*]|\d+\.)\s+(.*)$", lines[i])
                assert match
                indent = len(match.group(1).replace("\t", "    "))
                content = match.group(2)
                if indent == 0:
                    items.append([content, []])
                elif items:
                    items[-1][1].append(content)
                else:
                    items.append([content, []])
                i += 1
            out.append(f"<{tag}>")
            for content, nested in items:
                out.append("<li>" + inline_markdown(content))
                if nested:
                    out.append(
                        f'<{tag} class="nested">'
                        + "".join("<li>" + inline_markdown(x) + "</li>" for x in nested)
                        + f"</{tag}>"
                    )
                out.append("</li>")
            out.append(f"</{tag}>")
            continue

        paragraph: list[str] = []
        while (
            i < len(lines)
            and lines[i].strip()
            and not lines[i].startswith("#")
            and not lines[i].strip().startswith("|")
            and not lines[i].lstrip().startswith("> ")
            and not lines[i].startswith("```")
            and not re.match(r"^\s*(?:[-*]|\d+\.)\s+", lines[i])
        ):
            paragraph.append(lines[i].strip())
            i += 1
        out.append("<p>" + inline_markdown(" ".join(paragraph)) + "</p>")
    return "\n".join(out)


def find_browser() -> str:
    configured = os.environ.get("CL_REVIEW_BROWSER")
    candidates: list[str] = []
    if configured:
        candidates.append(configured)
    candidates.extend(
        [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ]
    )
    for command in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
        found = shutil.which(command)
        if found:
            candidates.append(found)
    for candidate in candidates:
        if Path(candidate).exists() or shutil.which(candidate):
            return candidate
    raise RuntimeError(
        "No Chromium-based browser found. Set CL_REVIEW_BROWSER to Chrome/Edge/Chromium."
    )


def validate_pdf(pdf_path: Path, expected_marker: str | None = None) -> None:
    data = pdf_path.read_bytes()
    if not data.startswith(b"%PDF-"):
        raise RuntimeError(f"Output is not a PDF: {pdf_path}")
    pdfinfo = shutil.which("pdfinfo")
    pdftotext = shutil.which("pdftotext")
    if pdfinfo:
        result = subprocess.run(
            [pdfinfo, str(pdf_path)],
            check=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        pages = next(
            (line.split(":", 1)[1].strip() for line in result.stdout.splitlines() if line.startswith("Pages:")),
            "?",
        )
        print(f"Validated PDF: {pdf_path} | pages={pages}")
    else:
        print(f"Validated PDF header only: {pdf_path}")
    if pdftotext:
        result = subprocess.run(
            [pdftotext, "-layout", str(pdf_path), "-"],
            check=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        if not result.stdout.strip():
            raise RuntimeError("PDF has no extractable text layer")
        if expected_marker and expected_marker not in result.stdout:
            raise RuntimeError(f"PDF text does not contain expected marker: {expected_marker}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Markdown report")
    parser.add_argument("--output", help="PDF output; default replaces .md with .pdf")
    parser.add_argument("--title", help="HTML/PDF document title")
    parser.add_argument("--css", help="Custom stylesheet; default assets/report-style.css")
    parser.add_argument("--overwrite", action="store_true", help="Allow replacing an existing PDF")
    args = parser.parse_args(argv)

    input_path = Path(args.input).resolve()
    if not input_path.exists():
        print(f"ERROR: Markdown not found: {input_path}", file=sys.stderr)
        return 2
    output_path = Path(args.output).resolve() if args.output else input_path.with_suffix(".pdf")
    if output_path.exists() and not args.overwrite:
        print(
            f"ERROR: Output already exists: {output_path}. Use --overwrite after confirming the target.",
            file=sys.stderr,
        )
        return 2

    skill_root = Path(__file__).resolve().parent.parent
    css_path = Path(args.css).resolve() if args.css else skill_root / "assets" / "report-style.css"
    if not css_path.exists():
        print(f"ERROR: Stylesheet not found: {css_path}", file=sys.stderr)
        return 2

    markdown = input_path.read_text(encoding="utf-8")
    body = markdown_to_html(markdown, base_dir=input_path.parent)
    title_match = re.search(r"(?m)^#\s+(.+)$", markdown)
    title = args.title or (title_match.group(1).strip() if title_match else input_path.stem)
    css = css_path.read_text(encoding="utf-8")
    document = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        f"<title>{html.escape(title)}</title><style>{css}</style></head>"
        f"<body>{body}</body></html>"
    )
    browser = find_browser()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cl_review_pdf_") as temp_dir:
        temp_path = Path(temp_dir)
        html_path = temp_path / "report.html"
        html_path.write_text(document, encoding="utf-8", newline="\n")
        profile = temp_path / "browser-profile"
        command = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            f"--user-data-dir={profile}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={output_path}",
            html_path.as_uri(),
        ]
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
    validate_pdf(output_path, expected_marker=title)
    print(f"PDF: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
