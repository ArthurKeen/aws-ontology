#!/usr/bin/env python3
"""
Smoke tests for the CLI tools.

These guard against the class of failure where a tool crashes before doing any
work (import errors, argparse conflicts, missing dependencies) — bugs that the
ontology-data tests can never catch because they don't execute the tools.
"""

import contextlib
import io
import json
import os
import py_compile
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).parent.parent

# Tools that expose an argparse CLI: `--help` must exit 0 and print usage.
CLI_TOOLS = [
    PROJECT_ROOT / "tools" / "sync_formats.py",
    PROJECT_ROOT / "tools" / "monitor_aws_changes.py",
    PROJECT_ROOT / "tools" / "import_to_arangodb.py",
    PROJECT_ROOT / "automation" / "schedule_monitoring.py",
]

# Every Python module in these directories must at least byte-compile.
MODULE_DIRS = ["tools", "utils", "automation", "tests"]


class TestCLISmoke(unittest.TestCase):
    """Every CLI tool must start up and answer --help."""

    def run_help(self, script: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(script), "--help"],
            capture_output=True,
            text=True,
            cwd=PROJECT_ROOT,
            timeout=60,
        )

    def test_cli_tools_answer_help(self):
        for script in CLI_TOOLS:
            with self.subTest(tool=script.name):
                self.assertTrue(script.exists(), f"{script} does not exist")
                result = self.run_help(script)
                self.assertEqual(
                    result.returncode,
                    0,
                    f"{script.name} --help exited {result.returncode}:\n{result.stderr}",
                )
                self.assertIn("usage", result.stdout.lower())

    def test_sync_check_passes(self):
        """The shipped TTL and OWL serializations must be in sync."""
        result = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "tools" / "sync_formats.py"), "check"],
            capture_output=True,
            text=True,
            cwd=PROJECT_ROOT,
            timeout=120,
        )
        self.assertEqual(result.returncode, 0, f"sync check failed:\n{result.stdout}")


class TestProposalId(unittest.TestCase):
    """Each monitor run's proposal is unique (two runs a day, or a re-run, must not clash)."""

    def proposal_id(self, **github_env):
        from tools.propose_ontology_updates import proposal_id

        with mock.patch.dict(os.environ, github_env):
            for name in {"GITHUB_RUN_NUMBER", "GITHUB_RUN_ATTEMPT"} - github_env.keys():
                os.environ.pop(name, None)
            return proposal_id()

    def test_actions_run_and_attempt(self):
        pid = self.proposal_id(GITHUB_RUN_NUMBER="57", GITHUB_RUN_ATTEMPT="2")
        self.assertRegex(pid, r"^\d{4}-\d{2}-\d{2}-run57-2$")

    def test_reruns_differ(self):
        first = self.proposal_id(GITHUB_RUN_NUMBER="57", GITHUB_RUN_ATTEMPT="1")
        self.assertNotEqual(first, self.proposal_id(GITHUB_RUN_NUMBER="57", GITHUB_RUN_ATTEMPT="2"))

    def test_local_is_date_only(self):
        self.assertRegex(self.proposal_id(), r"^\d{4}-\d{2}-\d{2}$")

    def test_id_names_file_and_heading(self):
        from tools.propose_ontology_updates import write_proposal

        finding = {
            "service_name": "Example",
            "rationale": "r",
            "source_link": "https://example.com",
            "candidate_classes": [],
            "candidate_properties": [],
            "example_arn_format": None,
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = write_proposal([finding], Path(tmp), "2026-11-16-run57-2")
            self.assertEqual(path.name, "2026-11-16-run57-2-monitor-findings.md")
            self.assertIn("2026-11-16-run57-2", path.read_text().splitlines()[0])


class TestMonitorPlaceholders(unittest.TestCase):
    """The unimplemented source must not look like changes, or like an all-clear."""

    def run_monitor(self, *args):
        """Run the tool offline with one announcement; return its report and stdout."""
        from tools import monitor_aws_changes as tool

        announcement = {"title": "New thing", "priority": "low", "source": "whats-new"}
        stdout = io.StringIO()
        with (
            tempfile.TemporaryDirectory() as tmp,
            contextlib.chdir(tmp),  # the tool writes its cache to ./monitoring
            mock.patch.object(tool, "setup_tool_logging"),  # it replaces the root log handlers
            mock.patch.object(
                tool.AWSChangeMonitor, "monitor_whats_new", return_value=[announcement]
            ),
            mock.patch.object(
                tool.cloudformation, "fetch_types", side_effect=lambda known: set(known)
            ),
            mock.patch.object(sys, "argv", ["monitor", *args, "--output", "report.json"]),
            contextlib.redirect_stdout(stdout),
        ):
            self.assertEqual(tool.main(), 0)
            return json.loads(Path("report.json").read_text()), stdout.getvalue()

    def test_all_sources_count_only_real_changes(self):
        report, stdout = self.run_monitor("--source", "all")
        self.assertEqual(report["total_changes"], 1)
        self.assertEqual(report["changes_by_source"], {"whats-new": 1})
        self.assertEqual(report["not_checked"], ["api-docs"])
        self.assertIn("(1 total)", stdout)

    def test_placeholder_alone_is_not_an_all_clear(self):
        with self.assertLogs(level="WARNING") as logs:
            report, stdout = self.run_monitor("--source", "api-docs")
        self.assertEqual(report["total_changes"], 0)
        self.assertEqual(report["not_checked"], ["api-docs"])
        self.assertNotIn("No significant changes", stdout)
        self.assertIn("not implemented", "\n".join(logs.output))

    def test_real_source_reports_nothing_unchecked(self):
        report, _ = self.run_monitor("--source", "whats-new")
        self.assertEqual(report["not_checked"], [])


class TestModulesCompile(unittest.TestCase):
    """Every module must byte-compile (catches syntax errors in rarely-run paths)."""

    def test_all_modules_compile(self):
        for dirname in MODULE_DIRS:
            for module in sorted((PROJECT_ROOT / dirname).glob("*.py")):
                with self.subTest(module=f"{dirname}/{module.name}"):
                    py_compile.compile(str(module), doraise=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
