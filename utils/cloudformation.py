"""Compare CloudFormation's published resource types with the ontology.

AWS publishes the schema of every CloudFormation resource type as one zip file per region:
https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/resource-type-schemas.html

SNAPSHOT_FILE lists the types AWS published when it was last updated, each with the ontology class
that models it, or null when none does. A type AWS publishes that isn't in the snapshot is new.
Its "withdrawn" entry keeps the class of each type that AWS has stopped listing.
"""

import http.client
import io
import json
import re
import urllib.request
import zipfile
import zlib
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_URL = "https://schema.cloudformation.us-east-1.amazonaws.com/CloudformationSchema.zip"
SCHEMA_TIMEOUT = 60  # seconds without a reply
SNAPSHOT_FILE = Path(__file__).parent.parent / "tools" / "cloudformation_types.json"
TYPE_NAME = re.compile(r"AWS::\w+::\w+", re.ASCII)
# A download must have this share of the known types. AWS withdraws a few types at a time, so a
# list that lacks more of them is taken to be incomplete.
MIN_KNOWN_SHARE = 0.95


def service_of(type_name: str) -> str:
    """AWS::S3::Bucket -> S3."""
    return type_name.split("::")[1]


def by_service(type_names) -> dict[str, list[str]]:
    grouped = defaultdict(list)
    for name in sorted(type_names):
        grouped[service_of(name)].append(name)
    return dict(grouped)


def load_snapshot(path: Path = SNAPSHOT_FILE) -> dict:
    return json.loads(path.read_text())


def save_snapshot(current: set[str], snapshot: dict, path: Path = SNAPSHOT_FILE) -> None:
    """Record the current types. Known types keep their class; new ones start with none.

    A type AWS no longer lists is dropped, unless it has a class. That one moves to "withdrawn",
    and gets its class back if AWS lists the type again.
    """
    known = snapshot["types"]
    classes = {**snapshot.get("withdrawn", {}), **{n: c for n, c in known.items() if c}}
    updated = {
        "source": SCHEMA_URL,
        "read_on": datetime.now(UTC).strftime("%Y-%m-%d"),
        "types": {name: classes.get(name) for name in sorted(current)},
        "withdrawn": {name: classes[name] for name in sorted(classes.keys() - current)},
    }
    path.write_text(json.dumps(updated, indent=2) + "\n")


def fetch_types(known: dict) -> set[str]:
    """Download the resource types AWS publishes now.

    Raises RuntimeError if the list can't be read, has a name that isn't a resource type's, or
    lacks more than a twentieth of the known types, so an outage or a partial file isn't mistaken
    for "nothing new" or for AWS withdrawing types.
    """
    request = urllib.request.Request(SCHEMA_URL, headers={"User-Agent": "ontology-monitor"})
    try:
        with urllib.request.urlopen(request, timeout=SCHEMA_TIMEOUT) as response:
            archive = zipfile.ZipFile(io.BytesIO(response.read()))
        names = {
            json.loads(archive.read(entry))["typeName"]
            for entry in archive.namelist()
            if entry.endswith(".json")
        }
    except (
        OSError,
        http.client.HTTPException,
        zipfile.BadZipFile,
        zlib.error,
        ValueError,
        KeyError,
        TypeError,
    ) as e:
        raise RuntimeError(
            f"Could not read the CloudFormation resource types at {SCHEMA_URL}: {e!r}"
        ) from e

    # Other publishers' types, such as Alexa::ASK::Skill, are left out.
    current = {name for name in names if isinstance(name, str) and name.startswith("AWS::")}
    malformed = sorted(
        repr(name)[:60]
        for name in names
        if not isinstance(name, str) or (name in current and not TYPE_NAME.fullmatch(name))
    )
    if malformed:
        raise RuntimeError(
            f"The CloudFormation list at {SCHEMA_URL} has names that aren't resource types: "
            + ", ".join(malformed[:5])
        )
    present = len(current & known.keys())
    if not current or present < len(known) * MIN_KNOWN_SHARE:
        raise RuntimeError(
            f"The CloudFormation list at {SCHEMA_URL} looks incomplete: it has {len(current)} AWS "
            f"types, and only {present} of the {len(known)} known ones. If AWS has really "
            f"withdrawn that many, remove them from {SNAPSHOT_FILE.name} by hand"
        )
    return current


def compare(current: set[str], snapshot: dict) -> dict:
    """What changed since the snapshot, and how much of the current list the ontology covers."""
    known = snapshot["types"]
    services = by_service(current)
    uncovered = by_service(name for name in current if not known.get(name))
    return {
        "source": SCHEMA_URL,
        "compared_with_snapshot_of": snapshot["read_on"],
        "new_types": sorted(current - known.keys()),
        "withdrawn_types": sorted(known.keys() - current),
        # Withdrawn types that the ontology has a class for, with that class
        "withdrawn_modeled_types": {
            name: known[name] for name in sorted(known.keys() - current) if known[name]
        },
        "total_types": len(current),
        "covered_types": sum(1 for name in current if known.get(name)),
        "total_services": len(services),
        "covered_services": sum(
            1 for service, names in services.items() if len(uncovered.get(service, [])) < len(names)
        ),
        # Services where no type has a class, those with the most types first
        "services_without_classes": sorted(
            (service for service, names in services.items() if uncovered.get(service) == names),
            key=lambda service: (-len(services[service]), service),
        ),
        "uncovered_types": uncovered,
    }


def check() -> dict:
    """Download the current types and compare them with the snapshot."""
    snapshot = load_snapshot()
    return compare(fetch_types(snapshot["types"]), snapshot)
