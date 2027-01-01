#!/usr/bin/env python3
"""
Agentic ontology-update monitor.

Checks the AWS "What's New" feed for services/features the ontology doesn't
cover yet, using an LLM (Claude, OpenAI or Meta) to triage against the PRD's declared scope, and lists the
CloudFormation resource types added since tools/cloudformation_types.json was updated, and the ones
with a class that AWS has withdrawn. A type that a proposal in the output directory already lists
is not listed again. Writes a
dated proposal document (never touches ontology/aws.ttl directly — proposed
classes are drafts for a human, or a future interactive session, to verify
and integrate with the same rigor as every other addition in this repo: real
ARN formats, domain/range checks, SHACL validation, tests).

Requires ANTHROPIC_API_KEY (Claude), OPENAI_API_KEY (OpenAI; model from OPENAI_MODEL, default
gpt-5.5) or MODEL_API_KEY (Meta's Model API; model from META_MODEL, default muse-spark-1.3). If
several are set, the first in that order is used, unless MONITOR_PROVIDER names one: claude,
openai or meta. Designed to run from .github/workflows/
ontology-monitor.yml on a schedule; exits 0 with no output file when nothing
new is found, so the workflow only opens a PR when there's something to review.
Exits 1 if the feed can't be read, so the run fails instead of looking like a quiet week.

Usage:
    python tools/propose_ontology_updates.py --days 8
    python tools/propose_ontology_updates.py --days 8 --output-dir docs/proposals
    python tools/propose_ontology_updates.py --since 2026-12-28T19:38:00Z  # the last run's start
    uv run --group monitor --env-file .env python tools/propose_ontology_updates.py  # key in .env
"""

import argparse
import json
import logging
import os
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from tools.monitor_aws_changes import AWSChangeMonitor  # noqa: E402
from utils import cloudformation  # noqa: E402
from utils.logging_config import setup_tool_logging  # noqa: E402

FINDINGS_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "service_name": {"type": "string"},
                    "is_new": {
                        "type": "boolean",
                        "description": "True only if this is a service or major feature area not "
                        "already listed in 'covered' or 'roadmap' below.",
                    },
                    "rationale": {"type": "string"},
                    "candidate_classes": {"type": "array", "items": {"type": "string"}},
                    "candidate_properties": {"type": "array", "items": {"type": "string"}},
                    "example_arn_format": {
                        "type": ["string", "null"],
                        "description": "A real AWS ARN format for this service, or null if the "
                        "service genuinely has no ARN-addressable resources.",
                    },
                    "source_link": {"type": "string"},
                },
                "required": [
                    "service_name",
                    "is_new",
                    "rationale",
                    "candidate_classes",
                    "candidate_properties",
                    "example_arn_format",
                    "source_link",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["findings"],
    "additionalProperties": False,
}


def extract_prd_scope(prd_text: str) -> tuple[str, str]:
    """Pull the §3 Scope and Future scope bullet lists out of the PRD as plain text."""
    scope_match = re.search(r"## 3\. Scope\s*\n(.*?)(?=### Future scope|## 4\.)", prd_text, re.S)
    roadmap_match = re.search(r"### Future scope.*?\n(.*?)(?=## 4\.)", prd_text, re.S)
    covered = scope_match.group(1).strip() if scope_match else ""
    roadmap = roadmap_match.group(1).strip() if roadmap_match else ""
    return covered, roadmap


def build_prompt(changes: list[dict], covered: str, roadmap: str) -> str:
    items = "\n".join(f"- {c['title']}: {c['description'][:300]} ({c['link']})" for c in changes)
    return f"""You are triaging AWS "What's New" announcements against an existing OWL ontology's coverage.

ALREADY COVERED (do not flag these as new):
{covered}

ON THE ROADMAP (already known gaps, not new discoveries):
{roadmap}

RECENT AWS ANNOUNCEMENTS:
{items}

For each announcement that represents a genuinely NEW AWS service or major feature area not
already listed above, propose ontology additions: a service_name, why it's new (rationale),
candidate OWL class names (PascalCase, matching this ontology's naming convention), candidate
object/datatype property names (camelCase), and a real AWS ARN format for the service if one
exists (arn:aws:... — set to null if the service has no ARN-addressable resources, e.g. it's a
sub-object or a purely account-level setting). Minor feature updates to already-covered services
are NOT new — set is_new to false for those, or omit them entirely. Be conservative: only flag
something as_new if you're confident it's a distinct service, not a feature of an existing one."""


def call_claude(prompt: str) -> dict:
    import anthropic

    client = anthropic.Anthropic()
    # fallbacks="default": if a safety classifier declines, the API re-runs the request on a
    # suitable fallback model within the same call instead of stopping with a refusal.
    response = client.beta.messages.create(
        model="claude-opus-5-5",
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={
            "effort": "medium",
            "format": {"type": "json_schema", "schema": FINDINGS_SCHEMA},
        },
        messages=[{"role": "user", "content": prompt}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError(f"Claude declined the request: {response.stop_details}")
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)


def call_openai(prompt: str) -> dict:
    from openai import OpenAI

    client = OpenAI()
    response = client.responses.create(
        model=os.getenv("OPENAI_MODEL") or "gpt-5.5",
        max_output_tokens=16000,
        input=prompt,
        text={
            "format": {
                "type": "json_schema",
                "name": "findings",
                "schema": FINDINGS_SCHEMA,
                "strict": True,
            }
        },
    )
    for item in response.output:
        for part in getattr(item, "content", None) or []:
            if part.type == "refusal":
                raise RuntimeError(f"OpenAI declined the request: {part.refusal}")
    if response.status != "completed":
        raise RuntimeError(f"OpenAI response {response.status}: {response.incomplete_details}")
    return json.loads(response.output_text)


META_BASE_URL = "https://api.meta.ai/v1"


def call_meta(prompt: str) -> dict:
    """Ask a Muse model through Meta's Model API, which takes OpenAI's Chat Completions requests.

    Chat Completions, not Responses as for OpenAI: it is the one Meta documents in full for
    structured output (https://dev.meta.ai/docs/structured-output). The key and the address are
    passed explicitly, because the SDK would otherwise read OPENAI_API_KEY and OPENAI_BASE_URL.
    """
    from openai import OpenAI

    client = OpenAI(base_url=META_BASE_URL, api_key=os.environ["MODEL_API_KEY"])
    response = client.chat.completions.create(
        model=os.getenv("META_MODEL") or "muse-spark-1.3",
        max_completion_tokens=16000,
        messages=[{"role": "user", "content": prompt}],
        # No "strict": Meta constrains the output to the schema either way, and strict only adds a
        # check of the schema itself, whose rules for a "string or null" type are not documented.
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "findings", "schema": FINDINGS_SCHEMA},
        },
    )
    choice = response.choices[0]
    if getattr(choice.message, "refusal", None):
        raise RuntimeError(f"Meta declined the request: {choice.message.refusal}")
    if choice.finish_reason != "stop":
        raise RuntimeError(f"Meta response ended with {choice.finish_reason!r}, not a full answer")
    return json.loads(choice.message.content or "")


# Each provider's key variable, in the order they are tried when MONITOR_PROVIDER is not set.
PROVIDER_KEYS = {
    "claude": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "meta": "MODEL_API_KEY",
}


def provider() -> str:
    """The LLM provider to use: MONITOR_PROVIDER if it is set, else the first whose key is set.

    Raises ValueError when no provider can be used, and never falls back from a named provider
    to another: a run with a missing or wrong key fails instead of quietly spending on another.
    """
    named = (os.getenv("MONITOR_PROVIDER") or "").strip().lower()
    if named:
        if named not in PROVIDER_KEYS:
            raise ValueError(
                f"MONITOR_PROVIDER is {named!r}; it must be one of {', '.join(PROVIDER_KEYS)}"
            )
        if not os.getenv(PROVIDER_KEYS[named]):
            raise ValueError(f"MONITOR_PROVIDER is {named}, but {PROVIDER_KEYS[named]} is not set")
        return named
    for name, key in PROVIDER_KEYS.items():
        if os.getenv(key):
            return name
    raise ValueError(f"None of {', '.join(PROVIDER_KEYS.values())} is set")


def check_findings(result: object) -> dict:
    """Return the LLM's answer if it has the shape of FINDINGS_SCHEMA, else raise RuntimeError."""
    required = FINDINGS_SCHEMA["properties"]["findings"]["items"]["required"]
    findings = result.get("findings") if isinstance(result, dict) else None
    if not isinstance(findings, list):
        raise RuntimeError("The LLM's answer has no list of findings")
    for finding in findings:
        missing = [k for k in required if not isinstance(finding, dict) or k not in finding]
        if missing:
            raise RuntimeError(f"A finding in the LLM's answer lacks {', '.join(missing)}")
    return result


def call_llm(prompt: str) -> dict:
    """Ask the provider that provider() chooses, and check the shape of its answer."""
    name = provider()
    logging.info("Triaging announcements with %s", name)
    call = {"claude": call_claude, "openai": call_openai, "meta": call_meta}[name]
    return check_findings(call(prompt))


def proposal_id() -> str:
    """Identify this run's proposal: the date, plus the GitHub Actions run number and attempt.

    The workflow names the proposal file, branch and PR after it, so no two runs (two on the same
    day, or a re-run) produce conflicting PRs. Outside Actions it is just the date.
    """
    date_str = datetime.now().strftime("%Y-%m-%d")
    run = os.getenv("GITHUB_RUN_NUMBER")
    if not run:
        return date_str
    return f"{date_str}-run{run}-{os.getenv('GITHUB_RUN_ATTEMPT') or '1'}"


NEW_TYPES_HEADING = "## New CloudFormation resource types"
WITHDRAWN_TYPES_HEADING = "## Modeled types CloudFormation no longer lists"


def proposal_file(output_dir: Path, pid: str) -> Path:
    return output_dir / f"{pid}-monitor-findings.md"


def already_proposed(output_dir: Path, own_file: Path) -> dict[str, set[str]]:
    """The CloudFormation types that earlier proposals in output_dir list, under each heading.

    The workflow puts the files of open proposal PRs there before this runs, beside the merged ones.
    own_file, which this run writes, is left out, so running again rewrites it in full.
    """
    listed = {NEW_TYPES_HEADING: set(), WITHDRAWN_TYPES_HEADING: set()}
    for path in sorted(output_dir.glob("*.md")):
        if path == own_file:
            continue
        heading = None
        for line in path.read_text().splitlines():
            if line.startswith("## "):
                heading = line.strip()
            elif heading in listed:
                listed[heading].update(re.findall(r"`(AWS::\w+::\w+)`", line))
    return listed


def cloudformation_section(new_types: list[str], withdrawn: dict, known: dict) -> list[str]:
    """Markdown lines listing the new CloudFormation types with the classes near them, and the
    withdrawn types (type -> class) that the ontology models."""
    lines = []
    if new_types:
        lines += [
            NEW_TYPES_HEADING,
            "",
            "CloudFormation publishes these types, and `tools/cloudformation_types.json` doesn't list",
            "them yet. They come from AWS's list, not from the LLM. Once reviewed, run",
            "`python tools/monitor_aws_changes.py --source cloudformation --update-snapshot`, and in",
            "that file set the class of each type the ontology models. Later proposals don't repeat a",
            "type that a proposal file already lists.",
            "",
        ]
        classes: dict[str, set] = {}
        for name, class_name in known.items():
            if class_name:
                classes.setdefault(cloudformation.service_of(name), set()).add(class_name)
        for service, names in cloudformation.by_service(new_types).items():
            modeled = ", ".join(f"`{c}`" for c in sorted(classes.get(service, ()))) or "none"
            lines.append(f"- **{service}** (classes now: {modeled})")
            lines.extend(f"  - `{name}`" for name in names)
        lines.append("")
    if withdrawn:
        lines += [
            WITHDRAWN_TYPES_HEADING,
            "",
            "The ontology has a class for each of these types, and AWS's list no longer has them.",
            "Check whether AWS has retired the resource and the class should be deprecated.",
            "`--update-snapshot` keeps the class under `withdrawn` in",
            "`tools/cloudformation_types.json`, and restores it if AWS lists the type again.",
            "",
        ]
        lines.extend(f"- `{name}` (class `{withdrawn[name]}`)" for name in sorted(withdrawn))
        lines.append("")
    return lines


def write_proposal(
    findings: list[dict], output_dir: Path, pid: str, cloudformation_lines: list[str] | None = None
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = proposal_file(output_dir, pid)

    lines = [
        f"# Ontology Coverage Proposal — {pid}",
        "",
        'Generated by `tools/propose_ontology_updates.py` from the AWS "What\'s New" feed and',
        "CloudFormation's published resource types.",
        "These are draft proposals only — no ontology files were modified. Each candidate class",
        "and property needs the same verification as every other addition in this repo: check the",
        "ARN format is real, confirm domain/range, add example instances, run the test suite and",
        "SHACL validation before merging into `ontology/aws.ttl`.",
        "",
    ]
    for f in findings:
        lines.append(f"## {f['service_name']}")
        lines.append("")
        lines.append(f"**Why it's new:** {f['rationale']}")
        lines.append("")
        lines.append(f"**Source:** {f['source_link']}")
        lines.append("")
        if f["candidate_classes"]:
            lines.append(
                "**Candidate classes:** " + ", ".join(f"`{c}`" for c in f["candidate_classes"])
            )
        if f["candidate_properties"]:
            lines.append(
                "**Candidate properties:** "
                + ", ".join(f"`{p}`" for p in f["candidate_properties"])
            )
        arn = f["example_arn_format"]
        lines.append(
            f"**Example ARN format:** {'`' + arn + '`' if arn else 'None (verify before assuming)'}"
        )
        lines.append("")

    lines.extend(cloudformation_lines or [])
    out_path.write_text("\n".join(lines))
    return out_path


def set_github_output(name: str, value: str) -> None:
    gh_output = os.getenv("GITHUB_OUTPUT")
    if gh_output:
        with open(gh_output, "a") as fh:
            fh.write(f"{name}={value}\n")


# Announcements can be posted later than the time they're dated, so look back a little further.
SINCE_OVERLAP = timedelta(hours=12)


def utc_time(text: str) -> datetime:
    """Parse an ISO 8601 time to a naive UTC datetime, like the feed's dates."""
    time = datetime.fromisoformat(text)
    return (time.astimezone(UTC) if time.tzinfo else time).replace(tzinfo=None)


def main() -> int:
    parser = argparse.ArgumentParser(description="Propose ontology updates from AWS feed changes")
    window = parser.add_mutually_exclusive_group()
    window.add_argument("--days", type=int, default=8, help="Lookback window in days")
    window.add_argument(
        "--since",
        type=utc_time,
        help="Look back to this ISO 8601 time (UTC unless it has an offset), plus 12 hours' overlap",
    )
    parser.add_argument(
        "--output-dir", default="docs/proposals", help="Directory for the proposal document"
    )
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    setup_tool_logging("propose_ontology_updates", args.verbose)

    try:
        provider()  # before anything is downloaded
    except ValueError as e:
        logging.error("%s", e)
        return 1

    monitor = AWSChangeMonitor()
    try:
        since = args.since - SINCE_OVERLAP if args.since else None
        changes = monitor.monitor_whats_new(days=args.days, since=since)
    except RuntimeError as e:
        logging.error("%s", e)
        return 1
    try:
        coverage = monitor.monitor_cloudformation_resources()
    except RuntimeError as e:
        logging.error("%s", e)
        return 1
    output_dir = project_root / args.output_dir
    pid = proposal_id()
    proposed = already_proposed(output_dir, proposal_file(output_dir, pid))
    new_types = [n for n in coverage["new_types"] if n not in proposed[NEW_TYPES_HEADING]]
    withdrawn = {
        name: class_name
        for name, class_name in coverage["withdrawn_modeled_types"].items()
        if name not in proposed[WITHDRAWN_TYPES_HEADING]
    }
    skipped = len(coverage["new_types"]) - len(new_types)
    skipped += len(coverage["withdrawn_modeled_types"]) - len(withdrawn)
    if skipped:
        logging.info(
            "%d CloudFormation type(s) are already in a proposal in %s", skipped, output_dir
        )

    new_findings = []
    if changes:
        prd_text = (project_root / "docs" / "PRD.md").read_text()
        covered, roadmap = extract_prd_scope(prd_text)
        result = call_llm(build_prompt(changes, covered, roadmap))
        new_findings = [f for f in result["findings"] if f["is_new"]]

    if not new_findings and not new_types and not withdrawn:
        logging.info(
            "Nothing new among %d announcements and CloudFormation's resource types", len(changes)
        )
        set_github_output("findings", "false")
        return 0

    cloudformation_lines = cloudformation_section(
        new_types, withdrawn, cloudformation.load_snapshot()["types"]
    )
    out_path = write_proposal(new_findings, output_dir, pid, cloudformation_lines)
    logging.info(
        "Wrote %d finding(s), %d new and %d withdrawn CloudFormation type(s) to %s",
        len(new_findings),
        len(new_types),
        len(withdrawn),
        out_path,
    )
    set_github_output("findings", "true")
    set_github_output("proposal_path", str(out_path))
    set_github_output("proposal_id", pid)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
