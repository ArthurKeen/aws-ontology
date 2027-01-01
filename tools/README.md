# AWS Ontology Tools

This directory contains utilities for working with the AWS Ontology in various formats and performing quality assurance tasks.

## Format Synchronization: `sync_formats.py`

Maintains synchronization between the RDF/XML (`aws.owl`) and Turtle (`aws.ttl`) serializations of
the ontology. `aws.ttl` is the editing source; `aws.owl` is generated from it.

### Usage

```bash
# Check if formats are synchronized
python tools/sync_formats.py check

# Regenerate aws.owl from aws.ttl (the normal direction)
python tools/sync_formats.py ttl-to-owl

# Overwrite aws.ttl from aws.owl. This drops the comments in aws.ttl.
python tools/sync_formats.py owl-to-ttl

# Check, and if they differ, ask which file to use as the source
python tools/sync_formats.py sync
```

### Features

- **Bidirectional conversion** between RDF/XML and Turtle
- **Semantic equivalence checking** to ensure no data loss
- **Deterministic RDF/XML output**, so `aws.owl` changes only where the ontology does
- **Integration with Git hooks** for pre-commit validation

## ArangoDB Import: `import_to_arangodb.py`

Imports the ontology and its examples into ArangoDB with ArangoRDF, as a property graph (`pgt`, the
default), a labeled property graph (`lpg`) or an RDF-topology graph (`rpt`). Needs
`ARANGO_PASSWORD`. See the [ArangoDB Integration Guide](../docs/ARANGODB_INTEGRATION.md).

```bash
python tools/import_to_arangodb.py --database aws_ontology --test-queries
```

## Ontology Coverage Monitor: `propose_ontology_updates.py`

Uses an LLM to compare AWS "What's New" announcements with the scope in the PRD, and writes
proposed additions to `docs/proposals/` for human review. It never edits the ontology. The
[ontology-monitor workflow](../.github/workflows/ontology-monitor.yml) runs it twice a week. Needs an
OpenAI, Anthropic or Meta API key: see [Environment Variables](../docs/ENVIRONMENT_VARIABLES.md).

```bash
uv run --group monitor --env-file .env python tools/propose_ontology_updates.py --days 8
```

The proposal also lists newly published CloudFormation resource types: see
[CloudFormation coverage](#cloudformation-coverage).

## Git Hooks: `setup_git_hooks.py`

Installs the pre-commit hook in `.githooks/`, which blocks a commit when `aws.owl` and `aws.ttl`
differ. Run it with `make setup-hooks`.

## AWS Change Monitoring: `monitor_aws_changes.py`

Lists recent AWS changes that might affect the ontology. Needs no API key.

### Usage

```bash
# Announcements from the last 7 days
python tools/monitor_aws_changes.py --source whats-new --days 7

# Save results to file
python tools/monitor_aws_changes.py --source whats-new --output changes.json
```

### Features

- **RSS feed monitoring** for AWS service updates
- **Change detection** and priority classification
- **JSON reports** with `--output`

### CloudFormation coverage

`--source cloudformation` downloads the
[resource types AWS publishes](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/resource-type-schemas.html)
for us-east-1 and compares them with `cloudformation_types.json`. That file lists every known type with
the ontology class that models it, or `null`. The command reports types added or withdrawn since the
file was updated, and how much of the list the ontology covers. With `--update-snapshot`, a withdrawn
type that has a class keeps it under `withdrawn`, and gets it back if AWS lists the type again.

```bash
# Compare; the JSON report lists every uncovered type by service
python tools/monitor_aws_changes.py --source cloudformation --output coverage.json

# After reviewing new types, record them
python tools/monitor_aws_changes.py --source cloudformation --update-snapshot
```

When you add a class to the ontology, set it for its CloudFormation type in `cloudformation_types.json`.
Not every class has one: S3 objects, for example, are not a CloudFormation type. If the list can't be
read, or lacks more than a twentieth of the known types, the command fails.

`--source api-docs` is a placeholder that checks nothing. It logs a warning that it is not
implemented, and JSON reports list it under `not_checked`.

## Graph Database Transformation

The ontology can be transformed into various graph database formats:

### RDF Triplestores
```bash
# Load directly into SPARQL-enabled databases
# Compatible with: Stardog, GraphDB, Virtuoso, Blazegraph
```

### Property Graph Formats
Use `import_to_arangodb.py` above, with `--model pgt` or `--model lpg`.

## Requirements

```bash
uv sync    # or: pip install -r requirements.txt
```

## Integration Examples

### Python RDF Processing
```python
import rdflib

# Load the ontology
g = rdflib.Graph()
g.parse("ontology/aws.owl", format="xml")

# Query with SPARQL
results = g.query("""
    SELECT ?class ?label WHERE {
        ?class a owl:Class ;
               rdfs:label ?label .
    }
""")
```

### Format Validation
```python
# Run from the repository root
from pathlib import Path

from tools.sync_formats import check_sync_status

# Prints the result and returns True when the two files hold the same triples
check_sync_status(Path("ontology/aws.owl"), Path("ontology/aws.ttl"))
```
