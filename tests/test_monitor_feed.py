#!/usr/bin/env python3
"""Tests for how the monitoring tools handle the AWS What's New feed."""

import contextlib
import io
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import UTC, datetime
from email.utils import format_datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

from automation import schedule_monitoring
from tools import monitor_aws_changes, propose_ontology_updates

RSS = "<?xml version='1.0'?><rss version='2.0'><channel><title>What's New</title>{}</channel></rss>"
ITEM = "<item><title>Old news</title><link>https://example.com</link><description>d</description>{}</item>"
OLD_ITEM = ITEM.format("<pubDate>Mon, 06 Jan 2020 09:00:00 GMT</pubDate>")


def http_reply(body, status="200 OK", length=None):
    head = (
        f"HTTP/1.1 {status}\r\nContent-Length: {length or len(body)}\r\nConnection: close\r\n\r\n"
    )
    return (head + body).encode()


@contextlib.contextmanager
def serve(reply):
    """Serve one canned reply on a local port and yield its URL. None: accept, but never reply."""
    done = threading.Event()

    def handle():
        connection, _ = server.accept()
        with connection:
            connection.recv(65536)
            if reply is None:
                done.wait(10)
            else:
                connection.sendall(reply)

    with socket.create_server(("127.0.0.1", 0)) as server:
        thread = threading.Thread(target=handle, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.getsockname()[1]}/"
        finally:
            done.set()
            thread.join(5)


class TestFeedOutage(unittest.TestCase):
    """An unreadable What's New feed must fail the run, not look like a quiet week."""

    def run_tool(self, tool, url, *args):
        """Run a tool's main() on a feed URL; return its exit code, stdout, errors and files."""
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            tempfile.TemporaryDirectory() as tmp,
            contextlib.chdir(tmp),  # the tools write to ./monitoring
            mock.patch.object(tool, "setup_tool_logging"),  # it replaces the root log handlers
            mock.patch.object(monitor_aws_changes, "FEED_URL", url),
            mock.patch.object(monitor_aws_changes, "FEED_TIMEOUT", 0.3),
            mock.patch.object(sys, "argv", ["tool", *args]),
            mock.patch.dict(
                os.environ, {"OPENAI_API_KEY": "unused", "GITHUB_OUTPUT": "out", "no_proxy": "*"}
            ),
            self.assertLogs(level="INFO") as logs,
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            code = tool.main()
            wrote = sorted(p.name for p in Path(tmp).iterdir() if p.is_file())
        errors = stderr.getvalue() + "\n".join(logs.output)
        return code, stdout.getvalue(), errors, wrote

    def assert_fails(self, url):
        code, stdout, errors, wrote = self.run_tool(
            monitor_aws_changes, url, "--output", "report.json"
        )
        self.assertEqual((code, wrote), (1, []))
        self.assertIn("Could not read", errors)
        self.assertNotIn("No significant changes", stdout)

    def assert_proposal_fails(self, url):
        code, _, errors, wrote = self.run_tool(propose_ontology_updates, url)
        self.assertEqual((code, wrote), (1, []))
        self.assertIn("Could not read", errors)

    def test_unreadable_feed_fails_both_tools(self):
        feed = RSS.format(OLD_ITEM)
        replies = {
            "never replies": None,
            "drops the connection": b"",
            "garbage": b"hello\r\n\r\n",
            "cut off": http_reply(feed[:150], length=len(feed)),
            "server error": http_reply(feed, status="503 Service Unavailable"),
            "web page": http_reply("<html><p>Unavailable</p></html>"),
            "empty feed": http_reply(RSS.format("")),
            "no dates": http_reply(RSS.format(ITEM.format(""))),
        }
        for name, reply in replies.items():
            with self.subTest(feed=name, tool="monitor"), serve(reply) as url:
                self.assert_fails(url)
            with self.subTest(feed=name, tool="propose"), serve(reply) as url:
                self.assert_proposal_fails(url)

    def test_refused_connection_fails_both_tools(self):
        self.assert_fails("http://127.0.0.1:1/")
        self.assert_proposal_fails("http://127.0.0.1:1/")

    def test_quiet_week_still_succeeds(self):
        reply = http_reply(RSS.format(OLD_ITEM))
        with serve(reply) as url:
            code, stdout, _, _ = self.run_tool(monitor_aws_changes, url)
        self.assertEqual(code, 0)
        self.assertIn("No significant changes", stdout)
        nothing_new = {"new_types": [], "withdrawn_modeled_types": {}}
        with (
            serve(reply) as url,
            mock.patch.object(
                monitor_aws_changes.AWSChangeMonitor,
                "monitor_cloudformation_resources",
                return_value=nothing_new,
            ),
        ):
            code, _, _, wrote = self.run_tool(propose_ontology_updates, url)
        self.assertEqual((code, wrote), (0, ["out"]))  # wrote findings=false for the workflow

    def test_warns_when_feed_is_shorter_than_the_lookback(self):
        recent = ITEM.format(f"<pubDate>{format_datetime(datetime.now(UTC))}</pubDate>")
        for items, warns in ((recent, True), (recent + OLD_ITEM, False)):
            for actions in ("", "true"):
                with (
                    self.subTest(warns=warns, actions=actions),
                    mock.patch.dict(os.environ, {"GITHUB_ACTIONS": actions}),
                    serve(http_reply(RSS.format(items))) as url,
                ):
                    code, stdout, errors, _ = self.run_tool(monitor_aws_changes, url)
                    self.assertEqual(code, 0)
                    self.assertEqual("only goes back to" in errors, warns)
                    self.assertEqual("::warning::" in stdout, warns and bool(actions))

    def test_since_looks_back_to_the_last_run_plus_overlap(self):
        items = "".join(
            ITEM.format(f"<pubDate>{day} Dec 2026 {time} GMT</pubDate>").replace("Old news", title)
            for title, day, time in (
                ("before", "Mon, 28", "07:00:00"),
                ("overlap", "Mon, 28", "08:00:00"),
                ("after", "Tue, 29", "08:00:00"),
            )
        )
        for since in ("2026-12-28T19:38:00Z", "2026-12-28T12:38:00-07:00", "2026-12-28T19:38:00"):
            with (
                self.subTest(since=since),
                serve(http_reply(RSS.format(items))) as url,
                mock.patch.object(propose_ontology_updates, "build_prompt") as build_prompt,
                mock.patch.object(
                    propose_ontology_updates, "call_llm", return_value={"findings": []}
                ),
            ):
                code, _, errors, _ = self.run_tool(propose_ontology_updates, url, "--since", since)
                self.assertEqual(code, 0)
                titles = [change["title"] for change in build_prompt.call_args.args[0]]
                self.assertEqual(titles, ["overlap", "after"])
                self.assertNotIn("only goes back to", errors)


class TestWeeklyTaskNotifies(unittest.TestCase):
    """The scheduler's weekly task must say when it fails, whether the tool exits 1 or hangs."""

    def test_failure_sends_notification(self):
        outcomes = {
            "exits 1": {"return_value": mock.Mock(returncode=1, stderr="feed is down")},
            "hangs": {"side_effect": subprocess.TimeoutExpired("monitor", 600)},
        }
        for name, outcome in outcomes.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                scheduler = mock.Mock(config={"output_dirs": {"reports": tmp}}, project_root=tmp)
                with mock.patch.object(schedule_monitoring.subprocess, "run", **outcome):
                    schedule_monitoring.OntologyScheduler.weekly_report(scheduler)
                scheduler._send_notification.assert_called_once()
                self.assertIn("❌", scheduler._send_notification.call_args.kwargs["subject"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
