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
import zlib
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
# A hundred known types, so that a few can go missing without the list looking incomplete
MANY = {**KNOWN, **{f"AWS::Pad::T{i}": None for i in range(97)}}
MANY_SNAPSHOT = {**SNAPSHOT, "types": MANY}
BUCKET = "AWS::S3::Bucket"

# CloudFormation services whose ARNs use another service name
ARN_SERVICE_NAMES = {
    "ACMPCA": {"acm-pca"},
    "AccessAnalyzer": {"access-analyzer"},
    "ApiGatewayV2": {"apigateway"},
    "CertificateManager": {"acm"},
    "Cognito": {"cognito-identity", "cognito-idp"},
    "DocDB": {"rds"},
    "EFS": {"elasticfilesystem"},
    "EMR": {"elasticmapreduce"},
    "ElasticLoadBalancingV2": {"elasticloadbalancing"},
    "Elasticsearch": {"es"},
    "KinesisAnalyticsV2": {"kinesisanalytics"},
    "KinesisFirehose": {"firehose"},
    "MSK": {"kafka"},
    "MWAA": {"airflow"},
    "Neptune": {"rds"},
    "NetworkFirewall": {"network-firewall"},
    "OpenSearchServerless": {"aoss"},
    "OpenSearchService": {"es"},
    "PaymentCryptography": {"payment-cryptography"},
    "StepFunctions": {"states"},
    "VpcLattice": {"vpc-lattice"},
}
# Types whose class is, rightly, another service's resource
OTHER_SERVICE_TYPES = {
    "AWS::FSx::S3AccessPointAttachment",  # an S3 access point whose data source is an FSx volume
}


def zip_of(*entries, compression=zipfile.ZIP_STORED):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        for number, content in enumerate(entries):
            archive.writestr(f"{number}.json", content)
    return buffer.getvalue()


def schema_zip(*types):
    return zip_of(*(json.dumps({"typeName": name}) for name in types))


def corrupt_zip():
    """A zip whose one entry can't be decompressed."""
    content = json.dumps({"typeName": BUCKET, "description": "".join(map(str, range(400)))})
    whole = bytearray(zip_of(content, compression=zipfile.ZIP_DEFLATED))
    start = whole.index(b"0.json") + len("0.json")
    whole[start : start + 8] = b"\xff" * 8
    return bytes(whole)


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
            # Fifteen policy types; a service control policy is only one of them
            "AWS::Organizations::Policy": None,
            "AWS::FSx::S3AccessPointAttachment": "S3AccessPoint",
            "AWS::Backup::LogicallyAirGappedBackupVault": "BackupVault",
            "AWS::CloudWatch::LogAlarm": "CloudWatchAlarm",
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

    def test_a_type_and_its_class_belong_to_the_same_service(self):
        """A type must not have the class of another service's resource.

        Compares the type's service with the service in the class's documented ARN. It can't tell
        a wrong class of the same service, or check a class that has no ARN: those rely on review.
        """
        from tests.test_arn_formats import ARN_FORMATS

        checked = 0
        for name, class_name in cloudformation.load_snapshot()["types"].items():
            if class_name in ARN_FORMATS and name not in OTHER_SERVICE_TYPES:
                service = cloudformation.service_of(name)
                expected = ARN_SERVICE_NAMES.get(service, {service.lower()})
                in_arn = {template.split(":")[2] for template in ARN_FORMATS[class_name]}
                with self.subTest(type=name, class_name=class_name):
                    self.assertTrue(in_arn & expected, f"{class_name}'s ARN is for {in_arn}")
                checked += 1
        self.assertGreater(checked, 150)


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
            "entry that can't be decompressed": reply(corrupt_zip()),
            "entry that isn't an object": reply(zip_of("[1]")),
            "name that isn't text": reply(zip_of('{"typeName": 5}')),
            "name without a service": reply(schema_zip(*KNOWN, "AWS::Foo")),
            "name with markdown in it": reply(schema_zip(*KNOWN, "AWS::S3::X`\n## Heading")),
        }
        for name, http_reply in replies.items():
            with self.subTest(name), published(http_reply), self.assertRaises(RuntimeError):
                cloudformation.fetch_types(KNOWN)

    def test_the_corrupt_entry_is_a_decompression_error(self):
        with published(reply(corrupt_zip())), self.assertRaises(RuntimeError) as failure:
            cloudformation.fetch_types(KNOWN)
        self.assertIsInstance(failure.exception.__cause__, zlib.error)

    def test_a_list_that_lacks_more_than_a_twentieth_of_the_known_types_raises(self):
        """Half the list missing must not read as AWS withdrawing half its types."""
        names = sorted(MANY)
        with published(reply(schema_zip(*names[5:]))):
            self.assertEqual(len(cloudformation.fetch_types(MANY)), 95)
        with published(reply(schema_zip(*names[6:]))), self.assertRaises(RuntimeError) as failure:
            cloudformation.fetch_types(MANY)
        self.assertIn("only 94 of the 100 known", str(failure.exception))


class TestCompare(unittest.TestCase):
    def test_new_withdrawn_and_coverage(self):
        current = {"AWS::S3::Bucket", "AWS::WorkSpaces::Workspace", "AWS::S3::Vault"}
        result = cloudformation.compare(current, SNAPSHOT)
        self.assertEqual(result["new_types"], ["AWS::S3::Vault"])
        self.assertEqual(result["withdrawn_types"], ["AWS::S3::StorageLens"])
        self.assertEqual(result["withdrawn_modeled_types"], {})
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

    def test_a_withdrawn_type_with_a_class_gets_it_back_when_listed_again(self):
        without = set(KNOWN) - {BUCKET}
        result = cloudformation.compare(without, SNAPSHOT)
        self.assertEqual(result["withdrawn_modeled_types"], {BUCKET: "S3Bucket"})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "types.json"
            snapshot = SNAPSHOT
            for current in (without, without):  # stays withdrawn over a second update
                cloudformation.save_snapshot(current, snapshot, path)
                snapshot = cloudformation.load_snapshot(path)
                self.assertNotIn(BUCKET, snapshot["types"])
                self.assertEqual(snapshot["withdrawn"], {BUCKET: "S3Bucket"})
            cloudformation.save_snapshot(set(KNOWN), snapshot, path)
            back = cloudformation.load_snapshot(path)
        self.assertEqual(back["types"], KNOWN)
        self.assertEqual(back["withdrawn"], {})


class TestTools(unittest.TestCase):
    """Both tools, run on a canned CloudFormation list."""

    def run_tool(
        self, tool, http_reply, *args, announcements=(), findings=(), snapshot=SNAPSHOT, run="1"
    ):
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            tempfile.TemporaryDirectory() as tmp,
            contextlib.chdir(tmp),
            published(http_reply),
            mock.patch.object(tool, "setup_tool_logging"),
            mock.patch.object(cloudformation, "load_snapshot", return_value=snapshot),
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
            mock.patch.dict(
                os.environ,
                {
                    "OPENAI_API_KEY": "unused",
                    "GITHUB_OUTPUT": "out",
                    "GITHUB_RUN_NUMBER": run,
                    "GITHUB_RUN_ATTEMPT": "1",
                },
            ),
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

    def test_monitor_reports_withdrawn_types(self):
        run = self.run_tool(
            monitor_aws_changes,
            reply(schema_zip(*(set(MANY) - {BUCKET, "AWS::S3::StorageLens"}))),
            *("--source", "cloudformation", "--output", "report.json"),
            snapshot=MANY_SNAPSHOT,
        )
        report = json.loads(run.files["report.json"])
        self.assertEqual(
            [change["title"] for change in report["all_changes"]],
            ["CloudFormation withdrew from S3: Bucket, StorageLens"],
        )
        self.assertEqual(
            report["cloudformation_coverage"]["withdrawn_modeled_types"], {BUCKET: "S3Bucket"}
        )
        self.assertIn(f"no longer lists {BUCKET}, modeled by S3Bucket", run.errors)
        self.assertNotIn("no longer lists AWS::S3::StorageLens", run.errors)

    def test_update_snapshot_needs_the_cloudformation_source(self):
        args = ("--source", "whats-new", "--update-snapshot")
        with self.assertRaises(SystemExit) as stop:
            self.run_tool(monitor_aws_changes, reply(schema_zip(*KNOWN)), *args)
        self.assertEqual(stop.exception.code, 2)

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

    def propose(self, types, out=None, **kwargs):
        """Run the proposer; run.proposals maps each file in the output directory to its text."""
        with contextlib.ExitStack() as stack:
            out = out or stack.enter_context(tempfile.TemporaryDirectory())
            run = self.run_tool(
                propose_ontology_updates, reply(schema_zip(*types)), "--output-dir", out, **kwargs
            )
            run.proposals = {p.name: p.read_text() for p in sorted(Path(out).iterdir())}
        return run

    def test_new_types_alone_make_a_proposal(self):
        run = self.propose([*KNOWN, "AWS::S3::Vault", "AWS::New::Thing"])
        self.assertEqual(run.code, 0)
        self.assertIn("findings=true", run.files["out"])
        [proposal] = run.proposals.values()
        self.assertIn("- **S3** (classes now: `S3Bucket`)\n  - `AWS::S3::Vault`", proposal)
        self.assertIn("- **New** (classes now: none)\n  - `AWS::New::Thing`", proposal)
        self.assertNotIn("no longer lists", proposal)
        run.llm.assert_not_called()

    def test_a_withdrawn_type_with_a_class_makes_a_proposal(self):
        run = self.propose(set(MANY) - {BUCKET, "AWS::S3::StorageLens"}, snapshot=MANY_SNAPSHOT)
        self.assertIn("findings=true", run.files["out"])
        [proposal] = run.proposals.values()
        self.assertIn("## Modeled types CloudFormation no longer lists", proposal)
        self.assertIn(f"- `{BUCKET}` (class `S3Bucket`)", proposal)
        self.assertNotIn("StorageLens", proposal)
        self.assertNotIn("New CloudFormation resource types", proposal)

    def test_types_an_earlier_proposal_lists_are_not_proposed_again(self):
        types = (set(MANY) - {BUCKET}) | {"AWS::S3::Vault"}
        with tempfile.TemporaryDirectory() as out:
            first = self.propose(types, out, snapshot=MANY_SNAPSHOT, run="1")
            later = self.propose(types, out, snapshot=MANY_SNAPSHOT, run="2")
            rerun = self.propose(types, out, snapshot=MANY_SNAPSHOT, run="1")
            more = self.propose({*types, "AWS::New::Thing"}, out, snapshot=MANY_SNAPSHOT, run="3")
        [first_text] = first.proposals.values()
        self.assertIn("`AWS::S3::Vault`", first_text)
        self.assertIn(f"`{BUCKET}`", first_text)
        # A later run finds nothing it hasn't proposed, and opens no PR
        self.assertIn("findings=false", later.files["out"])
        self.assertEqual(later.proposals, first.proposals)
        # The same run again rewrites its own file in full
        self.assertIn("findings=true", rerun.files["out"])
        self.assertEqual(rerun.proposals, first.proposals)
        # A further new type is proposed by itself
        new_text = (more.proposals.keys() - first.proposals.keys()).pop()
        self.assertIn("`AWS::New::Thing`", more.proposals[new_text])
        self.assertNotIn("AWS::S3::", more.proposals[new_text])

    def test_only_the_cloudformation_sections_of_a_proposal_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "earlier.md").write_text(
                "## Example\n**Candidate classes:** `AWS::S3::Vault`\n"
                f"{propose_ontology_updates.NEW_TYPES_HEADING}\n  - `AWS::New::Thing`\n"
                f"{propose_ontology_updates.WITHDRAWN_TYPES_HEADING}\n- `{BUCKET}` (class `S3Bucket`)\n"
            )
            listed = propose_ontology_updates.already_proposed(Path(tmp), Path(tmp, "own.md"))
        self.assertEqual(
            listed,
            {
                propose_ontology_updates.NEW_TYPES_HEADING: {"AWS::New::Thing"},
                propose_ontology_updates.WITHDRAWN_TYPES_HEADING: {BUCKET},
            },
        )

    def test_nothing_new_makes_no_proposal(self):
        run = self.propose(KNOWN)
        self.assertEqual((run.code, run.proposals), (0, {}))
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
        [proposal] = run.proposals.values()
        self.assertIn("## Example", proposal)
        self.assertNotIn("New CloudFormation resource types", proposal)


if __name__ == "__main__":
    unittest.main(verbosity=2)
