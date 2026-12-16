#!/usr/bin/env python3
"""Initialize and update resumable CL-Review-HW review state."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1
STAGES = [
    "power",
    "main_controller",
    "major_chips",
    "interface",
    "schematic_dfm",
    "whole_board",
]
STAGE_STATUSES = {"not_started", "pass", "deviation", "unverified", "not_applicable"}
GATE_NAMES = ["power", "main_controller", "major_chips"]
GATE_STATUSES = {"not_started", "blocked", "passed"}
SEQUENCING_STATUSES = {
    "not_evaluated",
    "not_applicable",
    "pass",
    "deviation",
    "unverified",
}
ISSUE_STATUSES = {"open", "pending", "closed"}
SEVERITIES = {"critical", "medium", "suggestion"}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def normalize_filename_part(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", value.strip())
    value = re.sub(r"\s+", "-", value)
    value = re.sub(r"-{2,}", "-", value)
    return value.strip(" .-") or "UNKNOWN"


def normalize_revision(value: str) -> str:
    value = re.sub(r"(?i)^\s*(?:rev(?:ision)?)[\s._-]*", "", value.strip())
    return normalize_filename_part(value)


def report_stem(schematic_name: str, revision: str, kind: str) -> str:
    if kind not in {"report", "incomplete"}:
        raise ValueError("kind must be 'report' or 'incomplete'")
    schematic = normalize_filename_part(schematic_name)
    rev = normalize_revision(revision)
    return f"{schematic}_{rev}_hw-review-{kind}"


def datasheet_index_template() -> str:
    return """# Datasheet Index

| RefDes | MPN | Manufacturer | Document | Revision/Date | Evidence Level | Acquisition | Source URL | SHA-256 | Match | Status |
|---|---|---|---|---|---|---|---|---|---|---|
"""


def assumptions_template() -> str:
    return """# CL-Review-HW 工程假设与用户覆盖记录

| 假设编号 | 对象 | 假设或覆盖内容 | 确认依据 | 影响范围 | 对结论的限制 |
|---|---|---|---|---|---|
"""


def write_assumptions_markdown(path: Path, assumptions: list[dict[str, Any]]) -> None:
    lines = [
        "# CL-Review-HW 工程假设与用户覆盖记录",
        "",
        "| 假设编号 | 对象 | 假设或覆盖内容 | 确认依据 | 影响范围 | 对结论的限制 |",
        "|---|---|---|---|---|---|",
    ]
    for item in assumptions:
        cells = [
            str(item.get("id", "")),
            str(item.get("object", "")),
            str(item.get("assumption", "")),
            str(item.get("confirmer", "")),
            str(item.get("impact", "")),
            str(item.get("limit", "")),
        ]
        lines.append("| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def default_state(
    project: Path, schematic_name: str, revision: str, scope: str
) -> dict[str, Any]:
    now = utc_now()
    schematic = normalize_filename_part(schematic_name)
    normalized_revision = normalize_revision(revision)
    return {
        "schema_version": SCHEMA_VERSION,
        "project": str(project.resolve()),
        "schematic": {
            "name": schematic,
            "revision": normalized_revision,
            "original_revision": revision,
        },
        "scope": scope,
        "created_at": now,
        "updated_at": now,
        "inputs": [],
        "stages": {
            stage: {"status": "not_started", "summary": "", "updated_at": now}
            for stage in STAGES
        },
        "sequencing": {
            "status": "not_evaluated",
            "summary": "",
            "updated_at": now,
        },
        "datasheet_gates": {
            gate: {"status": "not_started", "summary": "", "updated_at": now}
            for gate in GATE_NAMES
        },
        "issues": [],
        "assumptions": [],
        "artifacts": {
            "datasheet_index": "Datasheet/index.md",
            "review_state": "review/review-state.json",
            "assumptions": "review/review-assumptions.md",
            "sheet_index": "review/sheet-index.csv",
        },
        "report_names": {
            "report_markdown": f"{report_stem(schematic, normalized_revision, 'report')}.md",
            "report_pdf": f"{report_stem(schematic, normalized_revision, 'report')}.pdf",
            "incomplete_markdown": f"{report_stem(schematic, normalized_revision, 'incomplete')}.md",
            "incomplete_pdf": f"{report_stem(schematic, normalized_revision, 'incomplete')}.pdf",
        },
        "next_action": "完成输入检查并运行 EDIF 解析脚本，生成组件清单、网络拓扑和逐引脚覆盖矩阵。",
    }


def write_if_missing(path: Path, content: str) -> bool:
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    return True


def state_path(project: Path) -> Path:
    return project / "review" / "review-state.json"


def load_state(project: Path) -> dict[str, Any]:
    path = state_path(project)
    if not path.exists():
        raise FileNotFoundError(f"State file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(project: Path, state: dict[str, Any]) -> None:
    path = state_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = utc_now()
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    os.replace(tmp, path)


def require_value(value: str, allowed: set[str], label: str) -> str:
    value = value.strip().lower()
    if value not in allowed:
        raise ValueError(f"Invalid {label}: {value}. Allowed: {', '.join(sorted(allowed))}")
    return value


def cmd_init(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    project.mkdir(parents=True, exist_ok=True)
    (project / "Datasheet").mkdir(exist_ok=True)
    (project / "review").mkdir(exist_ok=True)
    write_if_missing(project / "Datasheet" / "index.md", datasheet_index_template())
    write_if_missing(
        project / "review" / "review-assumptions.md", assumptions_template()
    )
    write_if_missing(
        project / "review" / "sheet-index.csv",
        "sheet_no,title,revision,major_refdes,status,evidence\n",
    )
    path = state_path(project)
    if path.exists():
        print(f"State already exists; left unchanged: {path}")
        return 0
    state = default_state(
        project=project,
        schematic_name=args.schematic_name,
        revision=args.revision,
        scope=args.scope,
    )
    save_state(project, state)
    print(f"Initialized review workspace: {project}")
    print(f"State: {path}")
    print(f"Report base name: {report_stem(args.schematic_name, args.revision, 'report')}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    state = load_state(project)
    print(
        f"Review: {state['schematic']['name']} "
        f"{state['schematic']['revision']} | scope: {state['scope']}"
    )
    print("\nStages:")
    for stage in STAGES:
        item = state["stages"][stage]
        print(f"  {stage:16} {item['status']:14} {item.get('summary', '')}")
    print(f"\nSequencing: {state['sequencing']['status']} {state['sequencing'].get('summary', '')}")
    print("\nDatasheet gates:")
    for gate in GATE_NAMES:
        item = state["datasheet_gates"][gate]
        print(f"  {gate:16} {item['status']:10} {item.get('summary', '')}")
    print(f"\nIssues: {len(state.get('issues', []))}")
    print(f"Assumptions: {len(state.get('assumptions', []))}")
    print(f"Next action: {state.get('next_action', '')}")
    print("Report names:")
    for key, value in state.get("report_names", {}).items():
        print(f"  {key}: {value}")
    return 0


def cmd_add_input(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    state = load_state(project)
    path = Path(args.path).resolve()
    if not path.exists():
        raise FileNotFoundError(path)
    entry = {
        "type": args.type,
        "path": str(path),
        "size": path.stat().st_size,
        "sha256": sha256_file(path),
        "details": args.details,
        "added_at": utc_now(),
    }
    state["inputs"] = [
        item for item in state.get("inputs", []) if item.get("path") != str(path)
    ]
    state["inputs"].append(entry)
    save_state(project, state)
    print(f"Recorded input: {path}")
    return 0


def cmd_set_stage(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    state = load_state(project)
    stage = args.stage
    if stage not in STAGES:
        raise ValueError(f"Unknown stage: {stage}")
    status = require_value(args.status, STAGE_STATUSES, "stage status")
    state["stages"][stage] = {
        "status": status,
        "summary": args.summary,
        "updated_at": utc_now(),
    }
    save_state(project, state)
    print(f"Updated stage {stage}: {status}")
    return 0


def cmd_set_gate(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    state = load_state(project)
    gate = args.gate
    if gate not in GATE_NAMES:
        raise ValueError(f"Unknown gate: {gate}")
    status = require_value(args.status, GATE_STATUSES, "gate status")
    state["datasheet_gates"][gate] = {
        "status": status,
        "summary": args.summary,
        "updated_at": utc_now(),
    }
    save_state(project, state)
    print(f"Updated gate {gate}: {status}")
    return 0


def cmd_set_sequencing(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    state = load_state(project)
    status = require_value(args.status, SEQUENCING_STATUSES, "sequencing status")
    state["sequencing"] = {
        "status": status,
        "summary": args.summary,
        "updated_at": utc_now(),
    }
    save_state(project, state)
    print(f"Updated sequencing: {status}")
    return 0


def cmd_add_issue(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    state = load_state(project)
    severity = require_value(args.severity, SEVERITIES, "severity")
    issue_status = require_value(args.status, ISSUE_STATUSES, "issue status")
    issue = {
        "id": args.id,
        "stage": args.stage,
        "severity": severity,
        "summary": args.summary,
        "fix": args.fix,
        "status": issue_status,
        "updated_at": utc_now(),
    }
    state["issues"] = [item for item in state.get("issues", []) if item.get("id") != args.id]
    state["issues"].append(issue)
    save_state(project, state)
    print(f"Recorded issue {args.id}")
    return 0


def cmd_add_assumption(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    state = load_state(project)
    assumption = {
        "id": args.id,
        "object": args.object,
        "assumption": args.assumption,
        "confirmer": args.confirmer,
        "impact": args.impact,
        "limit": args.limit,
        "added_at": utc_now(),
    }
    state["assumptions"] = [
        item for item in state.get("assumptions", []) if item.get("id") != args.id
    ]
    state["assumptions"].append(assumption)
    save_state(project, state)
    assumptions_file = project / "review" / "review-assumptions.md"
    assumptions_file.parent.mkdir(parents=True, exist_ok=True)
    write_assumptions_markdown(assumptions_file, state.get("assumptions", []))
    print(f"Recorded assumption {args.id}")
    return 0


def cmd_set_next(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    state = load_state(project)
    state["next_action"] = args.text
    save_state(project, state)
    print("Updated next action")
    return 0


def cmd_prepare_report(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    state = load_state(project)
    kind = args.kind
    stem = report_stem(
        state["schematic"]["name"], state["schematic"]["revision"], kind
    )
    md_path = project / f"{stem}.md"
    pdf_path = project / f"{stem}.pdf"
    state.setdefault("report_names", {})[f"{kind}_markdown"] = md_path.name
    state["report_names"][f"{kind}_pdf"] = pdf_path.name
    save_state(project, state)
    print(md_path)
    print(pdf_path)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="Create mandatory directories and review state")
    p.add_argument("--project", required=True)
    p.add_argument("--schematic-name", required=True)
    p.add_argument("--revision", required=True)
    p.add_argument("--scope", default="full")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("show", help="Show current review state")
    p.add_argument("--project", required=True)
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("add-input", help="Record an input file and SHA-256")
    p.add_argument("--project", required=True)
    p.add_argument("--type", required=True)
    p.add_argument("--path", required=True)
    p.add_argument("--details", default="")
    p.set_defaults(func=cmd_add_input)

    p = sub.add_parser("set-stage", help="Set a review stage status")
    p.add_argument("--project", required=True)
    p.add_argument("--stage", required=True, choices=STAGES)
    p.add_argument("--status", required=True, choices=sorted(STAGE_STATUSES))
    p.add_argument("--summary", required=True)
    p.set_defaults(func=cmd_set_stage)

    p = sub.add_parser("set-gate", help="Set a Datasheet gate status")
    p.add_argument("--project", required=True)
    p.add_argument("--gate", required=True, choices=GATE_NAMES)
    p.add_argument("--status", required=True, choices=sorted(GATE_STATUSES))
    p.add_argument("--summary", required=True)
    p.set_defaults(func=cmd_set_gate)

    p = sub.add_parser("set-sequencing", help="Set optional power sequencing result")
    p.add_argument("--project", required=True)
    p.add_argument("--status", required=True, choices=sorted(SEQUENCING_STATUSES))
    p.add_argument("--summary", required=True)
    p.set_defaults(func=cmd_set_sequencing)

    p = sub.add_parser("add-issue", help="Add or update an issue record")
    p.add_argument("--project", required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--severity", required=True, choices=sorted(SEVERITIES))
    p.add_argument("--summary", required=True)
    p.add_argument("--fix", required=True)
    p.add_argument("--status", default="open", choices=sorted(ISSUE_STATUSES))
    p.set_defaults(func=cmd_add_issue)

    p = sub.add_parser("add-assumption", help="Add or update an assumption record")
    p.add_argument("--project", required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--object", required=True)
    p.add_argument("--assumption", required=True)
    p.add_argument("--confirmer", required=True)
    p.add_argument("--impact", required=True)
    p.add_argument("--limit", default="")
    p.set_defaults(func=cmd_add_assumption)

    p = sub.add_parser("set-next", help="Set the next resumable action")
    p.add_argument("--project", required=True)
    p.add_argument("--text", required=True)
    p.set_defaults(func=cmd_set_next)

    p = sub.add_parser("prepare-report", help="Return the deterministic report paths")
    p.add_argument("--project", required=True)
    p.add_argument("--kind", choices=["report", "incomplete"], default="report")
    p.set_defaults(func=cmd_prepare_report)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
