from __future__ import annotations

import base64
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
MINIMAL_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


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
            self.assertEqual(len(inventory), 5)
            self.assertEqual(len(pins), 9)
            self.assertEqual(len(unconnected), 1)
            self.assertEqual(unconnected[0]["refdes"], "U1")
            self.assertEqual(unconnected[0]["pin"], "C")

            by_ref = {row["refdes"]: row for row in inventory}
            self.assertEqual(by_ref["R1"]["is_ideal_passive"], "true")
            self.assertEqual(by_ref["FB1"]["is_ideal_passive"], "true")
            self.assertEqual(by_ref["U1"]["is_ideal_passive"], "false")
            self.assertEqual(by_ref["J1"]["is_ideal_passive"], "false")
            self.assertEqual(by_ref["HOLE1"]["is_non_electrical"], "true")

            topology = json.loads((out_dir / "net-topology.json").read_text(encoding="utf-8"))
            self.assertEqual(topology["design_name"], "minimal_test")
            self.assertEqual(topology["stats"]["instances"], 5)
            self.assertEqual(topology["stats"]["nets"], 4)
            self.assertEqual(topology["stats"]["connection_nodes"], 8)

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
            self.assertEqual(cover["J1"]["stage"], "")
            j1_pins = [row for row in pins if row["refdes"] == "J1"]
            self.assertEqual(len(j1_pins), 2)
            self.assertTrue(all(row["stage"] == "" for row in j1_pins))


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
            self.assertNotIn("system_block_diagram", state["artifacts"])
            self.assertTrue((project / "Datasheet" / "index.md").exists())
            self.assertTrue((project / "review" / "review-assumptions.md").exists())
            self.assertTrue((project / "review" / "major-chip-interfaces.md").exists())
            self.assertTrue((project / "review" / "high-speed-layout.md").exists())
            self.assertTrue((project / "review" / "test-requirements.md").exists())

            parse_edif.build_artifacts(FIXTURE, project / "review")
            coverage_path = project / "review" / "refdes-coverage.csv"
            coverage = read_csv(coverage_path)
            for row in coverage:
                if row["refdes"] == "U1":
                    row["stage"] = "main_controller"
                    row["status"] = "pass"
                    row["datasheet"] = "Datasheet/TEST-MCU.pdf"
                    row["evidence"] = "fixture datasheet"
                elif row["refdes"] == "J1":
                    row["stage"] = "interface"
                    row["status"] = "pass"
                    row["datasheet"] = "N/A"
                    row["evidence"] = "connector pin order verified without datasheet"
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
                elif row["refdes"] == "J1":
                    row["stage"] = "interface"
                    row["status"] = "pass"
                    row["evidence"] = "connector pin checked against interface definition"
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
            (project / "review" / "high-speed-layout.md").write_text(
                "# 高速接口\n\n未识别到高速接口：回归样例仅包含低速连接器。\n",
                encoding="utf-8",
                newline="\n",
            )
            test_requirements_path = project / "review" / "test-requirements.md"
            test_requirements_path.write_text(
                test_requirements_path.read_text(encoding="utf-8").replace(
                    "| 待确认 |", "| 不适用 |"
                ),
                encoding="utf-8",
                newline="\n",
            )
            with (project / "review" / "major-chip-interfaces.md").open(
                "a", encoding="utf-8", newline="\n"
            ) as handle:
                handle.write(
                    "| U1 | TEST-MCU | SPI | J1 | master->slave | A/B | 3.3V/10MHz | pull-up 10k | TP1 | fixture |\n"
                )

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
            self.assertIn(
                "System block diagram source: not generated (optional)",
                (project / "review" / "coverage-report.md").read_text(
                    encoding="utf-8"
                ),
            )
            state = json.loads(
                (project / "review" / "review-state.json").read_text(encoding="utf-8")
            )
            self.assertEqual(state["stages"]["power"]["status"], "pass")
            self.assertEqual(state["assumptions"][0]["id"], "A-001")

    def test_passive_datasheet_overrides_ideal_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            self.assertEqual(
                review_state.main(
                    [
                        "init",
                        "--project",
                        str(project),
                        "--schematic-name",
                        "PASSIVE-OVERRIDE",
                        "--revision",
                        "VA.01",
                        "--scope",
                        "full",
                    ]
                ),
                0,
            )
            parse_edif.build_artifacts(FIXTURE, project / "review")
            with (project / "Datasheet" / "index.md").open(
                "a", encoding="utf-8", newline="\n"
            ) as handle:
                handle.write(
                    "| R1 | RC0603-10K | Acme | Datasheet/R1.pdf | Rev A | 1 | 用户提供 | local | ABC | matched | valid |\n"
                )

            self.assertEqual(
                check_coverage.main(
                    ["--project", str(project), "--require-complete"]
                ),
                1,
            )
            report = (project / "review" / "coverage-report.md").read_text(
                encoding="utf-8"
            )
            errors = report.split("## Errors", 1)[1].split("## Warnings", 1)[0]
            self.assertIn("R1", errors)
            self.assertIn("Datasheet", errors)

    def test_high_speed_and_test_requirement_artifacts_are_mandatory(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            self.assertEqual(
                review_state.main(
                    [
                        "init",
                        "--project",
                        str(project),
                        "--schematic-name",
                        "MANDATORY-ARTIFACTS",
                        "--revision",
                        "VA.01",
                        "--scope",
                        "full",
                    ]
                ),
                0,
            )
            parse_edif.build_artifacts(FIXTURE, project / "review")
            (project / "review" / "high-speed-layout.md").unlink()
            (project / "review" / "test-requirements.md").unlink()

            self.assertEqual(
                check_coverage.main(["--project", str(project)]),
                1,
            )
            report = (project / "review" / "coverage-report.md").read_text(
                encoding="utf-8"
            )
            errors = report.split("## Errors", 1)[1].split("## Warnings", 1)[0]
            self.assertIn("high-speed-layout.md", errors)
            self.assertIn("test-requirements.md", errors)

    def test_high_speed_and_test_options_require_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            self.assertEqual(
                review_state.main(
                    [
                        "init",
                        "--project",
                        str(project),
                        "--schematic-name",
                        "RESOLVE-OPTIONS",
                        "--revision",
                        "VA.01",
                        "--scope",
                        "full",
                    ]
                ),
                0,
            )
            parse_edif.build_artifacts(FIXTURE, project / "review")

            self.assertEqual(
                check_coverage.main(
                    ["--project", str(project), "--require-complete"]
                ),
                1,
            )
            report = (project / "review" / "coverage-report.md").read_text(
                encoding="utf-8"
            )
            errors = report.split("## Errors", 1)[1].split("## Warnings", 1)[0]
            self.assertIn("no interface rows", errors)
            self.assertIn("Test requirement category", errors)
            self.assertIn("电源", errors)

    def test_major_chip_interfaces_mandatory_and_system_diagram_optional(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            self.assertEqual(
                review_state.main(
                    [
                        "init",
                        "--project",
                        str(project),
                        "--schematic-name",
                        "SYSTEM-DIAGRAM",
                        "--revision",
                        "VA.01",
                        "--scope",
                        "full",
                    ]
                ),
                0,
            )
            parse_edif.build_artifacts(FIXTURE, project / "review")
            self.assertEqual(
                check_coverage.main(
                    ["--project", str(project), "--require-complete"]
                ),
                1,
            )
            report = (project / "review" / "coverage-report.md").read_text(
                encoding="utf-8"
            )
            errors = report.split("## Errors", 1)[1].split("## Warnings", 1)[0]
            self.assertIn("major-chip-interfaces.md has no interface rows", errors)
            self.assertNotIn("system-block-diagram", errors)

            (project / "review" / "system-block-diagram.drawio").write_text(
                "<not-drawio/>\n", encoding="utf-8", newline="\n"
            )
            (project / "review" / "system-block-diagram.drawio.png").write_bytes(
                b"not-a-png"
            )
            self.assertEqual(
                check_coverage.main(
                    ["--project", str(project), "--require-complete"]
                ),
                1,
            )
            report = (project / "review" / "coverage-report.md").read_text(
                encoding="utf-8"
            )
            errors = report.split("## Errors", 1)[1].split("## Warnings", 1)[0]
            self.assertIn("is not valid draw.io XML", errors)
            self.assertIn("is not a valid PNG file", errors)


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

    def test_markdown_conversion_embeds_local_images(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            (base / "diagram.png").write_bytes(MINIMAL_PNG)
            rendered = render_report_pdf.markdown_to_html(
                "![系统框图](diagram.png)\n", base_dir=base
            )
            self.assertIn('<figure class="report-figure">', rendered)
            self.assertIn("data:image/png;base64,", rendered)
            self.assertIn("<figcaption>系统框图</figcaption>", rendered)

            missing = render_report_pdf.markdown_to_html(
                "![系统框图](missing.png)\n", base_dir=base
            )
            self.assertIn('class="missing-figure"', missing)


if __name__ == "__main__":
    unittest.main()
