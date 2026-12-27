#!/usr/bin/env python3
"""
End-to-end ArangoDB import (PRD REQ-020): ontology + examples load through
tools/import_to_arangodb.py with each ArangoRDF transformation, and the PGT result is
traversable.

TestAddEffectiveAccess needs no database. The rest needs a live ArangoDB, so it runs only when ARANGO_TEST_HOST is set (CI provides one as a
service container), e.g.:

    ARANGO_TEST_HOST=http://127.0.0.1:8529 ARANGO_PASSWORD=... pytest tests/test_arangodb_import.py

It creates and drops its own uniquely named databases and never touches existing ones.
"""

import os
import sys
import unittest
import uuid
from pathlib import Path
from unittest import mock

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from rdflib import RDFS, Graph, Namespace

from utils.common import ONTOLOGY_NAMESPACE

AWS = Namespace(ONTOLOGY_NAMESPACE)

ARANGO_TEST_HOST = os.environ.get("ARANGO_TEST_HOST")


class TestAddEffectiveAccess(unittest.TestCase):
    """REQ-045: the import adds the hasEffectiveAccess edge that a specific access level implies."""

    LEVELS = ("canList", "canRead", "canWrite", "canManagePermissions", "canTag")

    def setUp(self):
        from tools.import_to_arangodb import load_ontology_data

        self.graph = load_ontology_data(include_examples=False)

    def test_every_level_gets_the_parent_edge(self):
        from tools.import_to_arangodb import add_effective_access

        # A level that an extension of the ontology declares under an existing one.
        self.graph.add((AWS.canReadObjects, RDFS.subPropertyOf, AWS.canRead))
        expected = set()
        for level in (*self.LEVELS, "canReadObjects"):
            self.graph.add((AWS[f"Role_{level}"], AWS[level], AWS.Bucket))
            expected.add((AWS[f"Role_{level}"], AWS.hasEffectiveAccess, AWS.Bucket))
        # Two levels need one edge. An edge that is there already is not counted.
        for level in ("canRead", "canWrite"):
            self.graph.add((AWS.TwoLevels, AWS[level], AWS.Bucket))
            self.graph.add((AWS.Paired, AWS[level], AWS.Bucket))
        expected.add((AWS.TwoLevels, AWS.hasEffectiveAccess, AWS.Bucket))
        self.graph.add((AWS.Paired, AWS.hasEffectiveAccess, AWS.Bucket))
        before = set(self.graph)

        self.assertEqual(add_effective_access(self.graph), len(expected))
        self.assertEqual(set(self.graph) - before, expected)
        self.assertEqual(add_effective_access(self.graph), 0)

    def test_every_model_imports_the_added_edges(self):
        from tools import import_to_arangodb as tool

        for model, transform in tool.TRANSFORMS.items():
            with self.subTest(model=model), mock.patch.object(tool, "ArangoRDF") as arango_rdf:
                graph = Graph() + self.graph
                graph.add((AWS.Role, AWS.canRead, AWS.Bucket))
                self.assertTrue(tool.import_rdf_data(None, graph, model=model))
                imported = getattr(arango_rdf.return_value, transform).call_args.args[1]
                self.assertIn((AWS.Role, AWS.hasEffectiveAccess, AWS.Bucket), imported)


@unittest.skipUnless(ARANGO_TEST_HOST, "ARANGO_TEST_HOST not set (needs a live ArangoDB)")
class TestArangoDBImport(unittest.TestCase):
    """Import into a throwaway database per transformation model."""

    @classmethod
    def setUpClass(cls):
        from arango import ArangoClient

        from tools.import_to_arangodb import load_ontology_data

        cls.password = os.environ.get("ARANGO_PASSWORD", "")
        cls.client = ArangoClient(hosts=ARANGO_TEST_HOST)
        cls.sys_db = cls.client.db("_system", username="root", password=cls.password)
        cls.graph = load_ontology_data(include_examples=True)
        cls.created = []

    @classmethod
    def tearDownClass(cls):
        for name in cls.created:
            if cls.sys_db.has_database(name):
                cls.sys_db.delete_database(name)

    def _import(self, model: str, graph=None):
        from tools.import_to_arangodb import connect_to_arangodb, import_rdf_data

        name = f"aws_ontology_test_{model}_{uuid.uuid4().hex[:8]}"
        self.created.append(name)
        db = connect_to_arangodb(
            host=ARANGO_TEST_HOST, username="root", password=self.password, db_name=name
        )
        self.assertIsNotNone(db, "Could not connect/create test database")
        self.assertTrue(
            import_rdf_data(db, graph or self.graph, model=model), f"{model} import failed"
        )
        return db

    def test_pgt_import_is_traversable(self):
        from tools.import_to_arangodb import test_queries

        db = self._import("pgt")
        self.assertTrue(db.has_graph("AWSOntology"))
        self.assertTrue(test_queries(db, model="pgt"))

    def test_pgt_import_finds_access_recorded_at_a_specific_level(self):
        """REQ-045: a hasEffectiveAccess traversal finds access recorded only as canRead."""
        from tools.import_to_arangodb import load_ontology_data

        graph = load_ontology_data(include_examples=True)
        parent = (AWS.BreakGlassAdminRole, AWS.hasEffectiveAccess, AWS.CompanyArtifacts)
        self.assertIn((parent[0], AWS.canRead, parent[2]), graph)
        graph.remove(parent)
        db = self._import("pgt", graph)
        aql = """
        FOR role IN IAMRole
            FILTER role._label == "BreakGlassAdminRole"
            FOR resource IN 1..1 OUTBOUND role hasEffectiveAccess
                RETURN resource._label
        """
        self.assertEqual(list(db.aql.execute(aql)), ["CompanyArtifacts"])

    def test_rpt_import(self):
        db = self._import("rpt")
        self.assertTrue(db.has_graph("AWSOntology"))

    def test_lpg_import(self):
        db = self._import("lpg")
        self.assertTrue(db.has_graph("AWSOntology"))
        self.assertGreater(db.collection("Node").count(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
