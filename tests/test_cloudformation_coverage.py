#!/usr/bin/env python3
"""Tests for comparing CloudFormation's published resource types with the ontology (REQ-032)."""

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

from tests.base_test import BaseOntologyTest
from tests.test_monitor_feed import serve
from tools import monitor_aws_changes, propose_ontology_updates
from utils import cloudformation

KNOWN = {
    "AWS::S3::Bucket": "S3Bucket",
    "AWS::S3::StorageLens": None,
    "AWS::WorkSpaces::Workspace": None,
}
SNAPSHOT = {"source": "test", "read_on": "2026-12-30", "types": KNOWN}


def schema_zip(*types):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in types:
            archive.writestr(name.lower().replace("::", "-") + ".json", f'{{"typeName": "{name}"}}')
    return buffer.getvalue()


def reply(body, status="200 OK", length=None):
    head = (
        f"HTTP/1.1 {status}\r\nContent-Length: {length or len(body)}\r\nConnection: close\r\n\r\n"
    )
    return head.encode() + body


@contextlib.contextmanager
def published(http_reply):
    """Make the tools download http_reply instead of AWS's file."""
    with (
        serve(http_reply) as url,
        mock.patch.object(cloudformation, "SCHEMA_URL", url),
        mock.patch.object(cloudformation, "SCHEMA_TIMEOUT", 0.3),
        mock.patch.dict(os.environ, {"no_proxy": "*"}),
    ):
        yield


class TestSnapshotFile(BaseOntologyTest):
    """tools/cloudformation_types.json must agree with the ontology."""

    def test_every_named_class_is_in_the_ontology(self):
        types = cloudformation.load_snapshot()["types"]
        for name, class_name in types.items():
            self.assertRegex(name, r"^AWS::\w+::\w+$")
            if class_name:
                with self.subTest(type=name):
                    self.assertClassExists(self.aws[class_name])

    def test_types_whose_names_mislead(self):
        """Types that matching by name would give the wrong class, or none."""
        types = cloudformation.load_snapshot()["types"]
        expected = {
            "AWS::IAM::Policy": "InlinePolicy",  # its schema: "an inline policy document"
            "AWS::IAM::ManagedPolicy": "CustomerManagedPolicy",
            "AWS::Neptune::DBCluster": "NeptuneCluster",
            "AWS::WAFv2::WebACL": "WAFWebACL",
            "AWS::WAF::WebACL": None,  # WAF Classic, a different service
            "AWS::CloudTrail::Trail": None,  # CloudTrailLog is a log entry, not a trail
        }
        self.assertEqual({name: types[name] for name in expected}, expected)

    def test_a_class_with_a_type_of_its_own_name_is_mapped(self):
        """A class added to the ontology must be recorded here too, or it counts as a gap."""
        types = cloudformation.load_snapshot()["types"]
        mapped = {class_name for class_name in types.values() if class_name}
        classes = {re.split("[#/]", str(c))[-1].lower(): c for c in self.get_all_classes()}
        # IAMPolicy is the parent of the classes the IAM policy types map to
        mapped_names = {name.lower() for name in mapped} | {"iampolicy"}
        for name in types:
            own_name = "".join(name.split("::")[1:]).lower()
            if own_name in classes and not name.startswith("AWS::WAF::"):
                with self.subTest(type=name):
                    self.assertIn(own_name, mapped_names)


class TestFetch(unittest.TestCase):
    def test_reads_the_published_types(self):
        with published(reply(schema_zip(*KNOWN, "AWS::New::Thing", "Alexa::ASK::Skill"))):
            self.assertEqual(cloudformation.fetch_types(KNOWN), {*KNOWN, "AWS::New::Thing"})

    def test_unreadable_or_partial_list_raises(self):
        whole = schema_zip(*KNOWN)
        replies = {
            "never replies": None,
            "server error": reply(whole, status="503 Service Unavailable"),
            "web page": reply(b"<html>Unavailable</html>"),
            "cut off": reply(whole[:80], length=len(whole)),
            "empty zip": reply(schema_zip()),
            "most known types missing": reply(schema_zip("AWS::S3::Bucket", "AWS::New::Thing")),
        }
        for name, http_reply in replies.items():
            with self.subTest(name), published(http_reply), self.assertRaises(RuntimeError):
                cloudformation.fetch_types(KNOWN)


class TestCompare(unittest.TestCase):
    def test_new_withdrawn_and_coverage(self):
        current = {"AWS::S3::Bucket", "AWS::WorkSpaces::Workspace", "AWS::S3::Vault"}
        result = cloudformation.compare(current, SNAPSHOT)
        self.assertEqual(result["new_types"], ["AWS::S3::Vault"])
        self.assertEqual(result["withdrawn_types"], ["AWS::S3::StorageLens"])
        self.assertEqual((result["covered_types"], result["total_types"]), (1, 3))
        self.assertEqual((result["covered_services"], result["total_services"]), (1, 2))
        self.assertEqual(result["services_without_classes"], ["WorkSpaces"])

    def test_update_keeps_classes_and_clears_the_news(self):
        current = {*KNOWN, "AWS::New::Thing"} - {"AWS::S3::StorageLens"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "types.json"
            cloudformation.save_snapshot(current, SNAPSHOT, path)
            updated = cloudformation.load_snapshot(path)
        self.assertEqual(updated["types"]["AWS::S3::Bucket"], "S3Bucket")
        self.assertIsNone(updated["types"]["AWS::New::Thing"])
        again = cloudformation.compare(current, updated)
        self.assertEqual((again["new_types"], again["withdrawn_types"]), ([], []))


class TestTools(unittest.TestCase):
    """Both tools, run on a canned CloudFormation list."""

    def run_tool(self, tool, http_reply, *args, announcements=(), findings=()):
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            tempfile.TemporaryDirectory() as tmp,
            contextlib.chdir(tmp),
            published(http_reply),
            mock.patch.object(tool, "setup_tool_logging"),
            mock.patch.object(cloudformation, "load_snapshot", return_value=SNAPSHOT),
            mock.patch.object(cloudformation, "save_snapshot") as save,
            mock.patch.object(
                monitor_aws_changes.AWSChangeMonitor,
                "monitor_whats_new",
                return_value=list(announcements),
            ),
            mock.patch.object(
                propose_ontology_updates, "call_llm", return_value={"findings": list(findings)}
            ) as llm,
            mock.patch.object(sys, "argv", ["tool", *args]),
            mock.patch.dict(os.environ, {"OPENAI_API_KEY": "unused", "GITHUB_OUTPUT": "out"}),
            self.assertLogs(level="INFO") as logs,
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            code = tool.main()
            files = {p.name: p.read_text() for p in Path(tmp).rglob("*") if p.is_file()}
        errors = stderr.getvalue() + "\n".join(logs.output)
        return mock.Mock(
            code=code, stdout=stdout.getvalue(), errors=errors, files=files, save=save, llm=llm
        )

    def test_monitor_reports_new_types_and_coverage(self):
        run = self.run_tool(
            monitor_aws_changes,
            reply(schema_zip(*KNOWN, "AWS::New::Thing")),
            *("--source", "cloudformation", "--output", "report.json"),
        )
        report = json.loads(run.files["report.json"])
        self.assertEqual(run.code, 0)
        self.assertEqual(report["total_changes"], 1)
        self.assertEqual(report["all_changes"][0]["resource_types"], ["AWS::New::Thing"])
        self.assertEqual(report["cloudformation_coverage"]["covered_types"], 1)
        self.assertEqual(report["not_checked"], [])
        self.assertIn("1 of 4 resource types", run.stdout)
        run.save.assert_not_called()

    def test_monitor_updates_the_snapshot_only_when_asked(self):
        args = ("--source", "cloudformation", "--update-snapshot")
        run = self.run_tool(monitor_aws_changes, reply(schema_zip(*KNOWN)), *args)
        run.save.assert_called_once()

    def test_outage_fails_both_tools(self):
        outage = reply(b"", status="503 Service Unavailable")
        args = ("--source", "cloudformation", "--output", "report.json", "--update-snapshot")
        run = self.run_tool(monitor_aws_changes, outage, *args)
        self.assertEqual((run.code, run.files), (1, {}))
        self.assertIn("Could not read the CloudFormation", run.errors)
        run.save.assert_not_called()
        run = self.run_tool(propose_ontology_updates, outage)
        self.assertEqual((run.code, run.files), (1, {}))
        run.llm.assert_not_called()

    def propose(self, types, **kwargs):
        with tempfile.TemporaryDirectory() as out:
            run = self.run_tool(
                propose_ontology_updates, reply(schema_zip(*types)), "--output-dir", out, **kwargs
            )
            run.proposals = [p.read_text() for p in Path(out).iterdir()]
        return run

    def test_new_types_alone_make_a_proposal(self):
        run = self.propose([*KNOWN, "AWS::S3::Vault", "AWS::New::Thing"])
        self.assertEqual(run.code, 0)
        self.assertIn("findings=true", run.files["out"])
        self.assertIn("- **S3** (classes now: `S3Bucket`)\n  - `AWS::S3::Vault`", run.proposals[0])
        self.assertIn("- **New** (classes now: none)\n  - `AWS::New::Thing`", run.proposals[0])
        run.llm.assert_not_called()

    def test_nothing_new_makes_no_proposal(self):
        run = self.propose(KNOWN)
        self.assertEqual((run.code, run.proposals), (0, []))
        self.assertIn("findings=false", run.files["out"])

    def test_announcement_findings_need_no_new_types(self):
        finding = {
            "service_name": "Example",
            "is_new": True,
            "rationale": "r",
            "source_link": "https://example.com",
            "candidate_classes": [],
            "candidate_properties": [],
            "example_arn_format": None,
        }
        news = {"title": "t", "description": "d", "link": "l"}
        run = self.propose(KNOWN, announcements=[news], findings=[finding])
        self.assertIn("## Example", run.proposals[0])
        self.assertNotIn("New CloudFormation resource types", run.proposals[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
