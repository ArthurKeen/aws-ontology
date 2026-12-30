"""Compare CloudFormation's published resource types with the ontology.

AWS publishes the schema of every CloudFormation resource type as one zip file per region:
https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/resource-type-schemas.html

SNAPSHOT_FILE lists the types AWS published when it was last updated, each with the ontology class
that models it, or null when none does. A type AWS publishes that isn't in the snapshot is new.
"""

import http.client
import io
import json
import urllib.request
import zipfile
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_URL = "https://schema.cloudformation.us-east-1.amazonaws.com/CloudformationSchema.zip"
SCHEMA_TIMEOUT = 60  # seconds without a reply
SNAPSHOT_FILE = Path(__file__).parent.parent / "tools" / "cloudformation_types.json"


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
    """Record the current types. Known types keep their class; new ones start with none."""
    known = snapshot["types"]
    updated = {
        "source": SCHEMA_URL,
        "read_on": datetime.now(UTC).strftime("%Y-%m-%d"),
        "types": {name: known.get(name) for name in sorted(current)},
    }
    path.write_text(json.dumps(updated, indent=2) + "\n")


def fetch_types(known: dict) -> set[str]:
    """Download the resource types AWS publishes now.

    Raises RuntimeError if the list can't be read, or lacks most of the known types, so an outage
    or a partial file isn't mistaken for "nothing new" or for AWS withdrawing types.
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
        ValueError,
        KeyError,
        TypeError,
    ) as e:
        raise RuntimeError(
            f"Could not read the CloudFormation resource types at {SCHEMA_URL}: {e!r}"
        ) from e

    current = {name for name in names if name.startswith("AWS::")}
    if not current or len(current & known.keys()) < len(known) / 2:
        raise RuntimeError(
            f"The CloudFormation list at {SCHEMA_URL} looks incomplete: it has {len(current)} AWS "
            f"types, and only {len(current & known.keys())} of the {len(known)} known ones"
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
