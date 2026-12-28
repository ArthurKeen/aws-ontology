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
[ontology-monitor workflow](../.github/workflows/ontology-monitor.yml) runs it weekly. Needs an
OpenAI or Anthropic API key: see [Environment Variables](../docs/ENVIRONMENT_VARIABLES.md).

```bash
uv run --group monitor --env-file .env python tools/propose_ontology_updates.py --days 8
```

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

Two sources are placeholders. `--source cloudformation` compares a fixed list of resource types, so it
finds nothing new. `--source api-docs` adds one "not implemented" entry per service, which the summary
shows as "Unknown" and counts as a change; `--source all` includes those entries.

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
