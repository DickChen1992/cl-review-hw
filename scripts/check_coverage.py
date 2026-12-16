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


def markdown_table_data_rows(path: Path) -> int:
    if not path.exists():
        return 0
    count = 0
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
            count += 1
    return count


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

    nonideal_refs: list[str] = []
    for ref, inv in inv_by_ref.items():
        ideal = inv.get("is_ideal_passive", "").lower() == "true"
        non_electrical = inv.get("is_non_electrical", "").lower() == "true"
        row = cov_by_ref.get(ref)
        if not row:
            continue
        if ideal:
            if row.get("stage") not in {"excluded_ideal_passive", "excluded"}:
                warnings.append(f"Ideal passive {ref} has unexpected stage: {row.get('stage', '')}")
            continue
        if non_electrical:
            if row.get("stage") != "excluded_non_electrical":
                warnings.append(
                    f"Non-electrical object {ref} has unexpected stage: {row.get('stage', '')}"
                )
            continue
        nonideal_refs.append(ref)
        if not row.get("stage", "").strip():
            message = f"Non-ideal RefDes has no review stage: {ref}"
            (errors if args.require_complete else warnings).append(message)
        if row.get("status", "").strip() not in FINAL_ITEM_STATUSES:
            message = f"Non-ideal RefDes has no final status: {ref}"
            (errors if args.require_complete else warnings).append(message)
        if is_schema_gap(row.get("status", ""), row.get("evidence", "")):
            message = f"RefDes {ref} has status {row['status']} without evidence"
            (errors if args.require_complete else warnings).append(message)

    pins_by_ref: Counter[str] = Counter()
    for row in pins:
        ref = row.get("refdes", "")
        pins_by_ref[ref] += 1
        if (
            row.get("is_ideal_passive", "").lower() == "true"
            or row.get("is_non_electrical", "").lower() == "true"
        ):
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

    datasheet_index = project / "Datasheet" / "index.md"
    ds_rows = markdown_table_data_rows(datasheet_index)
    if not datasheet_index.exists():
        errors.append("Mandatory Datasheet/index.md is missing")
    elif nonideal_refs and ds_rows == 0:
        message = "Datasheet/index.md has no recorded reference matches"
        (errors if args.require_complete else warnings).append(message)

    if not sheet_index:
        message = "sheet-index.csv has no sheet rows"
        (errors if args.require_complete else warnings).append(message)

    assumptions_file = review_dir / "review-assumptions.md"
    if not assumptions_file.exists():
        errors.append("Mandatory review/review-assumptions.md is missing")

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
        row.get("stage", "") for row in coverage if row.get("is_ideal_passive") != "true"
    )
    status_counts = Counter(row.get("status", "") for row in coverage)
    pin_status_counts = Counter(row.get("status", "") for row in pins)
    report_path = review_dir / "coverage-report.md"
    lines = [
        "# CL-Review-HW Coverage Report",
        "",
        f"- Mode: {'final' if args.require_complete else 'draft'}",
        f"- Components: {len(inventory)}",
        f"- Ideal passives excluded: {sum(1 for x in inventory if x.get('is_ideal_passive') == 'true')}",
        f"- Non-ideal RefDes: {len(nonideal_refs)}",
        f"- Pin rows: {len(pins)}",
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
