# AWS Ontology Usage Guide

This guide provides step-by-step instructions for using all the tools and features in the AWS Ontology project.

## Quick Start

### 1. Initial Setup

```bash
# Clone the repository (if not already done)
git clone https://github.com/arango-solutions-org/aws-ontology.git
cd aws-ontology

# Option A (recommended): uv creates .venv with every dependency (Python 3.11+)
uv sync
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Option B: classic venv + pip
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt pytest ruff owlready2

# Set up Git hooks
make setup-hooks
```

### 2. Verify Installation

```bash
# Check that core files exist
ls ontology/aws.owl ontology/aws.ttl ontology/examples.ttl

# Run basic tests
make test

# Show available commands
make help
```

## Working with the Ontology

### Viewing and Editing

**Recommended Tools:**
- **Protégé**: For browsing and reasoning (`aws.owl`)
- **Text Editor**: For TTL editing (`aws.ttl`) 
- **VS Code**: With Turtle/RDF extensions

**File Formats:**
- `ontology/aws.owl` - RDF/XML serialization (generated from aws.ttl)
- `ontology/aws.ttl` - Human-readable Turtle format (the editing source)
- `ontology/examples.ttl` - Example instances
- `ontology/aws.shapes.ttl` - SHACL shapes for validating instance data

### Making Changes

```bash
# Before making changes, ensure formats are synchronized
make sync-check

# Edit ontology/aws.ttl, then regenerate aws.owl
make sync-ttl-to-owl

# Run tests to validate changes
make test

# Commit changes (pre-commit hook will check sync)
git add ontology/
git commit -m "Description of changes"
```

Don't hand-edit `aws.owl`. `make sync-owl-to-ttl` exists for recovering such an edit, but it rewrites
`aws.ttl` and drops its comments.

## Testing

### Test Categories

```bash
# Full test suite (test-all is an alias)
make test

# Individual test categories
make test-sync        # Format synchronization
make test-quality     # Ontology structure and consistency
make test-examples    # Example instance validation
make test-performance # Performance metrics
make test-dl          # OWL 2 DL compliance
make test-smoke       # CLI smoke tests
```

The HermiT consistency test is skipped without a Java runtime and the `owlready2` package, and the
ArangoDB import test without `ARANGO_TEST_HOST`; CI runs both. See
[ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md).

### Understanding Test Results

**Synchronization Tests:**
- Ensures OWL and TTL files contain identical semantic content
- Validates version consistency
- Checks triple count matching

**Quality Tests:**
- Validates ontology structure and completeness
- Checks all classes and properties have documentation
- Verifies proper domain/range declarations
- Tests OWL DL compliance

**Example Tests:**
- Validates example instances against ontology
- Checks policy document formats
- Verifies reference integrity

**Performance Tests:**
- Measures loading time (target: <5 seconds)
- Monitors memory usage (target: <500MB)
- Tests query performance (target: <1 second)

## Monitoring AWS Changes

The [ontology coverage monitor](../.github/workflows/ontology-monitor.yml) runs twice a week in GitHub Actions
and opens a pull request with proposed additions. The commands below are for looking at changes
yourself.

### Basic Monitoring

```bash
# Monitor AWS What's New for last 7 days (quick check)
make monitor-changes

# Generate weekly comprehensive report
make monitor-weekly

# Full analysis across all sources
make monitor-all
```

### Advanced Monitoring

```bash
# Monitor specific timeframe
python tools/monitor_aws_changes.py --source whats-new --days 14

# Generate custom report
python tools/monitor_aws_changes.py --source all --output my_report.json

# Quiet mode (no console output)
python tools/monitor_aws_changes.py --source whats-new --quiet --output changes.json
```

To compare CloudFormation's published resource types with the ontology, use `--source cloudformation`.
It lists the types added or withdrawn since `tools/cloudformation_types.json` was last updated, and
how many types and services the ontology covers; `--output` saves the full list of uncovered types.

`--source api-docs` is a placeholder that checks nothing. It logs a warning that it is not
implemented, and JSON reports list it under `not_checked`.

### Interpreting Monitoring Results

**Priority Levels:**
- **High**: Security changes, new core services, deprecations
- **Medium**: Service enhancements, new features, integrations
- **Low**: UI changes, documentation updates, pricing

**Example Output:**
```
📊 Change Summary (15 total)
HIGH Priority (3 items):
  • New IAM Access Analyzer features for policy validation
    Services: iam
  • Amazon S3 introduces new security controls
    Services: s3

Affected Services:
  • iam: 3 changes
  • s3: 2 changes
  • ec2: 1 change
```

## ArangoDB Integration

### Prerequisites

You need ArangoDB 3.12 or later, and its password in `ARANGO_PASSWORD`.

```bash
export ARANGO_PASSWORD='choose-a-strong-password'

docker run -d --name arangodb \
  -e ARANGO_ROOT_PASSWORD="$ARANGO_PASSWORD" \
  -p 127.0.0.1:8529:8529 \
  arangodb:3.12

# Verify ArangoDB is running
curl -s -u root:"$ARANGO_PASSWORD" http://localhost:8529/_api/version
```

A self-managed cluster or the [Arango Managed Platform](https://dashboard.arangodb.cloud) also works;
pass its endpoint and user:

```bash
python tools/import_to_arangodb.py --host https://your-deployment.arangodb.cloud:8529 --username your-username
```

ArangoRDF and the Python driver are installed with the project's other dependencies.

### Importing AWS Ontology into ArangoDB

```bash
# Basic import (ontology + examples)
python tools/import_to_arangodb.py

# Import with custom settings
python tools/import_to_arangodb.py --host http://localhost:8529 --username root --database aws_ontology

# Import only ontology (no examples)
python tools/import_to_arangodb.py --no-examples

# Import without overwriting existing data
python tools/import_to_arangodb.py --no-overwrite

# Import and run test queries
python tools/import_to_arangodb.py --test-queries
```

### Querying the Imported Data

The default import creates one document collection per class and one edge collection per object
property, which you can query with AQL (ArangoDB Query Language):

```python
import os

from arango import ArangoClient

client = ArangoClient(hosts="http://localhost:8529")
db = client.db("aws_ontology", username="root", password=os.environ["ARANGO_PASSWORD"])

# EC2 instances and the VPC each one runs in
aql = """
FOR instance IN EC2Instance
    FOR vpc IN 1..1 OUTBOUND instance belongsToVPC
        RETURN { instance: instance._label, vpc: vpc._label }
"""
for row in db.aql.execute(aql):
    print(row)
```

For the graph models, more AQL examples, loading your own inventory and troubleshooting, see
**[ARANGODB_INTEGRATION.md](ARANGODB_INTEGRATION.md)**.

## Development Workflow

### Making Ontology Updates

1. **Check Current State**
   ```bash
   make test
   make sync-check
   ```

2. **Make Changes**
   - Edit `ontology/aws.ttl`
   - Update `ontology/examples.ttl` if needed

3. **Synchronize Formats**
   ```bash
   make sync-ttl-to-owl
   ```

4. **Test Changes**
   ```bash
   make test
   ```

5. **Update Documentation**
   - Add an entry to `CHANGELOG.md` under `[Unreleased]` (the version changes only at release)
   - Update the counts in README.md and docs/PROTEGE_GUIDE.md

6. **Open a Pull Request**
   ```bash
   git switch -c my-change
   git add ontology/ tests/ CHANGELOG.md README.md docs/
   git commit -m "Descriptive commit message"
   git push -u origin my-change
   ```
   See [CONTRIBUTING.md](../CONTRIBUTING.md) for the modelling rules and the contributor agreement.

### Responding to AWS Changes

1. **Monitor Changes**
   ```bash
   make monitor-weekly
   ```

2. **Assess Impact**
   - Review high-priority changes
   - Determine if ontology updates needed

3. **Plan Updates**
   - Identify affected classes/properties
   - Plan example updates

4. **Implement Changes**
   - Follow development workflow above
   - Focus on changed services

5. **Document Changes**
   - Update CHANGELOG.md
   - Note AWS announcement references

## Troubleshooting

### Common Issues

**Test Failures:**
```bash
# If sync tests fail
make sync-check  # Check current status
make sync-ttl-to-owl  # Try resync

# If quality tests fail
# Review error messages for specific issues
# Common: missing labels, invalid domains/ranges

# If performance tests fail
# Check if ontology size has grown significantly
# Review query complexity
```

**Import Errors:**
```bash
# If Python modules not found
source .venv/bin/activate  # Activate virtual environment (venv/bin/activate if you used pip)
make install-deps  # Reinstall dependencies
```

**Git Hook Issues:**
```bash
# If pre-commit hook prevents commits
make sync-check  # Identify sync issues
make test-sync   # Run detailed sync tests

# Temporarily disable hooks (if needed)
mv .git/hooks/pre-commit .git/hooks/pre-commit.disabled
```

**Monitoring Tool Issues:**
```bash
# If feedparser not found
make install-deps

# If no changes detected
python tools/monitor_aws_changes.py --source whats-new --days 30  # Longer timeframe
```

**ArangoDB Integration Issues:**
```bash
# If ArangoDB connection fails
# Check if ArangoDB is running
curl -s -u root:"$ARANGO_PASSWORD" http://localhost:8529/_api/version

# If ArangoRDF is not found
make install-deps

# If authentication fails
# Check the username and the ARANGO_PASSWORD environment variable
python tools/import_to_arangodb.py --username root

# If import is slow
# Try importing without examples first
python tools/import_to_arangodb.py --no-examples
```

### Getting Help

1. **Check Documentation**
   - README.md for project overview
   - This guide for usage instructions
   - docs/MAINTENANCE_STRATEGY.md for maintenance processes

2. **Run Diagnostics**
   ```bash
   make help         # Show available commands
   make test         # Run the full test suite
   make sync-check   # Check synchronization
   ```

3. **Check Logs**
   - Test output shows specific failures
   - Monitoring reports show detected changes
   - Git commit messages for recent changes

## Advanced Usage

### Custom SPARQL Queries

```bash
# Load ontology in Python
python3 -c "
from rdflib import Graph
g = Graph()
g.parse('ontology/aws.ttl', format='turtle')
print(f'Loaded {len(g)} triples')
"

# Example SPARQL query
python3 -c "
from rdflib import Graph
g = Graph()
g.parse('ontology/aws.ttl', format='turtle')
result = g.query('''
PREFIX aws: <https://w3id.org/arango-solutions/aws-ontology#>
SELECT ?cls ?label WHERE {
    ?cls a owl:Class ;
           rdfs:label ?label .
    FILTER(CONTAINS(LCASE(?label), \"iam\"))
}
''')
for row in result:
    print(f'{row.cls}: {row.label}')
"
```

### Extending the Monitoring

```bash
# Create custom monitoring script
# See tools/monitor_aws_changes.py as template
# Add new sources or modify priority assessment
```

### Performance Optimization

```bash
# Monitor ontology growth
python3 -c "
from rdflib import OWL, RDF, Graph, URIRef
g = Graph()
g.parse('ontology/aws.ttl', format='turtle')
print(f'Total triples: {len(g)}')
classes = sum(isinstance(c, URIRef) for c in g.subjects(RDF.type, OWL.Class))
print(f'Classes: {classes}')
"

# Run performance tests regularly
make test-performance
```

## Best Practices

1. **Always use virtual environment** for Python dependencies
2. **Run tests before committing** to catch issues early
3. **Keep both OWL and TTL synchronized** using provided tools
4. **Monitor AWS changes regularly** to stay current
5. **Document all changes** in CHANGELOG.md
6. **Use semantic versioning** for ontology updates
7. **Test performance** when adding significant content
8. **Backup before major changes** using Git branches
