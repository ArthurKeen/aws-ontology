#!/usr/bin/env python3
"""
AWS Change Monitoring Tool

Monitors various AWS sources for changes that might affect the ontology:
- AWS What's New RSS feed
- CloudFormation resource types, compared with tools/cloudformation_types.json
- API documentation changes (not implemented)
- Service announcements

Usage:
    python tools/monitor_aws_changes.py --source whats-new --days 7
    python tools/monitor_aws_changes.py --source cloudformation
    python tools/monitor_aws_changes.py --source cloudformation --update-snapshot
    python tools/monitor_aws_changes.py --source all --output report.json
"""

import http.client
import json
import logging
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import feedparser

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from utils import cloudformation
from utils.cli_common import create_base_parser, handle_keyboard_interrupt
from utils.logging_config import setup_tool_logging

FEED_URL = "https://aws.amazon.com/new/feed/"
FEED_TIMEOUT = 30  # seconds without a reply; feedparser's own fetch has no timeout

# Sources that run but don't check AWS yet; reports list them under "not_checked".
PLACEHOLDER_SOURCES = ("api-docs",)


class AWSChangeMonitor:
    """Monitor AWS changes from various sources."""

    def __init__(self, output_dir: str = "monitoring"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)

        # Core services to monitor (from PRD scope)
        self.core_services = {
            "ec2",
            "lambda",
            "s3",
            "ebs",
            "rds",
            "vpc",
            "iam",
            "dynamodb",
            "cloudwatch",
            "cloudtrail",
            "aurora",
        }

        # Service aliases and variations
        self.service_aliases = {
            "elastic compute cloud": "ec2",
            "simple storage service": "s3",
            "elastic block store": "ebs",
            "relational database service": "rds",
            "virtual private cloud": "vpc",
            "identity and access management": "iam",
            "amazon aurora": "aurora",
        }

    def monitor_whats_new(self, days: int = 7, since: datetime | None = None) -> list[dict]:
        """Monitor AWS What's New RSS feed for changes in the last `days`, or after `since` (UTC).

        Raises RuntimeError if the feed can't be read, so an outage isn't mistaken for a quiet week.
        """
        cutoff_date = since or datetime.now() - timedelta(days=days)
        logging.info(f"Monitoring AWS What's New since {cutoff_date:%Y-%m-%d %H:%M}...")

        request = urllib.request.Request(FEED_URL, headers={"User-Agent": feedparser.USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=FEED_TIMEOUT) as response:
                feed = feedparser.parse(response.read())
        except (OSError, http.client.HTTPException) as e:
            raise RuntimeError(f"Could not read the AWS What's New feed at {FEED_URL}: {e}") from e

        # The feed always lists the latest announcements, however old, so if there are none with a
        # date, this isn't the feed we expect. feedparser doesn't raise for that.
        dates = [e.published_parsed for e in feed.entries if e.get("published_parsed")]
        if not dates:
            reason = feed.get("bozo_exception") or f"{len(feed.entries)} entries, none with a date"
            raise RuntimeError(f"Could not read the AWS What's New feed at {FEED_URL}: {reason}")

        recent_changes = []

        # The feed drops its oldest announcements as new ones arrive.
        oldest = datetime(*min(dates)[:6])
        if oldest > cutoff_date:
            warning = (
                f"The feed only goes back to {oldest:%Y-%m-%d %H:%M}, not {cutoff_date:%Y-%m-%d %H:%M}: "
                "older announcements may be missed. Check https://aws.amazon.com/new/"
            )
            logging.warning(warning)
            if os.getenv("GITHUB_ACTIONS"):
                print(f"::warning::{warning}")  # shows on the workflow run's page

        for entry in feed.entries:
            # Parse entry date; feedparser sets published_parsed to None for
            # malformed/missing dates rather than raising.
            if not entry.get("published_parsed"):
                continue
            entry_date = datetime(*entry.published_parsed[:6])

            if entry_date < cutoff_date:
                continue

            # Extract relevant information
            change = {
                "title": entry.title,
                "description": entry.summary,
                "link": entry.link,
                "published": entry_date.isoformat(),
                "services": self._extract_services(entry.title + " " + entry.summary),
                "priority": self._assess_priority(entry.title, entry.summary),
                "source": "whats-new",
            }

            recent_changes.append(change)

        logging.info(f"Found {len(recent_changes)} recent changes")
        return recent_changes

    def monitor_cloudformation_resources(self, update_snapshot: bool = False) -> dict:
        """Compare the resource types CloudFormation publishes with the ontology's coverage.

        Raises RuntimeError if the list can't be read. With update_snapshot, records the current
        types in tools/cloudformation_types.json; new ones are added without a class, and a
        withdrawn one that has a class keeps it under "withdrawn".
        """
        logging.info("Comparing CloudFormation resource types with the ontology...")
        snapshot = cloudformation.load_snapshot()
        current = cloudformation.fetch_types(snapshot["types"])
        result = cloudformation.compare(current, snapshot)
        logging.info(
            "%d new and %d withdrawn CloudFormation resource types",
            len(result["new_types"]),
            len(result["withdrawn_types"]),
        )
        for name, class_name in result["withdrawn_modeled_types"].items():
            logging.warning("CloudFormation no longer lists %s, modeled by %s", name, class_name)
        if update_snapshot:
            cloudformation.save_snapshot(current, snapshot)
        return result

    @staticmethod
    def cloudformation_changes(result: dict) -> list[dict]:
        """One change per service with new or withdrawn resource types."""
        return [
            {
                "title": f"CloudFormation {verb} {service}: "
                + ", ".join(name.split("::", 2)[2] for name in names),
                "resource_types": names,
                "services": [service],
                "priority": "medium",
                "source": "cloudformation",
            }
            for verb, key in (("added to", "new_types"), ("withdrew from", "withdrawn_types"))
            for service, names in cloudformation.by_service(result[key]).items()
        ]

    def monitor_api_docs(self, services: list[str] = None) -> list[dict]:
        """Monitor AWS API documentation for changes (placeholder: always returns no changes)."""
        # An actual implementation would require web scraping or API access to AWS documentation
        logging.warning(
            "API documentation monitoring is not implemented; not checked: %s",
            ", ".join(sorted(services or self.core_services)),
        )
        return []

    def generate_report(
        self,
        changes: list[dict],
        output_file: str = None,
        not_checked: list[str] = None,
        coverage: dict = None,
    ) -> str:
        """Generate a comprehensive change report."""
        if output_file is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = str(self.output_dir / f"aws_changes_{timestamp}.json")

        # Categorize changes
        report = {
            "generated_at": datetime.now().isoformat(),
            "total_changes": len(changes),
            "changes_by_priority": {},
            "changes_by_service": {},
            "changes_by_source": {},
            "not_checked": not_checked or [],
            "high_priority_summary": [],
            "all_changes": changes,
        }
        if coverage:
            report["cloudformation_coverage"] = coverage

        # Analyze changes
        for change in changes:
            # By priority
            priority = change.get("priority", "medium")
            if priority not in report["changes_by_priority"]:
                report["changes_by_priority"][priority] = 0
            report["changes_by_priority"][priority] += 1

            # By service
            services = change.get("services", [])
            for service in services:
                if service not in report["changes_by_service"]:
                    report["changes_by_service"][service] = 0
                report["changes_by_service"][service] += 1

            # By source
            source = change.get("source", "unknown")
            if source not in report["changes_by_source"]:
                report["changes_by_source"][source] = 0
            report["changes_by_source"][source] += 1

            # High priority summary
            if priority == "high":
                summary = {
                    "title": change.get("title", "Unknown"),
                    "services": services,
                    "link": change.get("link", ""),
                }
                report["high_priority_summary"].append(summary)

        # Save report
        with open(output_file, "w") as f:
            json.dump(report, f, indent=2)

        logging.info(f"Report saved to: {output_file}")
        return output_file

    def print_summary(self, changes: list[dict]):
        """Print a summary of detected changes."""
        if not changes:
            print("✅ No significant changes detected")
            return

        print(f"\n📊 Change Summary ({len(changes)} total)")
        print("=" * 50)

        # Group by priority
        by_priority = {}
        by_service = {}

        for change in changes:
            priority = change.get("priority", "medium")
            services = change.get("services", [])

            if priority not in by_priority:
                by_priority[priority] = []
            by_priority[priority].append(change)

            for service in services:
                if service not in by_service:
                    by_service[service] = []
                by_service[service].append(change)

        # Print by priority
        for priority in ["high", "medium", "low"]:
            if priority in by_priority:
                print(f"\n{priority.upper()} Priority ({len(by_priority[priority])} items):")
                for change in by_priority[priority][:3]:  # Show top 3
                    title = change.get("title", "Unknown")[:80]
                    services = ", ".join(change.get("services", []))
                    print(f"  • {title}")
                    if services:
                        print(f"    Services: {services}")

        # Print by affected service
        if by_service:
            print("\nAffected Services:")
            for service, service_changes in sorted(by_service.items()):
                print(f"  • {service}: {len(service_changes)} changes")

    def print_coverage(self, coverage: dict):
        """Print how much of CloudFormation's list the ontology covers."""
        gaps = coverage["services_without_classes"]
        print("\nCloudFormation coverage:")
        print(f"  • {coverage['covered_types']} of {coverage['total_types']} resource types")
        print(
            f"  • {coverage['covered_services']} of {coverage['total_services']} services have "
            "at least one class"
        )
        if gaps:
            print(f"  • Largest services with none: {', '.join(gaps[:10])}")

    def _extract_services(self, text: str) -> list[str]:
        """Extract AWS service names from text."""
        text_lower = text.lower()
        services = set()

        # Direct service name matching
        for service in self.core_services:
            if service in text_lower:
                services.add(service)

        # Service alias matching
        for alias, service in self.service_aliases.items():
            if alias in text_lower:
                services.add(service)

        # Pattern-based matching
        service_patterns = {
            r"\bec2\b": "ec2",
            r"\bs3\b": "s3",
            r"\biam\b": "iam",
            r"\bvpc\b": "vpc",
            r"\brds\b": "rds",
            r"\bebs\b": "ebs",
            r"\blambda\b": "lambda",
            r"\bcloudwatch\b": "cloudwatch",
            r"\bcloudtrail\b": "cloudtrail",
            r"\bdynamodb\b": "dynamodb",
        }

        for pattern, service in service_patterns.items():
            if re.search(pattern, text_lower):
                services.add(service)

        return list(services)

    def _assess_priority(self, title: str, description: str) -> str:
        """Assess the priority of a change based on content."""
        text = (title + " " + description).lower()

        # High priority keywords
        high_priority_keywords = [
            "security",
            "compliance",
            "deprecat",
            "breaking",
            "critical",
            "policy",
            "permission",
            "access",
            "authentication",
            "authorization",
            "new service",
            "general availability",
        ]

        # Medium priority keywords
        medium_priority_keywords = [
            "enhancement",
            "feature",
            "support",
            "integration",
            "update",
            "improve",
            "launch",
            "preview",
        ]

        # Check for high priority
        for keyword in high_priority_keywords:
            if keyword in text:
                return "high"

        # Check for medium priority
        for keyword in medium_priority_keywords:
            if keyword in text:
                return "medium"

        return "low"


@handle_keyboard_interrupt
def main():
    """Main function."""
    parser = create_base_parser(
        "monitor_aws_changes", "Monitor AWS changes for ontology updates", version="0.4.0"
    )

    parser.add_argument(
        "--source",
        choices=["whats-new", "cloudformation", "api-docs", "all"],
        default="whats-new",
        help="Source to monitor",
    )
    parser.add_argument(
        "--days", type=int, default=7, help="Number of days to look back (for whats-new)"
    )
    parser.add_argument("--services", nargs="+", help="Specific services to monitor (for api-docs)")
    parser.add_argument("--output", help="Output file for detailed report")
    parser.add_argument(
        "--update-snapshot",
        action="store_true",
        help="Record the current resource types in tools/cloudformation_types.json "
        "(for cloudformation)",
    )

    args = parser.parse_args()
    if args.update_snapshot and args.source not in ("cloudformation", "all"):
        parser.error("--update-snapshot needs --source cloudformation or all")

    # Set up logging
    setup_tool_logging("monitor_aws_changes", args.verbose)

    monitor = AWSChangeMonitor()
    all_changes = []
    coverage = None

    try:
        if args.source in ["whats-new", "all"]:
            changes = monitor.monitor_whats_new(args.days)
            all_changes.extend(changes)

        if args.source in ["cloudformation", "all"]:
            coverage = monitor.monitor_cloudformation_resources(args.update_snapshot)
            all_changes.extend(monitor.cloudformation_changes(coverage))

        if args.source in ["api-docs", "all"]:
            api_changes = monitor.monitor_api_docs(args.services)
            all_changes.extend(api_changes)

        # Generate report
        if args.output:
            not_checked = [s for s in PLACEHOLDER_SOURCES if args.source in (s, "all")]
            monitor.generate_report(all_changes, args.output, not_checked, coverage)

        # Print summary. A placeholder source alone checks nothing, so finding nothing is not
        # "no significant changes".
        if not args.quiet and (all_changes or args.source not in PLACEHOLDER_SOURCES):
            monitor.print_summary(all_changes)
        if not args.quiet and coverage:
            monitor.print_coverage(coverage)

    except Exception as e:
        print(f"❌ Error during monitoring: {e}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    exit(main())
