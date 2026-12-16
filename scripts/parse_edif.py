#!/usr/bin/env python3
"""Parse an EDIF 2.0 schematic netlist into reviewable inventory and topology artifacts."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable


def tokenize_edif(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        if ch == "(":
            tokens.append(("LPAREN", "("))
            i += 1
            continue
        if ch == ")":
            tokens.append(("RPAREN", ")"))
            i += 1
            continue
        if ch == '"':
            i += 1
            buf: list[str] = []
            while i < n:
                ch = text[i]
                if ch == "\\" and i + 1 < n:
                    buf.append(text[i + 1])
                    i += 2
                    continue
                if ch == '"':
                    i += 1
                    break
                buf.append(ch)
                i += 1
            else:
                raise ValueError("Unterminated EDIF string literal")
            tokens.append(("VALUE", "".join(buf)))
            continue
        start = i
        while i < n and (not text[i].isspace()) and text[i] not in "()":
            i += 1
        tokens.append(("VALUE", text[start:i]))
    return tokens


def parse_sexpr(text: str) -> list[Any]:
    tokens = tokenize_edif(text)
    if not tokens:
        raise ValueError("Empty EDIF file")

    def parse_one(index: int) -> tuple[Any, int]:
        if index >= len(tokens):
            raise ValueError("Unexpected end of EDIF")
        kind, token = tokens[index]
        if kind == "RPAREN":
            raise ValueError("Unexpected closing parenthesis")
        if kind != "LPAREN":
            return token, index + 1
        items: list[Any] = []
        index += 1
        while index < len(tokens):
            if tokens[index][0] == "RPAREN":
                return items, index + 1
            item, index = parse_one(index)
            items.append(item)
        raise ValueError("Unbalanced EDIF parentheses")

    tree, next_index = parse_one(0)
    if next_index != len(tokens):
        raise ValueError(f"Trailing tokens after EDIF document: {len(tokens) - next_index}")
    if not isinstance(tree, list) or not tree or tree[0] != "edif":
        raise ValueError("Not an EDIF document")
    return tree


def iter_nodes(node: Any) -> Iterable[list[Any]]:
    if isinstance(node, list):
        if node and isinstance(node[0], str):
            yield node
        for child in node:
            if isinstance(child, list):
                yield from iter_nodes(child)


def direct_children(node: list[Any], tag: str) -> list[list[Any]]:
    return [
        child
        for child in node[1:]
        if isinstance(child, list) and child and child[0] == tag
    ]


def first_descendant(node: list[Any], tag: str) -> list[Any] | None:
    for child in iter_nodes(node):
        if child is not node and child and child[0] == tag:
            return child
    return None


def property_name(prop: list[Any]) -> str:
    if len(prop) < 2:
        return ""
    key = prop[1]
    if isinstance(key, str):
        return key
    if isinstance(key, list) and key:
        if key[0] == "rename":
            strings = [item for item in key if isinstance(item, str)]
            if len(strings) >= 2:
                return strings[-1]
            if len(strings) == 1:
                return strings[0]
        if len(key) > 1 and isinstance(key[1], str):
            return key[1]
    return ""


def property_value(prop: list[Any]) -> str:
    node = first_descendant(prop, "string")
    if node and len(node) > 1 and isinstance(node[1], str):
        return node[1]
    return ""


def read_properties(node: list[Any]) -> dict[str, str]:
    props: dict[str, str] = {}
    for prop in direct_children(node, "property"):
        name = property_name(prop)
        if name:
            props[name] = property_value(prop)
    return props


def prop_ci(props: dict[str, str], *names: str) -> str:
    lower = {key.lower(): value for key, value in props.items()}
    for name in names:
        if name.lower() in lower:
            return lower[name.lower()]
    return ""


def natural_key(value: str) -> list[tuple[int, Any]]:
    parts = re.split(r"(\d+)", value)
    return [
        (0, int(part)) if part.isdigit() else (1, part.lower())
        for part in parts
        if part
    ]


def is_ideal_passive(refdes: str, cell: str) -> bool:
    if not re.match(r"(?i)^(?:R|C|L|FB)\d", refdes):
        return False
    upper = cell.upper()
    special_markers = (
        "XTAL",
        "CRYSTAL",
        "RESONATOR",
        "TRANSFORMER",
        "BALUN",
        "FILTER",
        "DIPLEXER",
        "FUSE",
        "TVS",
    )
    return not any(marker in upper for marker in special_markers)


def is_non_electrical(refdes: str, cell: str) -> bool:
    upper = f"{refdes} {cell}".upper()
    return any(marker in upper for marker in ("HOLE", "MOUNT", "FIDUCIAL", "LOGO"))


def extract_design_name(tree: list[Any]) -> str:
    for node in iter_nodes(tree):
        if node and node[0] == "design" and len(node) > 1 and isinstance(node[1], str):
            return node[1]
    if len(tree) > 1 and isinstance(tree[1], str):
        return tree[1]
    return ""


def extract_edif_version(tree: list[Any]) -> str:
    for node in iter_nodes(tree):
        if node and node[0] == "edifVersion":
            return ".".join(str(x) for x in node[1:] if isinstance(x, (str, int)))
    return ""


def extract_instances(tree: list[Any]) -> list[dict[str, Any]]:
    instances: list[dict[str, Any]] = []
    for node in iter_nodes(tree):
        if not node or node[0] != "instance" or len(node) < 2:
            continue
        refdes = str(node[1])
        cell_node = first_descendant(node, "cellRef")
        cell = str(cell_node[1]) if cell_node and len(cell_node) > 1 else ""
        props = read_properties(node)
        ports = [
            str(item[1])
            for item in direct_children(node, "portInstance")
            if len(item) > 1
        ]
        value = prop_ci(props, "Value", "Part Value")
        instances.append(
            {
                "refdes": refdes,
                "cell": cell,
                "value": value,
                "manufacturer": prop_ci(props, "Manufacturer"),
                "footprint": prop_ci(props, "PCB Footprint", "PCB DECAL"),
                "package_description": prop_ci(props, "PackageDescription"),
                "properties": props,
                "declared_ports": sorted(set(ports), key=natural_key),
                "is_ideal_passive": is_ideal_passive(refdes, cell),
                "is_non_electrical": is_non_electrical(refdes, cell),
            }
        )
    return sorted(instances, key=lambda x: natural_key(x["refdes"]))


def extract_nets(tree: list[Any]) -> list[dict[str, Any]]:
    nets: list[dict[str, Any]] = []
    for node in iter_nodes(tree):
        if not node or node[0] != "net" or len(node) < 2:
            continue
        net_id = str(node[1])
        props = read_properties(node)
        explicit_name = prop_ci(props, "Name")
        name = explicit_name or net_id
        ports: list[dict[str, str]] = []
        for joined in direct_children(node, "joined"):
            for ref in direct_children(joined, "portRef"):
                if len(ref) < 2 or not isinstance(ref[1], str):
                    continue
                pin = ref[1]
                inst_ref = first_descendant(ref, "instanceRef")
                if not inst_ref or len(inst_ref) < 2:
                    continue
                ports.append({"refdes": str(inst_ref[1]), "pin": pin})
        ports = sorted(
            {(item["refdes"], item["pin"]): item for item in ports}.values(),
            key=lambda x: (natural_key(x["refdes"]), natural_key(x["pin"])),
        )
        nets.append(
            {
                "id": net_id,
                "name": name,
                "explicit_name": bool(explicit_name),
                "anonymous": not bool(explicit_name),
                "nodes": ports,
                "node_count": len(ports),
            }
        )
    return sorted(nets, key=lambda x: natural_key(x["name"] or x["id"]))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_artifacts(
    input_path: Path, out_dir: Path
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    text = input_path.read_text(encoding="utf-8", errors="replace")
    tree = parse_sexpr(text)
    instances = extract_instances(tree)
    nets = extract_nets(tree)

    connected: dict[tuple[str, str], list[str]] = defaultdict(list)
    for net in nets:
        for node in net["nodes"]:
            connected[(node["refdes"], node["pin"])].append(net["name"])

    pin_rows: list[dict[str, Any]] = []
    unconnected_rows: list[dict[str, Any]] = []
    coverage_rows: list[dict[str, Any]] = []
    inventory_rows: list[dict[str, Any]] = []

    for instance in instances:
        refdes = instance["refdes"]
        connected_pins = {pin for (ref, pin), names in connected.items() if ref == refdes and names}
        all_pins = set(instance["declared_ports"]) | connected_pins
        unconnected = sorted(all_pins - connected_pins, key=natural_key)
        ideal = instance["is_ideal_passive"]
        non_electrical = instance["is_non_electrical"]
        excluded = ideal or non_electrical
        excluded_stage = (
            "excluded_ideal_passive"
            if ideal
            else "excluded_non_electrical"
            if non_electrical
            else ""
        )
        excluded_evidence = (
            "ideal R/C/L/FB fallback: no matching datasheet recorded"
            if ideal
            else "non-electrical mechanical object"
            if non_electrical
            else ""
        )
        inventory_rows.append(
            {
                "refdes": refdes,
                "cell": instance["cell"],
                "value": instance["value"],
                "manufacturer": instance["manufacturer"],
                "footprint": instance["footprint"],
                "package_description": instance["package_description"],
                "is_ideal_passive": str(ideal).lower(),
                "is_non_electrical": str(non_electrical).lower(),
                "declared_pin_count": len(instance["declared_ports"]),
                "connected_pin_count": len(connected_pins),
                "unconnected_pin_count": len(unconnected),
            }
        )
        coverage_rows.append(
            {
                "refdes": refdes,
                "cell": instance["cell"],
                "value": instance["value"],
                "is_ideal_passive": str(ideal).lower(),
                "is_non_electrical": str(non_electrical).lower(),
                "stage": excluded_stage,
                "status": "not_applicable" if excluded else "",
                "datasheet": "",
                "evidence": excluded_evidence,
                "issue_ids": "",
            }
        )
        for pin in sorted(all_pins, key=natural_key):
            names = connected.get((refdes, pin), [])
            pin_rows.append(
                {
                    "refdes": refdes,
                    "cell": instance["cell"],
                    "value": instance["value"],
                    "is_ideal_passive": str(ideal).lower(),
                    "is_non_electrical": str(non_electrical).lower(),
                    "pin": pin,
                    "net": ";".join(names),
                    "connection_status": "connected" if names else "unconnected",
                    "stage": excluded_stage,
                    "status": "not_applicable" if excluded else "",
                    "evidence": excluded_evidence,
                    "notes": "",
                }
            )
            if not names:
                unconnected_rows.append(
                    {
                        "refdes": refdes,
                        "cell": instance["cell"],
                        "value": instance["value"],
                        "pin": pin,
                        "reason": "declared port not present in any net",
                    }
                )

    metadata = {
        "schema_version": 1,
        "source": {
            "path": str(input_path.resolve()),
            "sha256": sha256_file(input_path),
        },
        "design_name": extract_design_name(tree),
        "edif_version": extract_edif_version(tree),
        "stats": {
            "instances": len(instances),
            "nets": len(nets),
            "connection_nodes": sum(net["node_count"] for net in nets),
            "ideal_passives": sum(1 for item in instances if item["is_ideal_passive"]),
            "non_electrical": sum(1 for item in instances if item["is_non_electrical"]),
            "unconnected_ports": len(unconnected_rows),
        },
        "instances": instances,
        "nets": nets,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "net-topology.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    write_csv(
        out_dir / "component-inventory.csv",
        [
            "refdes",
            "cell",
            "value",
            "manufacturer",
            "footprint",
            "package_description",
            "is_ideal_passive",
            "is_non_electrical",
            "declared_pin_count",
            "connected_pin_count",
            "unconnected_pin_count",
        ],
        inventory_rows,
    )
    write_csv(
        out_dir / "refdes-coverage.csv",
        [
            "refdes",
            "cell",
            "value",
            "is_ideal_passive",
            "is_non_electrical",
            "stage",
            "status",
            "datasheet",
            "evidence",
            "issue_ids",
        ],
        coverage_rows,
    )
    write_csv(
        out_dir / "pin-verification.csv",
        [
            "refdes",
            "cell",
            "value",
            "is_ideal_passive",
            "is_non_electrical",
            "pin",
            "net",
            "connection_status",
            "stage",
            "status",
            "evidence",
            "notes",
        ],
        pin_rows,
    )
    write_csv(
        out_dir / "unconnected-pins.csv",
        ["refdes", "cell", "value", "pin", "reason"],
        unconnected_rows,
    )
    return inventory_rows, pin_rows, unconnected_rows, coverage_rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="EDIF 2.0 .edn/.edf file")
    parser.add_argument("--project", help="Review project root; writes to <project>/review")
    parser.add_argument("--out-dir", help="Explicit output directory")
    args = parser.parse_args(argv)
    if not args.project and not args.out_dir:
        parser.error("Provide --project or --out-dir")
    input_path = Path(args.input)
    if not input_path.exists():
        print(f"ERROR: Input not found: {input_path}", file=sys.stderr)
        return 2
    out_dir = Path(args.out_dir) if args.out_dir else Path(args.project) / "review"
    try:
        inventory, pins, unconnected, coverage = build_artifacts(input_path, out_dir)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"Parsed EDIF: {input_path}")
    print(f"Output directory: {out_dir.resolve()}")
    print(f"Components: {len(inventory)}; pins: {len(pins)}; unconnected ports: {len(unconnected)}")
    print(
        "Ideal-passive fallback candidates (datasheet optional): "
        f"{sum(1 for x in coverage if x['is_ideal_passive'] == 'true')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
