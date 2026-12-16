#!/usr/bin/env python3
"""Discover local PDF Datasheet candidates in project and datasheet library folders."""

from __future__ import annotations

import argparse
import csv
import os
import re
import string
import sys
from datetime import datetime
from pathlib import Path


DATASHEET_DIR_RE = re.compile(r"(?i)(datasheet|规格书)")
SKIP_DIRS = {
    "node_modules",
    ".git",
    ".svn",
    "$recycle.bin",
    "system volume information",
    "windows",
    "program files",
    "program files (x86)",
    "programdata",
}


def is_datasheet_dir(path: Path) -> bool:
    return bool(DATASHEET_DIR_RE.search(path.name))


def scan_pdfs(root: Path) -> list[Path]:
    if not root.exists():
        return []
    result: list[Path] = []
    for current, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
        for name in files:
            if name.lower().endswith(".pdf"):
                result.append(Path(current) / name)
    return sorted(result, key=lambda p: str(p).lower())


def discover_named_dirs(root: Path, max_depth: int = 2) -> list[Path]:
    if not root.exists():
        return []
    if is_datasheet_dir(root):
        return [root]
    found: list[Path] = []
    root_depth = len(root.parts)
    for current, dirs, _ in os.walk(root):
        current_path = Path(current)
        depth = len(current_path.parts) - root_depth
        kept: list[str] = []
        for name in dirs:
            child = current_path / name
            if name.lower() in SKIP_DIRS or name.startswith("."):
                continue
            if is_datasheet_dir(child):
                found.append(child)
            elif depth + 1 < max_depth:
                kept.append(name)
        dirs[:] = kept
    return sorted(set(found), key=lambda p: str(p).lower())


def default_roots(project: Path) -> list[Path]:
    roots: list[Path] = []
    if os.name == "nt":
        for letter in string.ascii_uppercase:
            drive = Path(f"{letter}:\\")
            if not drive.exists():
                continue
            try:
                for child in drive.iterdir():
                    if child.is_dir() and is_datasheet_dir(child):
                        roots.append(child)
            except OSError:
                continue
    else:
        for candidate in [Path.home(), project.parent]:
            for child in discover_named_dirs(candidate, max_depth=2):
                roots.append(child)
    return roots


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument(
        "--root",
        action="append",
        default=[],
        help="Additional local Datasheet library root; may be repeated",
    )
    parser.add_argument(
        "--terms",
        default="",
        help="Comma-separated filename fragments used to filter candidates",
    )
    parser.add_argument("--out", help="CSV output; default <project>/review/datasheet-local-candidates.csv")
    args = parser.parse_args(argv)

    project = Path(args.project).resolve()
    candidate_rows: list[dict[str, object]] = []
    seen: set[Path] = set()
    terms = [x.strip().lower() for x in args.terms.split(",") if x.strip()]

    def add_pdf(pdf: Path, priority: int, root: Path) -> None:
        resolved = pdf.resolve()
        if resolved in seen:
            return
        if terms and not any(term in pdf.name.lower() for term in terms):
            return
        seen.add(resolved)
        stat = pdf.stat()
        candidate_rows.append(
            {
                "priority": priority,
                "root": str(root.resolve()),
                "path": str(resolved),
                "filename": pdf.name,
                "size": stat.st_size,
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
            }
        )

    # Priority 1: current project directory.
    for pdf in scan_pdfs(project):
        add_pdf(pdf, 1, project)

    # Priority 2: project Datasheet and explicitly supplied or discovered libraries.
    roots: list[Path] = []
    project_datasheet = project / "Datasheet"
    if project_datasheet.exists():
        roots.append(project_datasheet)
    for raw in args.root:
        root = Path(raw).expanduser()
        roots.extend(discover_named_dirs(root, max_depth=3))
    if not args.root:
        roots.extend(default_roots(project))
    unique_roots = sorted({p.resolve() for p in roots if p.exists()}, key=lambda p: str(p).lower())
    for root in unique_roots:
        for pdf in scan_pdfs(root):
            add_pdf(pdf, 2, root)

    out_path = (
        Path(args.out).resolve()
        if args.out
        else project / "review" / "datasheet-local-candidates.csv"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["priority", "root", "path", "filename", "size", "modified"]
    with out_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(candidate_rows)
    print(f"Local Datasheet candidates: {len(candidate_rows)}")
    print(f"Output: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
