from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import check_coverage
import find_local_datasheets
import parse_edif
import render_report_pdf
import review_state


FIXTURE = ROOT / "tests" / "fixtures" / "minimal.edn"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


class ParserTests(unittest.TestCase):
    def test_parse_edif_outputs_inventory_topology_and_unconnected_pins(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            out_dir = Path(temp) / "review"
            inventory, pins, unconnected, coverage = parse_edif.build_artifacts(
                FIXTURE, out_dir
            )
            self.assertEqual(len(inventory), 4)
            self.assertEqual(len(pins), 7)
            self.assertEqual(len(unconnected), 1)
            self.assertEqual(unconnected[0]["refdes"], "U1")
            self.assertEqual(unconnected[0]["pin"], "C")

            by_ref = {row["refdes"]: row for row in inventory}
            self.assertEqual(by_ref["R1"]["is_ideal_passive"], "true")
            self.assertEqual(by_ref["FB1"]["is_ideal_passive"], "true")
            self.assertEqual(by_ref["U1"]["is_ideal_passive"], "false")
            self.assertEqual(by_ref["HOLE1"]["is_non_electrical"], "true")

            topology = json.loads((out_dir / "net-topology.json").read_text(encoding="utf-8"))
            self.assertEqual(topology["design_name"], "minimal_test")
            self.assertEqual(topology["stats"]["instances"], 4)
            self.assertEqual(topology["stats"]["nets"], 3)
            self.assertEqual(topology["stats"]["connection_nodes"], 6)

            u1 = next(item for item in topology["instances"] if item["refdes"] == "U1")
            self.assertEqual(
                u1["properties"]["Remark"], "quoted value with (parentheses)"
            )
            anonymous = next(net for net in topology["nets"] if net["id"] == "N1")
            self.assertTrue(anonymous["anonymous"])

            self.assertTrue((out_dir / "component-inventory.csv").exists())
            self.assertTrue((out_dir / "refdes-coverage.csv").exists())
            cover = {row["refdes"]: row for row in coverage}
            self.assertEqual(cover["R1"]["stage"], "excluded_ideal_passive")
            self.assertEqual(cover["HOLE1"]["stage"], "excluded_non_electrical")


class StateAndCoverageTests(unittest.TestCase):
    def test_local_datasheet_search_prefers_project_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            project = base / "project"
            library = base / "local_Datasheet_library"
            (project / "Datasheet").mkdir(parents=True)
            library.mkdir()
            (project / "Datasheet" / "LOCAL_IC.pdf").write_bytes(b"%PDF-1.4\n")
            (library / "FOUNDATION_IC.pdf").write_bytes(b"%PDF-1.4\n")
            out = project / "review" / "candidates.csv"
            self.assertEqual(
                find_local_datasheets.main(
                    [
                        "--project",
                        str(project),
                        "--root",
                        str(library),
                        "--out",
                        str(out),
                    ]
                ),
                0,
            )
            rows = read_csv(out)
            self.assertGreaterEqual(len(rows), 2)
            by_name = {row["filename"]: row for row in rows}
            self.assertEqual(by_name["LOCAL_IC.pdf"]["priority"], "1")
            self.assertEqual(by_name["FOUNDATION_IC.pdf"]["priority"], "2")

    def test_resumable_state_and_complete_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            self.assertEqual(
                review_state.main(
                    [
                        "init",
                        "--project",
                        str(project),
                        "--schematic-name",
                        "SAMPLE",
                        "--revision",
                        "Rev VA.02",
                        "--scope",
                        "full",
                    ]
                ),
                0,
            )
            state = json.loads(
                (project / "review" / "review-state.json").read_text(encoding="utf-8")
            )
            self.assertEqual(state["schematic"]["revision"], "VA.02")
            self.assertEqual(
                state["report_names"]["report_pdf"],
                "SAMPLE_VA.02_hw-review-report.pdf",
            )
            self.assertTrue((project / "Datasheet" / "index.md").exists())
            self.assertTrue((project / "review" / "review-assumptions.md").exists())

            parse_edif.build_artifacts(FIXTURE, project / "review")
            coverage_path = project / "review" / "refdes-coverage.csv"
            coverage = read_csv(coverage_path)
            for row in coverage:
                if row["refdes"] == "U1":
                    row["stage"] = "main_controller"
                    row["status"] = "pass"
                    row["datasheet"] = "Datasheet/TEST-MCU.pdf"
                    row["evidence"] = "fixture datasheet"
            write_csv(
                coverage_path,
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
                coverage,
            )

            pin_path = project / "review" / "pin-verification.csv"
            pins = read_csv(pin_path)
            for row in pins:
                if row["refdes"] == "U1":
                    row["stage"] = "main_controller"
                    row["status"] = "not_applicable" if row["pin"] == "C" else "pass"
                    row["evidence"] = "fixture pin check"
            write_csv(
                pin_path,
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
                pins,
            )

            with (project / "Datasheet" / "index.md").open(
                "a", encoding="utf-8", newline="\n"
            ) as handle:
                handle.write(
                    "| U1 | TEST-MCU | Acme | Datasheet/TEST-MCU.pdf | Rev 1 | 1 | 当前目录命中 | local | ABC | matched | valid |\n"
                )
            with (project / "review" / "sheet-index.csv").open(
                "a", encoding="utf-8", newline="\n"
            ) as handle:
                handle.write("1,Main,VA.02,\"U1\",reviewed,\"fixture\"\n")

            for stage in review_state.STAGES:
                self.assertEqual(
                    review_state.main(
                        [
                            "set-stage",
                            "--project",
                            str(project),
                            "--stage",
                            stage,
                            "--status",
                            "pass",
                            "--summary",
                            "covered by regression fixture",
                        ]
                    ),
                    0,
                )
            for gate in review_state.GATE_NAMES:
                self.assertEqual(
                    review_state.main(
                        [
                            "set-gate",
                            "--project",
                            str(project),
                            "--gate",
                            gate,
                            "--status",
                            "passed",
                            "--summary",
                            "fixture gate",
                        ]
                    ),
                    0,
                )
            review_state.main(
                [
                    "set-sequencing",
                    "--project",
                    str(project),
                    "--status",
                    "not_applicable",
                    "--summary",
                    "fixture has no sequencing requirement",
                ]
            )
            review_state.main(
                [
                    "add-assumption",
                    "--project",
                    str(project),
                    "--id",
                    "A-001",
                    "--object",
                    "R1/FB1",
                    "--assumption",
                    "treated as ideal passives",
                    "--confirmer",
                    "CL-Review-HW rule",
                    "--impact",
                    "parameter effects excluded",
                ]
            )

            self.assertEqual(
                check_coverage.main(
                    ["--project", str(project), "--require-complete"]
                ),
                0,
            )
            self.assertTrue((project / "review" / "coverage-report.md").exists())
            state = json.loads(
                (project / "review" / "review-state.json").read_text(encoding="utf-8")
            )
            self.assertEqual(state["stages"]["power"]["status"], "pass")
            self.assertEqual(state["assumptions"][0]["id"], "A-001")


class ReportRendererTests(unittest.TestCase):
    def test_markdown_conversion_handles_report_table_and_badges(self) -> None:
        markdown = """# Report

## Problems

| 编号 | 严重程度 | 修改意见 |
|---|---|---|
| PWR-001 | 严重 | 修改 `R1` |

- item with `code`
  - nested **bold**
"""
        rendered = render_report_pdf.markdown_to_html(markdown)
        self.assertIn("<h1>Report</h1>", rendered)
        self.assertIn('<span class="badge severe">严重</span>', rendered)
        self.assertIn("<code>R1</code>", rendered)
        self.assertIn('<ul class="nested">', rendered)


if __name__ == "__main__":
    unittest.main()
