#!/usr/bin/env python3
"""Validate RefDes, pin, stage, Datasheet index, and resumable-state coverage."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any


STAGES = [
    "power",
    "main_controller",
    "major_chips",
    "interface",
    "schematic_dfm",
    "whole_board",
]
FINAL_STAGE_STATUSES = {"pass", "deviation", "unverified", "not_applicable"}
FINAL_ITEM_STATUSES = {"pass", "deviation", "unverified", "not_applicable"}
DATA_REQUIRED = {"pass", "deviation", "unverified"}


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def markdown_table_rows(path: Path) -> list[list[str]]:
    if not path.exists():
        return []
    rows: list[list[str]] = []
    table_phase = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            table_phase = 0
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if cells and all(set(cell) <= {"-", ":"} for cell in cells if cell):
            if table_phase == 1:
                table_phase = 2
            continue
        if table_phase == 0:
            table_phase = 1
        elif table_phase == 2:
            rows.append(cells)
    return rows


def markdown_table_data_rows(path: Path) -> int:
    return len(markdown_table_rows(path))


def indexed_datasheet_refs(path: Path) -> set[str]:
    refs: set[str] = set()
    for cells in markdown_table_rows(path):
        if not cells:
            continue
        ref = cells[0].strip()
        if not ref or ref.lower() in {"refdes", "-"}:
            continue
        if len(cells) >= 4:
            document = cells[3].strip()
            if not document or document.lower() in {"n/a", "na", "none", "-", "—"}:
                continue
        if len(cells) >= 11 and cells[10].strip().lower() in {
            "missing",
            "invalid",
            "unmatched",
            "缺失",
            "无效",
        }:
            continue
        refs.add(ref)
    return refs


def has_recorded_datasheet(
    coverage_row: dict[str, str], indexed_refs: set[str]
) -> bool:
    value = coverage_row.get("datasheet", "").strip()
    if value and value.lower() not in {"n/a", "na", "none", "-", "—"}:
        return True
    return coverage_row.get("refdes", "").strip() in indexed_refs


def is_schema_gap(status: str, evidence: str) -> bool:
    return status in DATA_REQUIRED and not evidence.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument(
        "--require-complete",
        action="store_true",
        help="Fail unless the review artifacts are complete enough for a final report",
    )
    args = parser.parse_args(argv)
    project = Path(args.project).resolve()
    review_dir = project / "review"
    errors: list[str] = []
    warnings: list[str] = []

    try:
        state = json.loads((review_dir / "review-state.json").read_text(encoding="utf-8"))
        inventory = read_csv(review_dir / "component-inventory.csv")
        coverage = read_csv(review_dir / "refdes-coverage.csv")
        pins = read_csv(review_dir / "pin-verification.csv")
        sheet_index = read_csv(review_dir / "sheet-index.csv")
    except Exception as exc:
        print(f"ERROR: Required review artifact missing or unreadable: {exc}", file=sys.stderr)
        return 2

    inv_by_ref = {row["refdes"]: row for row in inventory}
    cov_by_ref: dict[str, dict[str, str]] = {}
    for row in coverage:
        ref = row["refdes"]
        if ref in cov_by_ref:
            errors.append(f"Duplicate RefDes in refdes-coverage.csv: {ref}")
        cov_by_ref[ref] = row

    because_missing = sorted(set(inv_by_ref) - set(cov_by_ref))
    extra = sorted(set(cov_by_ref) - set(inv_by_ref))
    if because_missing:
        errors.append(f"RefDes missing from coverage matrix: {', '.join(because_missing)}")
    if extra:
        errors.append(f"RefDes not present in inventory: {', '.join(extra)}")

    datasheet_index = project / "Datasheet" / "index.md"
    datasheet_refs = indexed_datasheet_refs(datasheet_index)

    reviewed_refs: list[str] = []
    ideal_fallback_refs: set[str] = set()
    datasheet_backed_refs: set[str] = set()
    for ref, inv in inv_by_ref.items():
        ideal = inv.get("is_ideal_passive", "").lower() == "true"
        non_electrical = inv.get("is_non_electrical", "").lower() == "true"
        row = cov_by_ref.get(ref)
        if not row:
            continue
        if non_electrical:
            if row.get("stage") != "excluded_non_electrical":
                warnings.append(
                    f"Non-electrical object {ref} has unexpected stage: {row.get('stage', '')}"
                )
            continue
        has_datasheet = has_recorded_datasheet(row, datasheet_refs)
        forced_review = row.get("stage", "").strip() in STAGES
        ideal_fallback = ideal and not has_datasheet and not forced_review
        if ideal_fallback:
            ideal_fallback_refs.add(ref)
            if row.get("stage") not in {"excluded_ideal_passive", "excluded"}:
                warnings.append(
                    f"Ideal passive {ref} has unexpected stage: {row.get('stage', '')}"
                )
            continue
        reviewed_refs.append(ref)
        if has_datasheet:
            datasheet_backed_refs.add(ref)
            if row.get("stage") in {"excluded_ideal_passive", "excluded"}:
                message = (
                    f"Ideal passive {ref} has a recorded Datasheet but is still excluded "
                    "from datasheet-based review"
                )
                (errors if args.require_complete else warnings).append(message)
        if not row.get("stage", "").strip():
            message = f"Reviewed RefDes has no review stage: {ref}"
            (errors if args.require_complete else warnings).append(message)
        if row.get("status", "").strip() not in FINAL_ITEM_STATUSES:
            message = f"Reviewed RefDes has no final status: {ref}"
            (errors if args.require_complete else warnings).append(message)
        if is_schema_gap(row.get("status", ""), row.get("evidence", "")):
            message = f"RefDes {ref} has status {row['status']} without evidence"
            (errors if args.require_complete else warnings).append(message)

    reviewed_ref_set = set(reviewed_refs)
    pins_by_ref: Counter[str] = Counter()
    for row in pins:
        ref = row.get("refdes", "")
        pins_by_ref[ref] += 1
        if ref not in reviewed_ref_set:
            continue
        status = row.get("status", "").strip()
        evidence = row.get("evidence", "").strip()
        label = f"{ref}.{row.get('pin', '')}"
        if status not in FINAL_ITEM_STATUSES:
            message = f"Pin has no final verification status: {label}"
            (errors if args.require_complete else warnings).append(message)
        if is_schema_gap(status, evidence):
            message = f"Pin status {status} has no evidence: {label}"
            (errors if args.require_complete else warnings).append(message)

    for ref in inv_by_ref:
        if pins_by_ref[ref] == 0:
            if inv_by_ref[ref].get("is_non_electrical", "").lower() != "true":
                errors.append(f"RefDes has no rows in pin-verification.csv: {ref}")

    ds_rows = markdown_table_data_rows(datasheet_index)
    if not datasheet_index.exists():
        errors.append("Mandatory Datasheet/index.md is missing")
    elif ds_rows == 0:
        warnings.append(
            "Datasheet/index.md has no recorded datasheets; confirm all datasheet-dependent "
            "devices were resolved through stage gates"
        )

    if not sheet_index:
        message = "sheet-index.csv has no sheet rows"
        (errors if args.require_complete else warnings).append(message)

    assumptions_file = review_dir / "review-assumptions.md"
    if not assumptions_file.exists():
        errors.append("Mandatory review/review-assumptions.md is missing")
    high_speed_file = review_dir / "high-speed-layout.md"
    if not high_speed_file.exists():
        errors.append("Mandatory review/high-speed-layout.md is missing")
    test_requirements_file = review_dir / "test-requirements.md"
    if not test_requirements_file.exists():
        errors.append("Mandatory review/test-requirements.md is missing")
    major_interface_file = review_dir / "major-chip-interfaces.md"
    major_interface_rows = (
        [
            row
            for row in markdown_table_rows(major_interface_file)
            if row and row[0].strip()
        ]
        if major_interface_file.exists()
        else []
    )
    if not major_interface_file.exists():
        errors.append("Mandatory review/major-chip-interfaces.md is missing")
    elif args.require_complete and not major_interface_rows:
        major_interface_text = major_interface_file.read_text(
            encoding="utf-8", errors="replace"
        )
        if "未识别到主要芯片通信接口" not in major_interface_text:
            errors.append(
                "review/major-chip-interfaces.md has no interface rows and no "
                "'未识别到主要芯片通信接口' justification"
            )

    system_diagram_file = review_dir / "system-block-diagram.drawio"
    system_diagram_png = review_dir / "system-block-diagram.drawio.png"
    diagram_artifacts_present = system_diagram_file.exists() or system_diagram_png.exists()
    if system_diagram_file.exists():
        diagram_text = system_diagram_file.read_text(
            encoding="utf-8", errors="replace"
        )
        if "<mxfile" not in diagram_text and "<mxGraphModel" not in diagram_text:
            errors.append(
                "review/system-block-diagram.drawio is not valid draw.io XML"
            )
    if system_diagram_png.exists():
        if system_diagram_png.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
            errors.append(
                "review/system-block-diagram.drawio.png is not a valid PNG file"
            )
    if args.require_complete and diagram_artifacts_present:
        if not system_diagram_file.exists():
            errors.append(
                "Optional system block diagram is incomplete: "
                "review/system-block-diagram.drawio is missing"
            )
        if not system_diagram_png.exists():
            errors.append(
                "Optional system block diagram is incomplete: "
                "review/system-block-diagram.drawio.png is missing"
            )

    if args.require_complete and high_speed_file.exists():
        high_speed_text = high_speed_file.read_text(encoding="utf-8", errors="replace")
        high_speed_rows = [
            row
            for row in markdown_table_rows(high_speed_file)
            if row and row[0].strip()
        ]
        if not high_speed_rows and "未识别到高速接口" not in high_speed_text:
            errors.append(
                "review/high-speed-layout.md has no interface rows and no "
                "'未识别到高速接口' justification"
            )

    if args.require_complete and test_requirements_file.exists():
        test_rows = markdown_table_rows(test_requirements_file)
        if not test_rows:
            errors.append("review/test-requirements.md has no test categories")
        for row in test_rows:
            category = row[0].strip() if row else ""
            selection = row[1].strip() if len(row) > 1 else ""
            if category and selection not in {"纳入", "不纳入", "不适用"}:
                errors.append(
                    f"Test requirement category '{category}' is unresolved or invalid "
                    f"in review/test-requirements.md"
                )

    if args.require_complete:
        for stage in STAGES:
            item = state.get("stages", {}).get(stage, {})
            if item.get("status") not in FINAL_STAGE_STATUSES:
                errors.append(f"Stage {stage} is not complete: {item.get('status', 'missing')}")
            if not str(item.get("summary", "")).strip():
                errors.append(f"Stage {stage} has no summary")
        for gate, item in state.get("datasheet_gates", {}).items():
            if item.get("status") != "passed":
                errors.append(f"Datasheet gate {gate} is not passed")
        sequencing = state.get("sequencing", {}).get("status")
        if sequencing == "not_evaluated":
            errors.append("Optional power sequencing check was not evaluated")
        for issue in state.get("issues", []):
            if not issue.get("summary") or not issue.get("fix"):
                errors.append(f"Issue {issue.get('id', '?')} lacks summary or fix")

    by_stage = Counter(
        row.get("stage", "") for row in coverage if row.get("refdes") in reviewed_ref_set
    )
    status_counts = Counter(row.get("status", "") for row in coverage)
    pin_status_counts = Counter(row.get("status", "") for row in pins)
    datasheet_checked_passives = sum(
        1
        for ref in datasheet_backed_refs
        if inv_by_ref.get(ref, {}).get("is_ideal_passive", "").lower() == "true"
    )
    report_path = review_dir / "coverage-report.md"
    lines = [
        "# CL-Review-HW Coverage Report",
        "",
        f"- Mode: {'final' if args.require_complete else 'draft'}",
        f"- Components: {len(inventory)}",
        f"- Ideal passives using fallback: {len(ideal_fallback_refs)}",
        f"- Ideal passives reviewed with Datasheet: {datasheet_checked_passives}",
        f"- Reviewed RefDes: {len(reviewed_refs)}",
        f"- Pin rows: {len(pins)}",
        f"- Major-chip interface rows: {len(major_interface_rows)}",
        f"- System block diagram source: "
        f"{'present' if system_diagram_file.exists() else ('missing (optional diagram incomplete)' if diagram_artifacts_present else 'not generated (optional)')}",
        f"- System block diagram PNG: "
        f"{'present' if system_diagram_png.exists() else ('missing (optional diagram incomplete)' if diagram_artifacts_present else 'not generated (optional)')}",
        f"- Datasheet index data rows: {ds_rows}",
        f"- Sheet index rows: {len(sheet_index)}",
        f"- Errors: {len(errors)}",
        f"- Warnings: {len(warnings)}",
        "",
        "## Non-Ideal RefDes by Stage",
        "",
        "| Stage | Count |",
        "|---|---:|",
    ]
    for stage, count in sorted(by_stage.items()):
        lines.append(f"| {stage or '(unassigned)'} | {count} |")
    lines.extend(
        [
            "",
            "## RefDes Status Counts",
            "",
            "| Status | Count |",
            "|---|---:|",
        ]
    )
    for status, count in sorted(status_counts.items()):
        lines.append(f"| {status or '(blank)'} | {count} |")
    lines.extend(["", "## Pin Status Counts", "", "| Status | Count |", "|---|---:|"])
    for status, count in sorted(pin_status_counts.items()):
        lines.append(f"| {status or '(blank)'} | {count} |")
    lines.extend(["", "## Errors", ""])
    lines.extend([f"- {item}" for item in errors] or ["- None"])
    lines.extend(["", "## Warnings", ""])
    lines.extend([f"- {item}" for item in warnings] or ["- None"])
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    print(f"Coverage report: {report_path}")
    print(f"Errors: {len(errors)}; warnings: {len(warnings)}")
    for item in errors:
        print(f"ERROR: {item}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
