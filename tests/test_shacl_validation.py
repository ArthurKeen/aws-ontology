#!/usr/bin/env python3
"""
SHACL validation tests for the AWS Resource Ontology.

Closed-world checks over ontology/examples.ttl using ontology/aws.shapes.ttl.
Complements the OWL open-world reasoning tests: OWL restrictions can never name
a specific individual as wrong, only "not enough information" — SHACL can.
"""

import re
import sys
import unittest
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from rdflib import OWL, RDF, RDFS, BNode, Graph, URIRef
from rdflib.namespace import SH

from utils.common import get_ontology_files, get_project_root, load_ontology_graph

AWS_NS = "https://w3id.org/arango-solutions/aws-ontology#"

try:
    from pyshacl import validate

    PYSHACL_AVAILABLE = True
except ImportError:
    PYSHACL_AVAILABLE = False


@unittest.skipUnless(PYSHACL_AVAILABLE, "pyshacl not available")
class TestSHACLValidation(unittest.TestCase):
    """Validate example instances against ontology/aws.shapes.ttl."""

    @classmethod
    def setUpClass(cls):
        project_root = get_project_root()
        cls.shapes_file = project_root / "ontology" / "aws.shapes.ttl"
        _, _, examples_file = get_ontology_files()

        ontology_graph = load_ontology_graph(project_root / "ontology" / "aws.ttl", "turtle")
        examples_graph = load_ontology_graph(examples_file, "turtle")
        cls.data_graph = ontology_graph + examples_graph

        cls.shapes_graph = load_ontology_graph(cls.shapes_file, "turtle")
        self_check = cls.shapes_graph is not None
        if not self_check:
            raise RuntimeError(f"Failed to load SHACL shapes from {cls.shapes_file}")

    def run_validation(self):
        conforms, results_graph, results_text = validate(
            self.data_graph,
            shacl_graph=self.shapes_graph,
            ont_graph=None,
            inference=None,
            abort_on_first=False,
            allow_infos=True,
            allow_warnings=True,
        )
        return conforms, results_graph, results_text

    def test_no_violations(self):
        """No sh:Violation-severity shape may be broken by current example data.

        Warning-severity results are excluded from this gate; test_only_by_design_warnings
        checks which ones the examples may produce (see the ontology/aws.shapes.ttl header).
        """
        conforms, _, results_text = self.run_validation()
        self.assertTrue(
            conforms,
            f"SHACL validation reported at least one Violation-severity result:\n{results_text}",
        )

    # The by-design gaps documented in the aws.shapes.ttl header: (node shape, path). A missing
    # ARN is by design only for the classes the header lists as having no ARN in AWS.
    BY_DESIGN_WARNINGS = {("AWSResourceShape", "arn"), ("IAMPolicyShape", "hasStatement")}
    NO_ARN_CLASSES = {
        "PolicyStatement",
        "AWSRegion",
        "AvailabilityZone",
        "IAMTrustPolicy",
        "InlinePolicy",
        "EKSPod",
        "EventBridgeTarget",
        "ContainerImage",
        "Route53RecordSet",
        "AthenaQueryExecution",
        "EMRStep",
        "OpenSearchIndex",
        "CognitoIdentityProvider",
        "CognitoUserPoolClient",
        "AccountAssignment",
        "BedrockDataSource",
        "ModelInvocation",
    }

    def test_only_by_design_warnings(self):
        """The examples raise no Warning beyond the documented by-design gaps.

        Other Warning shapes (e.g. REQ-048's unknown enumeration values) report possible new AWS
        values in third-party data; in this repository's own examples they would be typos.
        """
        _, results_graph, _ = self.run_validation()
        unexpected = []
        for result in results_graph.subjects(SH.resultSeverity, SH.Warning):
            shape = results_graph.value(result, SH.sourceShape)
            if isinstance(shape, BNode):
                shape = self.shapes_graph.value(predicate=SH.property, object=shape) or shape
            path = results_graph.value(result, SH.resultPath)
            key = (str(shape).split("#")[-1], str(path).split("#")[-1])
            focus = results_graph.value(result, SH.focusNode)
            # Only an absent value is by design; a wrong, malformed or second value is not.
            missing = (
                results_graph.value(result, SH.sourceConstraintComponent)
                == SH.MinCountConstraintComponent
            )
            if missing and key == ("AWSResourceShape", "arn"):
                # Excused only if every asserted ontology type is (a subclass of) a no-ARN class;
                # types from other vocabularies (prov:, owl:NamedIndividual) are ignored.
                asserted = [
                    t for t in self.data_graph.objects(focus, RDF.type) if str(t).startswith(AWS_NS)
                ]
                if asserted and all(
                    {
                        str(c).split("#")[-1]
                        for c in self.data_graph.transitive_objects(t, RDFS.subClassOf)
                    }
                    & self.NO_ARN_CLASSES
                    for t in asserted
                ):
                    continue
            elif missing and key in self.BY_DESIGN_WARNINGS:
                continue
            unexpected.append((str(focus), *key))
        self.assertEqual(unexpected, [], "Unexpected SHACL warnings in the examples")

    def test_no_arn_classes_match_the_shapes_header(self):
        """REQ-049: NO_ARN_CLASSES and the shapes header's no-ARN list name the same classes."""
        text = (get_project_root() / "ontology" / "aws.shapes.ttl").read_text()
        # Only the no-ARN list, not the note naming classes that DO have ARNs.
        match = re.search(
            r"but[\s#]+(PolicyStatement.*?)are[\s#]+treated[\s#]+as[\s#]+having[\s#]+NO[\s#]+ARN",
            text,
            re.S,
        )
        self.assertIsNotNone(match, "aws.shapes.ttl header no longer has the no-ARN class list")
        # The list is comma-separated; parentheses hold explanations, not entries.
        listed = re.sub(r"\(.*?\)|#", " ", match.group(1), flags=re.S)
        documented = {w.strip() for w in re.split(r",|\band\b", listed) if w.strip()}
        classes = {str(c).split("#")[-1] for c in self.data_graph.subjects(RDF.type, OWL.Class)}
        self.assertEqual(
            sorted(documented - classes), [], "The no-ARN list names terms that are not classes"
        )
        self.assertEqual(
            sorted(documented ^ self.NO_ARN_CLASSES),
            [],
            "NO_ARN_CLASSES and the aws.shapes.ttl header's no-ARN list differ",
        )

    def test_shapes_file_is_valid_turtle(self):
        self.assertIsNotNone(self.shapes_graph)
        self.assertGreater(len(self.shapes_graph), 0)


@unittest.skipUnless(PYSHACL_AVAILABLE, "pyshacl not available")
class ShapeCases(unittest.TestCase):
    """Validates small data snippets against the shapes, without RDFS inference."""

    PREFIXES = (
        "@prefix : <https://w3id.org/arango-solutions/aws-ontology#> .\n"
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n"
    )

    @classmethod
    def setUpClass(cls):
        project_root = get_project_root()
        cls.ontology_graph = load_ontology_graph(project_root / "ontology" / "aws.ttl", "turtle")
        cls.shapes_graph = load_ontology_graph(
            project_root / "ontology" / "aws.shapes.ttl", "turtle"
        )
        if cls.ontology_graph is None or cls.shapes_graph is None:
            raise RuntimeError("Failed to load the ontology or the SHACL shapes")

    def shape_name(self, shape) -> str:
        """Local name of the node shape that owns a (possibly blank-node) property shape."""
        if isinstance(shape, BNode):
            shape = self.shapes_graph.value(predicate=SH.property, object=shape) or shape
        return str(shape).split("#")[-1]

    def results(self, turtle: str) -> set[tuple[str, str | None, str, str]]:
        """Validate a data snippet; return (focus node, path, severity, node shape) names."""
        data = self.ontology_graph + Graph().parse(data=self.PREFIXES + turtle, format="turtle")
        _, results_graph, _ = validate(
            data,
            shacl_graph=self.shapes_graph,
            inference=None,
            allow_infos=True,
            allow_warnings=True,
        )
        found = set()
        for result in results_graph.subjects(RDF.type, SH.ValidationResult):
            path = results_graph.value(result, SH.resultPath)
            found.add(
                (
                    str(results_graph.value(result, SH.focusNode)).split("#")[-1],
                    str(path).split("#")[-1] if path is not None else None,
                    str(results_graph.value(result, SH.resultSeverity)).split("#")[-1],
                    self.shape_name(results_graph.value(result, SH.sourceShape)),
                )
            )
        return found

    def fired(self, found, node, severity, shape):
        """Whether `shape` reported `node` at `severity` (any path, including inverse paths)."""
        return any(r[0] == node and r[2] == severity and r[3] == shape for r in found)

    def from_shape(self, found, node, shape):
        return [r for r in found if r[0] == node and r[3] == shape]


class TestSecurityShapesRejectBadData(ShapeCases):
    """REQ-044: the security-analysis shapes must reject data that breaks AWS's limits.

    test_no_violations only shows that valid examples pass; these cases show each limit
    actually fires, and that valid edge cases (system tags, typed literals) still pass.
    """

    def test_lambda_has_at_most_one_execution_role(self):
        found = self.results(
            ":Fn a :LambdaFunction ; :hasExecutionRole :RoleA, :RoleB . "
            ":RoleA a :IAMRole . :RoleB a :IAMRole ."
        )
        self.assertIn(("Fn", "hasExecutionRole", "Violation", "LambdaFunctionShape"), found)

    def test_lambda_without_execution_role_warns(self):
        found = self.results(":Fn a :LambdaFunction .")
        self.assertIn(("Fn", "hasExecutionRole", "Warning", "LambdaFunctionShape"), found)

    def test_ec2_instance_has_at_most_one_instance_profile(self):
        found = self.results(
            ":Vm a :EC2Instance ; :hasInstanceProfile :P1, :P2 . "
            ":P1 a :IAMInstanceProfile . :P2 a :IAMInstanceProfile ."
        )
        self.assertIn(("Vm", "hasInstanceProfile", "Violation", "EC2InstanceShape"), found)

    def test_instance_profile_has_at_most_one_role(self):
        found = self.results(
            ":P a :IAMInstanceProfile ; :hasRole :RoleA, :RoleB . "
            ":RoleA a :IAMRole . :RoleB a :IAMRole ."
        )
        self.assertIn(("P", "hasRole", "Violation", "IAMInstanceProfileShape"), found)

    TAG_LIMIT = ("Bucket", None, "Violation", "TaggedResourceShape")

    def tagged_bucket(self, user_tags: int, system_prefixes: tuple[str, ...] = ()) -> str:
        lines = [":Bucket a :S3Bucket ."]
        for i in range(user_tags):
            lines.append(f':Bucket :hasTag :U{i} . :U{i} a :Tag ; :tagKey "team{i}" .')
        for i, prefix in enumerate(system_prefixes):
            lines.append(
                f':Bucket :hasTag :S{i} . :S{i} a :Tag ; :tagKey "{prefix}cloudformation:k{i}" .'
            )
        return "\n".join(lines)

    def test_more_than_50_user_tags_is_rejected(self):
        found = self.results(self.tagged_bucket(user_tags=51))
        self.assertIn(self.TAG_LIMIT, found)

    def test_system_tags_do_not_count_toward_the_limit(self):
        found = self.results(self.tagged_bucket(user_tags=50, system_prefixes=("aws:",) * 5))
        self.assertNotIn(self.TAG_LIMIT, found)

    def test_reserved_prefix_is_case_insensitive(self):
        """AWS reserves aws: in any letter case, so AWS: and Aws: keys are system tags too."""
        found = self.results(self.tagged_bucket(user_tags=50, system_prefixes=("AWS:", "Aws:")))
        self.assertNotIn(self.TAG_LIMIT, found)

    def test_tag_key_and_value_lengths(self):
        found = self.results(
            f':Long a :Tag ; :tagKey "{"k" * 129}" . '
            f':BigValue a :Tag ; :tagKey "owner" ; :tagValue "{"v" * 257}" . '
            ':NoKey a :Tag ; :tagValue "x" . '
            ':EmptyValue a :Tag ; :tagKey "owner" ; :tagValue "" .'
        )
        self.assertIn(("Long", "tagKey", "Violation", "TagShape"), found)
        self.assertIn(("BigValue", "tagValue", "Violation", "TagShape"), found)
        self.assertIn(("NoKey", "tagKey", "Violation", "TagShape"), found)
        self.assertFalse([r for r in found if r[0] == "EmptyValue"])

    def test_access_level_must_be_one_of_five(self):
        found = self.results(
            ':Bad a :Action ; :accessLevel "Admin" . '
            ':Typed a :Action ; :accessLevel "Read"^^xsd:string . '
            ':Plain a :Action ; :accessLevel "Permissions management" .'
        )
        self.assertIn(("Bad", "accessLevel", "Violation", "ActionShape"), found)
        self.assertFalse([r for r in found if r[0] in ("Typed", "Plain")])

    def test_publicly_accessible_must_be_boolean(self):
        found = self.results(':Bucket a :S3Bucket ; :isPubliclyAccessible "yes" .')
        self.assertIn(
            ("Bucket", "isPubliclyAccessible", "Violation", "PubliclyAccessibleShape"), found
        )


class TestMonitorRoundShapesRejectBadData(ShapeCases):
    """REQ-048: the shapes added with the REQ-046 classes fire on bad data.

    The snippets carry no ARNs, so valid cases are checked for Violations only (AWSResourceShape
    reports a missing ARN as a Warning).
    """

    def test_access_point_has_exactly_one_data_source(self):
        found = self.results(
            ":None a :S3AccessPoint . "
            ":Two a :S3AccessPoint ; :accessPointFor :B1, :B2 . "
            ":B1 a :S3Bucket . :B2 a :S3Bucket . "
            ":Fsx a :S3AccessPoint ; :accessPointFor :Volume . "
            ":WrongFsx a :S3AccessPoint ; :accessPointFor :Fs . :Fs a :FSxFileSystem ."
        )
        self.assertIn(("None", "accessPointFor", "Violation", "S3AccessPointShape"), found)
        self.assertIn(("Two", "accessPointFor", "Violation", "S3AccessPointShape"), found)
        self.assertIn(("WrongFsx", "accessPointFor", "Violation", "S3AccessPointShape"), found)
        # An FSx volume is a valid data source; volumes have no class yet.
        self.assertFalse([r for r in found if r[2] == "Violation" and r[0] == "Fsx"])

    def test_access_point_has_at_most_one_vpc_origin(self):
        found = self.results(
            ":Ap a :S3AccessPoint ; :accessPointFor :B ; :restrictedToVPC :V1, :V2 . "
            ":B a :S3Bucket . :V1 a :VPC . :V2 a :VPC ."
        )
        self.assertIn(("Ap", "restrictedToVPC", "Violation", "S3AccessPointShape"), found)

    def test_unknown_enumerated_values_warn_without_rejecting(self):
        """REQ-048: values outside the known API list are Warnings, since AWS keeps adding values."""
        found = self.results(
            ':Cert a :ACMCertificate ; :certificateType "PUBLIC" . '
            ':Fs a :FSxFileSystem ; :fileSystemType "windows" . '
            ':Coll a :OpenSearchServerlessCollection ; :collectionType "VECTOR" . '
            ':GoodCert a :ACMCertificate ; :certificateType "IMPORTED"^^xsd:string . '
            ':GoodFs a :FSxFileSystem ; :fileSystemType "OPENZFS" .'
        )
        self.assertIn(("Cert", "certificateType", "Warning", "ACMCertificateShape"), found)
        self.assertIn(("Fs", "fileSystemType", "Warning", "FSxFileSystemShape"), found)
        self.assertIn(
            ("Coll", "collectionType", "Warning", "OpenSearchServerlessCollectionShape"), found
        )
        self.assertFalse([r for r in found if r[2] == "Violation"])
        self.assertFalse([r for r in found if r[0] in ("GoodCert", "GoodFs") and r[1] != "arn"])

    def test_every_known_enumerated_value_is_accepted(self):
        values = {
            ("ACMCertificate", "certificateType"): ["AMAZON_ISSUED", "PRIVATE", "IMPORTED"],
            ("FSxFileSystem", "fileSystemType"): ["WINDOWS", "LUSTRE", "ONTAP", "OPENZFS"],
            ("OpenSearchServerlessCollection", "collectionType"): [
                "SEARCH",
                "TIMESERIES",
                "VECTORSEARCH",
            ],
        }
        lines = []
        for (cls, prop), vals in values.items():
            for v in vals:
                lines.append(f':{cls}_{v} a :{cls} ; :{prop} "{v}" .')
        found = self.results(" ".join(lines))
        self.assertFalse([r for r in found if r[1] != "arn"])

    def test_enumerated_types_are_single_valued_strings(self):
        found = self.results(
            ':Cert a :ACMCertificate ; :certificateType "PRIVATE", "IMPORTED" . '
            ':Fs a :FSxFileSystem ; :fileSystemType "ONTAP", "LUSTRE" . '
            ':Coll a :OpenSearchServerlessCollection ; :collectionType "SEARCH", "TIMESERIES" . '
            ":NumCert a :ACMCertificate ; :certificateType 5 . "
            ':LangFs a :FSxFileSystem ; :fileSystemType "ONTAP"@en . '
            ":NumColl a :OpenSearchServerlessCollection ; :collectionType true ."
        )
        self.assertIn(("NumCert", "certificateType", "Violation", "ACMCertificateShape"), found)
        self.assertIn(("LangFs", "fileSystemType", "Violation", "FSxFileSystemShape"), found)
        self.assertIn(
            ("NumColl", "collectionType", "Violation", "OpenSearchServerlessCollectionShape"), found
        )
        self.assertIn(("Cert", "certificateType", "Violation", "ACMCertificateShape"), found)
        self.assertIn(("Fs", "fileSystemType", "Violation", "FSxFileSystemShape"), found)
        self.assertIn(
            ("Coll", "collectionType", "Violation", "OpenSearchServerlessCollectionShape"), found
        )

    def test_only_private_certificates_come_from_a_private_ca(self):
        found = self.results(
            ':Public a :ACMCertificate ; :certificateType "AMAZON_ISSUED" ; '
            ":issuedByCertificateAuthority :Ca . "
            ":Untyped a :ACMCertificate ; :issuedByCertificateAuthority :Ca . "
            ':Private a :ACMCertificate ; :certificateType "PRIVATE" ; '
            ":issuedByCertificateAuthority :Ca . "
            ":Ca a :PrivateCertificateAuthority ."
        )
        shape = "PrivateCAIssuedCertificateShape"
        self.assertIn(("Public", "certificateType", "Violation", shape), found)
        self.assertIn(("Untyped", "certificateType", "Violation", shape), found)
        self.assertFalse([r for r in found if r[2] == "Violation" and r[0] == "Private"])

    def test_analyzer_zone_of_trust_is_one_account_or_organization(self):
        found = self.results(
            ":Two a :IAMAccessAnalyzer ; :hasZoneOfTrust :Org, :Acct . "
            ":Wrong a :IAMAccessAnalyzer ; :hasZoneOfTrust :Ca . "
            ":Good a :IAMAccessAnalyzer ; :hasZoneOfTrust :Acct . "
            ":Org a :Organization . :Acct a :AWSAccount . :Ca a :PrivateCertificateAuthority ."
        )
        self.assertIn(("Two", "hasZoneOfTrust", "Violation", "IAMAccessAnalyzerShape"), found)
        self.assertIn(("Wrong", "hasZoneOfTrust", "Violation", "IAMAccessAnalyzerShape"), found)
        self.assertFalse([r for r in found if r[2] == "Violation" and r[0] == "Good"])

    def test_single_valued_analyzer_type_and_resolver_direction(self):
        found = self.results(
            ':Aa a :IAMAccessAnalyzer ; :analyzerType "ACCOUNT", "ORGANIZATION" . '
            ':Ep a :Route53ResolverEndpoint ; :resolverEndpointDirection "INBOUND", "OUTBOUND" .'
        )
        self.assertIn(("Aa", "analyzerType", "Violation", "IAMAccessAnalyzerShape"), found)
        self.assertIn(
            ("Ep", "resolverEndpointDirection", "Violation", "Route53ResolverEndpointShape"), found
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestCodeBuildQuickSightShapesRejectBadData(ShapeCases):
    """REQ-052: the CodeBuild and QuickSight shapes fire on bad data and accept good data.

    The snippets carry no ARNs, so valid cases are checked for Violations only (AWSResourceShape
    reports a missing ARN as a Warning).
    """

    def violations(self, found, node):
        return [r for r in found if r[0] == node and r[2] == "Violation"]

    def test_project_has_one_service_role_and_at_most_one_vpc(self):
        found = self.results(
            ":Two a :CodeBuildProject ; :hasExecutionRole :R1, :R2 . "
            ":None a :CodeBuildProject . "
            ":Vpcs a :CodeBuildProject ; :hasExecutionRole :R1 ; :belongsToVPC :V1, :V2 . "
            ":Good a :CodeBuildProject ; :hasExecutionRole :R1 ; :belongsToVPC :V1 . "
            ":R1 a :IAMRole . :R2 a :IAMRole . :V1 a :VPC . :V2 a :VPC ."
        )
        self.assertIn(("Two", "hasExecutionRole", "Violation", "CodeBuildProjectShape"), found)
        self.assertIn(("None", "hasExecutionRole", "Warning", "CodeBuildProjectShape"), found)
        self.assertIn(("Vpcs", "belongsToVPC", "Violation", "CodeBuildProjectShape"), found)
        self.assertFalse([r for r in found if r[0] == "Good" and r[3] == "CodeBuildProjectShape"])

    def test_project_environment_and_compute_types_are_single_strings(self):
        found = self.results(
            ':Env a :CodeBuildProject ; :buildEnvironmentType "LINUX_CONTAINER", "ARM_CONTAINER" . '
            ":Compute a :CodeBuildProject ; :buildComputeType 2 . "
            # No value list: a type AWS adds later is accepted silently.
            ':New a :CodeBuildProject ; :buildEnvironmentType "SOME_NEW_TYPE" .'
        )
        self.assertIn(("Env", "buildEnvironmentType", "Violation", "CodeBuildProjectShape"), found)
        self.assertIn(("Compute", "buildComputeType", "Violation", "CodeBuildProjectShape"), found)
        self.assertFalse([r for r in found if r[0] == "New" and r[1] == "buildEnvironmentType"])

    def test_build_is_a_run_of_exactly_one_project(self):
        found = self.results(
            ":Orphan a :CodeBuildBuild . "
            ":Both a :CodeBuildBuild ; :buildOf :P1, :P2 . "
            ":Good a :CodeBuildBuild ; :buildOf :P1 . "
            ":P1 a :CodeBuildProject . :P2 a :CodeBuildProject ."
        )
        self.assertIn(("Orphan", "buildOf", "Violation", "CodeBuildBuildShape"), found)
        self.assertIn(("Both", "buildOf", "Violation", "CodeBuildBuildShape"), found)
        self.assertFalse(self.violations(found, "Good"))

    def test_unknown_enumerated_values_warn_without_rejecting(self):
        found = self.results(
            ':B a :CodeBuildBuild ; :buildOf :P ; :buildStatus "SUCCESS" . :P a :CodeBuildProject . '
            ':G a :CodeBuildReportGroup ; :reportGroupType "COVERAGE" . '
            ':D a :QuickSightDataSet ; :dataSetImportMode "spice" .'
        )
        self.assertIn(("B", "buildStatus", "Warning", "CodeBuildBuildShape"), found)
        self.assertIn(("G", "reportGroupType", "Warning", "CodeBuildReportGroupShape"), found)
        self.assertIn(("D", "dataSetImportMode", "Warning", "QuickSightDataSetShape"), found)
        for node in ("B", "G", "D"):
            self.assertFalse(self.violations(found, node))

    def test_every_known_enumerated_value_is_accepted(self):
        known = {
            ("CodeBuildBuild", "buildStatus"): [
                "SUCCEEDED",
                "FAILED",
                "FAULT",
                "TIMED_OUT",
                "IN_PROGRESS",
                "STOPPED",
            ],
            ("CodeBuildReportGroup", "reportGroupType"): ["TEST", "CODE_COVERAGE"],
            ("QuickSightDataSet", "dataSetImportMode"): ["SPICE", "DIRECT_QUERY"],
        }
        for (cls, prop), values in known.items():
            for value in values:
                with self.subTest(prop=prop, value=value):
                    found = self.results(
                        f':X a :{cls} ; :{prop} "{value}" ; :buildOf :P . :P a :CodeBuildProject .'
                        if cls == "CodeBuildBuild"
                        else f':X a :{cls} ; :{prop} "{value}" .'
                    )
                    self.assertFalse([r for r in found if r[0] == "X" and r[1] == prop])

    def test_enumerated_and_typed_values_are_single_strings(self):
        found = self.results(
            ':B a :CodeBuildBuild ; :buildOf :P ; :buildStatus "FAILED", "STOPPED" . '
            ":P a :CodeBuildProject . "
            ':G a :CodeBuildReportGroup ; :reportGroupType "TEST", "CODE_COVERAGE" . '
            ":D a :QuickSightDataSet ; :dataSetImportMode true . "
            ':S a :QuickSightDataSource ; :dataSourceType "ATHENA", "S3" .'
        )
        self.assertIn(("B", "buildStatus", "Violation", "CodeBuildBuildShape"), found)
        self.assertIn(("G", "reportGroupType", "Violation", "CodeBuildReportGroupShape"), found)
        self.assertIn(("D", "dataSetImportMode", "Violation", "QuickSightDataSetShape"), found)
        self.assertIn(("S", "dataSourceType", "Violation", "QuickSightDataSourceShape"), found)

    def test_dashboard_links_at_most_five_analyses(self):
        def dashboard(name, n):
            links = ", ".join(f":{name}A{i}" for i in range(n))
            types = " ".join(f":{name}A{i} a :QuickSightAnalysis ." for i in range(n))
            return f":{name} a :QuickSightDashboard ; :linkedToAnalysis {links} . {types} "

        found = self.results(dashboard("Six", 6) + dashboard("Five", 5))
        self.assertIn(("Six", "linkedToAnalysis", "Violation", "QuickSightDashboardShape"), found)
        self.assertFalse(self.violations(found, "Five"))

    def test_analysis_uses_at_most_100_datasets(self):
        def analysis(name, n):
            sets = ", ".join(f":{name}D{i}" for i in range(n))
            types = " ".join(f":{name}D{i} a :QuickSightDataSet ." for i in range(n))
            return f":{name} a :QuickSightAnalysis ; :usesDataSet {sets} . {types} "

        found = self.results(analysis("Over", 101) + analysis("Max", 100))
        self.assertIn(("Over", "usesDataSet", "Violation", "QuickSightAnalysisShape"), found)
        self.assertFalse(self.violations(found, "Max"))


class TestIdentityCenterGroupShapesRejectBadData(ShapeCases):
    """REQ-057: the shapes for Identity Center group membership fire on bad data."""

    def test_only_users_are_members_and_only_of_identity_center_groups(self):
        found = self.results(
            ":Group a :IdentityCenterGroup . :Outer a :IdentityCenterGroup . "
            ":IamGroup a :IAMGroup . "
            ":Good a :IdentityCenterUser ; :memberOfIdentityCenterGroup :Group, :Outer . "
            ":Nested a :IdentityCenterGroup ; :memberOfIdentityCenterGroup :Outer . "
            ":IamUser a :IAMUser ; :memberOfIdentityCenterGroup :Group . "
            ":WrongGroup a :IdentityCenterUser ; :memberOfIdentityCenterGroup :IamGroup . "
        )
        shape = "IdentityCenterGroupMemberShape"
        for node in ("Nested", "IamUser"):
            self.assertIn((node, None, "Violation", shape), found)
        self.assertIn(("WrongGroup", "memberOfIdentityCenterGroup", "Violation", shape), found)
        self.assertFalse(self.from_shape(found, "Good", shape))

    def test_an_identity_center_user_is_in_no_iam_group(self):
        found = self.results(
            ":IamGroup a :IAMGroup . :Group a :IdentityCenterGroup . "
            ":Mixed a :IdentityCenterUser ; :memberOf :IamGroup . "
            ":Good a :IdentityCenterUser ; :memberOfIdentityCenterGroup :Group . "
            ":IamUser a :IAMUser ; :memberOf :IamGroup . "
        )
        shape = "IdentityCenterUserShape"
        self.assertIn(("Mixed", "memberOf", "Violation", shape), found)
        for node in ("Good", "IamUser"):
            self.assertFalse(self.from_shape(found, node, shape))


class TestIdentityCenterRoleShapesRejectBadData(ShapeCases):
    """REQ-057: the shapes for an account assignment and the IAM role it provisions fire on bad data."""

    ROLE = "arn:aws:iam::111122223333:role/"
    SSO = ROLE + "aws-reserved/sso.amazonaws.com/"
    SHAPE = "IdentityCenterProvisionedRoleShape"

    def assignment(self, name, role, permission_set="PS", account="Prod"):
        """An assignment of its own user, so that only the role link can be wrong."""
        return (
            f":{name} a :AccountAssignment ; :assignsPrincipal :{name}User ; "
            f":assignsPermissionSet :{permission_set} ; :assignsToAccount :{account} ; "
            f":provisionsRole {role} . :{name}User a :IdentityCenterUser . "
            f":{permission_set} a :PermissionSet . :{account} a :AWSAccount . "
        )

    def test_assignment_has_exactly_one_permission_set_principal_and_account(self):
        targets = {
            "assignsPermissionSet": "PermissionSet",
            "assignsPrincipal": "IdentityCenterUser",
            "assignsToAccount": "AWSAccount",
        }
        nodes = "".join(f":{p}1 a :{c} . :{p}2 a :{c} . " for p, c in targets.items())
        cases = {"Good": {p: f":{p}1" for p in targets}}
        for prop in targets:
            cases[f"No_{prop}"] = {p: v for p, v in cases["Good"].items() if p != prop}
            cases[f"Two_{prop}"] = {**cases["Good"], prop: f":{prop}1, :{prop}2"}
            cases[f"Wrong_{prop}"] = {**cases["Good"], prop: ":Bucket"}
        found = self.results(
            nodes
            + ":Bucket a :S3Bucket . "
            + "".join(
                f":{name} a :AccountAssignment ; "
                + " ; ".join(f":{p} {v}" for p, v in links.items())
                + " . "
                for name, links in cases.items()
            )
        )
        for name in cases:
            with self.subTest(node=name):
                reported = {
                    (path, severity)
                    for node, path, severity, shape in found
                    if node == name and shape == "AccountAssignmentShape"
                }
                expected = set() if name == "Good" else {(name.split("_")[1], "Violation")}
                self.assertEqual(reported, expected)

    def test_assignment_provisions_at_most_one_iam_role(self):
        found = self.results(
            self.assignment("Two", ":R1, :R2")
            + self.assignment("NotRole", ":U")
            + self.assignment("Good", ":R1")
            + ":R1 a :IAMRole . :R2 a :IAMRole . :U a :IAMUser . "
            ":NoRole a :AccountAssignment ; :assignsPrincipal :GoodUser ; "
            "    :assignsPermissionSet :PS ; :assignsToAccount :Prod ."
        )
        for node in ("Two", "NotRole"):
            with self.subTest(node=node):
                self.assertIn(
                    (node, "provisionsRole", "Violation", "AccountAssignmentShape"), found
                )
        # A missing role is allowed: the APIs that list assignments don't return it.
        for node in ("Good", "NoRole"):
            with self.subTest(node=node):
                self.assertFalse(self.from_shape(found, node, "AccountAssignmentShape"))

    def test_provisioned_role_is_in_the_assigned_account(self):
        # From the Service Authorization Reference (Organizations, Account Management), plus the
        # IAM root form. In ARNs with an organization, the account field is the management account.
        account_arns = {
            "Org": "arn:aws:organizations::444455556666:account/o-abc1234567/111122223333",
            "Root": "arn:aws:iam::111122223333:root",
            "Account": "arn:aws:account::111122223333:account",
            "Member": "arn:aws:account::444455556666:account/o-abc1234567/111122223333",
        }
        name = "AWSReservedSSO_Audit_1234567890abcdef"
        other = self.SSO.replace("111122223333", "444455556666")
        turtle = ""
        for form, account_arn in account_arns.items():
            turtle += f':{form} :arn "{account_arn}" . '
            for case, path in (("Same", self.SSO), ("Other", other)):
                node = f"{case}{form}"
                turtle += (
                    self.assignment(node, f":{node}Role", permission_set=f"{node}PS", account=form)
                    + f':{node}Role a :IAMRole ; :arn "{path}{name}" . '
                )
        found = self.results(
            turtle
            + self.assignment("NoRoleArn", ":BareRole", account="Org")
            + ":BareRole a :IAMRole . "
            + self.assignment("NoAccountArn", ":LoneRole", account="BareAccount")
            + f':LoneRole a :IAMRole ; :arn "{other}{name}" .'
        )
        for form in account_arns:
            with self.subTest(form=form):
                self.assertTrue(
                    self.fired(found, f"Other{form}", "Violation", "AccountAssignmentShape")
                )
                self.assertFalse(self.from_shape(found, f"Same{form}", "AccountAssignmentShape"))
        # Without both ARNs there is nothing to compare.
        for node in ("NoRoleArn", "NoAccountArn"):
            with self.subTest(node=node):
                self.assertFalse(self.from_shape(found, node, "AccountAssignmentShape"))

    def test_shared_role_has_one_permission_set_and_one_account(self):
        found = self.results(
            # Two users assigned the same permission set in the same account share its role.
            self.assignment("A1", ":Shared")
            + self.assignment("A2", ":Shared")
            + self.assignment("B1", ":TwoSets", permission_set="PS")
            + self.assignment("B2", ":TwoSets", permission_set="OtherPS")
            + self.assignment("C1", ":TwoAccounts", account="Prod")
            + self.assignment("C2", ":TwoAccounts", account="Dev")
            + ":Shared a :IAMRole . :TwoSets a :IAMRole . :TwoAccounts a :IAMRole ."
        )
        self.assertFalse(self.from_shape(found, "Shared", self.SHAPE))
        for node in ("TwoSets", "TwoAccounts"):
            with self.subTest(node=node):
                self.assertTrue(self.fired(found, node, "Violation", self.SHAPE))

    def test_provisioned_role_arn_is_an_identity_center_reserved_role(self):
        good = {
            "NoRegion": self.SSO + "AWSReservedSSO_Audit_1234567890abcdef",
            "Region": self.SSO + "eu-west-2/AWSReservedSSO_Audit_1234567890abcdef",
            "GovCloud": self.SSO.replace("arn:aws:", "arn:aws-us-gov:")
            + "us-gov-west-1/AWSReservedSSO_Audit_1234567890abcdef",
        }
        bad = {
            "Ordinary": self.ROLE + "LambdaExecutionRole",
            "NoPath": self.ROLE + "AWSReservedSSO_Audit_1234567890abcdef",
            "NoSuffix": self.SSO + "AWSReservedSSO_Audit",
            "OtherName": self.SSO + "Audit_1234567890abcdef",
            "ServiceRole": self.ROLE + "aws-service-role/sso.amazonaws.com/AWSServiceRoleForSSO",
        }
        found = self.results(
            "".join(
                self.assignment(f"{name}Assignment", f":{name}", permission_set=f"{name}PS")
                + f':{name} a :IAMRole ; :arn "{arn}" . '
                for name, arn in {**good, **bad}.items()
            )
            # Only provisioned roles are checked; any other role keeps its own name and path.
            + f':Unlinked a :IAMRole ; :arn "{bad["Ordinary"]}" .'
        )
        for node in bad:
            with self.subTest(node=node):
                self.assertIn((node, "arn", "Violation", self.SHAPE), found)
        for node in (*good, "Unlinked"):
            with self.subTest(node=node):
                self.assertFalse(self.from_shape(found, node, self.SHAPE))


class TestPrincipalShapesRejectBadData(ShapeCases):
    """REQ-059: the shapes for principals without an ARN fire on bad data and accept good data."""

    CLASSES = {
        "ServicePrincipal": "lambda.amazonaws.com",
        "PublicPrincipal": "*",
        "FederatedPrincipal": "accounts.google.com",
        "CanonicalUserPrincipal": "79a59df900b949e55d96a1e698fbacedfd6e09d98eacf8f8d5218e7cd47ef2be",
    }

    def test_each_kind_has_exactly_one_string_identifier_and_no_arn(self):
        lines = []
        for cls, good in self.CLASSES.items():
            lines += [
                f':Good{cls} a :{cls} ; :principalIdentifier "{good}" .',
                f":None{cls} a :{cls} .",
                f':Two{cls} a :{cls} ; :principalIdentifier "{good}", "{good}2" .',
                f":Number{cls} a :{cls} ; :principalIdentifier 123456789012 .",
                f':Arn{cls} a :{cls} ; :principalIdentifier "{good}" ; '
                '    :arn "arn:aws:iam::123456789012:role/R" .',
            ]
        found = self.results(" ".join(lines))
        for cls in self.CLASSES:
            for case in ("None", "Two", "Number"):
                with self.subTest(cls=cls, case=case):
                    self.assertIn(
                        (
                            f"{case}{cls}",
                            "principalIdentifier",
                            "Violation",
                            "NonResourcePrincipalShape",
                        ),
                        found,
                    )
            with self.subTest(cls=cls, case="Arn"):
                self.assertIn((f"Arn{cls}", "arn", "Violation", "NonResourcePrincipalShape"), found)
            # Nothing at all is reported for a good one: no AWSResourceShape warning for the ARN.
            with self.subTest(cls=cls, case="Good"):
                self.assertEqual([r for r in found if r[0] == f"Good{cls}"], [])

    def test_public_principal_is_the_wildcard(self):
        found = self.results(
            ':P a :PublicPrincipal ; :principalIdentifier "123456789012" . '
            ':Q a :PublicPrincipal ; :principalIdentifier "*.example.com" . '
            ':Typed a :PublicPrincipal ; :principalIdentifier "*"^^xsd:string .'
        )
        for node in ("P", "Q"):
            with self.subTest(node=node):
                self.assertIn(
                    (node, "principalIdentifier", "Violation", "PublicPrincipalShape"), found
                )
        self.assertEqual([r for r in found if r[0] == "Typed"], [])

    def test_unusual_service_and_federated_identifiers_warn(self):
        cases = {
            "ServicePrincipal": (
                [
                    "s3.ap-east-1.amazonaws.com",
                    "ecs-tasks.amazonaws.com",
                    "ec2.amazonaws.com.cn",
                ],
                ["*", "lambda", "lambda.amazonaws.com.evil.example", "lambda-amazonaws-com"],
            ),
            "FederatedPrincipal": (
                [
                    "cognito-identity.amazonaws.com",
                    "www.amazon.com",
                    "graph.facebook.com",
                    "arn:aws:iam::123456789012:saml-provider/CorporateADFS",
                    "arn:aws-us-gov:iam::123456789012:oidc-provider/token.example.com/path",
                ],
                ["*", "github.com", "arn:aws:iam::123456789012:role/R", "accounts.google.com.x"],
            ),
        }
        for cls, (usual, unusual) in cases.items():
            values = usual + unusual
            found = self.results(
                " ".join(
                    f':N{i} a :{cls} ; :principalIdentifier "{value}" .'
                    for i, value in enumerate(values)
                )
            )
            for i, value in enumerate(values):
                with self.subTest(cls=cls, value=value):
                    expected = (
                        [(f"N{i}", "principalIdentifier", "Warning", f"{cls}Shape")]
                        if value in unusual
                        else []
                    )
                    self.assertEqual([r for r in found if r[0] == f"N{i}"], expected)


class TestEffectiveAccessShapeRejectsBadData(ShapeCases):
    """REQ-045: effective access goes to an AWS resource that the data describes."""

    ACCESS = (
        "hasEffectiveAccess",
        "canList",
        "canRead",
        "canWrite",
        "canManagePermissions",
        "canTag",
    )

    def test_shape_covers_every_access_property(self):
        """A new access level must be added to the shape, both as a target and in its path."""
        shape = URIRef(AWS_NS + "EffectiveAccessShape")
        parent = URIRef(AWS_NS + "hasEffectiveAccess")
        declared = set(self.ontology_graph.transitive_subjects(RDFS.subPropertyOf, parent))
        self.assertEqual({URIRef(AWS_NS + name) for name in self.ACCESS}, declared)
        self.assertEqual(set(self.shapes_graph.objects(shape, SH.targetSubjectsOf)), declared)
        path = self.shapes_graph.value(self.shapes_graph.value(shape, SH.property), SH.path)
        members = self.shapes_graph.value(path, SH.alternativePath)
        self.assertEqual(set(self.shapes_graph.items(members)), declared)

    def test_object_must_be_a_described_resource(self):
        turtle = ":Bucket a :S3Bucket . :Run a :AccessEvaluation . "
        turtle += ':Public a :PublicPrincipal ; :principalIdentifier "*" . '
        bad = {"Untyped": ":Missing", "NotResource": ":Run", "Principal": ":Public", "Text": '"b"'}
        for prop in self.ACCESS:
            turtle += f":Good_{prop} a :IAMRole ; :{prop} :Bucket . "
            for case, value in bad.items():
                turtle += f":{case}_{prop} a :IAMRole ; :{prop} {value} . "
        # A principal with a good and a bad resource, and one that isn't an IAM identity.
        turtle += ":Mixed a :IAMRole ; :hasEffectiveAccess :Bucket, :Missing ; :canRead :Missing . "
        turtle += ":Public :hasEffectiveAccess :Bucket, :Missing . "
        found = self.results(turtle)
        reported = {r[0] for r in found if r[3] == "EffectiveAccessShape"}
        expected = {f"{case}_{prop}" for case in bad for prop in self.ACCESS}
        self.assertEqual(reported, expected | {"Mixed", "Public"})
        self.assertEqual({r[2] for r in found if r[3] == "EffectiveAccessShape"}, {"Violation"})


class TestAccessFindingShapesRejectBadData(ShapeCases):
    """REQ-061: the shapes for the provenance of derived access fire on bad data and accept good data."""

    PREFIXES = (
        ShapeCases.PREFIXES
        + "@prefix prov: <http://www.w3.org/ns/prov#> .\n"
        + "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    )
    LEVELS = {
        "List": "canList",
        "Read": "canRead",
        "Write": "canWrite",
        "Permissions management": "canManagePermissions",
        "Tagging": "canTag",
    }
    NODES = (
        ":Run a :AccessEvaluation ; prov:wasAssociatedWith :Tool . :Tool a prov:SoftwareAgent . "
        ":Run2 a :AccessEvaluation ; prov:wasAssociatedWith :Tool . "
        ":User a :IAMUser . :User2 a :IAMUser . :Bucket a :S3Bucket . :Bucket2 a :S3Bucket . "
    )
    GOOD = {
        ":reportsPrincipal": ":User",
        ":reportsResource": ":Bucket",
        "prov:wasGeneratedBy": ":Run",
        "prov:generatedAtTime": '"2026-12-01T00:00:00Z"^^xsd:dateTime',
    }
    STALE = URIRef(AWS_NS + "StaleAccessShape")
    ENDED = {"prov:invalidatedAtTime": '"2026-12-08T00:00:00Z"^^xsd:dateTime'}

    def finding(self, name, **changes):
        """A finding with the GOOD values, except for changes (None leaves the property out)."""
        values = {**self.GOOD, **changes.pop("values", {})}
        values.update({f":{key}": value for key, value in changes.items()})
        return (
            f":{name} a :AccessFinding ; "
            + " ; ".join(f"{p} {v}" for p, v in values.items() if v is not None)
            + " . "
        )

    def reported(self, found, node, shape="AccessFindingShape"):
        return sorted(
            (str(path), severity) for n, path, severity, s in found if n == node and s == shape
        )

    def test_finding_has_one_principal_resource_run_and_time(self):
        second = {
            ":reportsPrincipal": ":User2",
            ":reportsResource": ":Bucket2",
            "prov:wasGeneratedBy": ":Run2",
            "prov:generatedAtTime": '"2026-12-02T00:00:00Z"^^xsd:dateTime',
        }
        wrong = {
            ":reportsPrincipal": ":Run",
            ":reportsResource": ":Public",
            "prov:wasGeneratedBy": ":Tool",
            "prov:generatedAtTime": '"2026-12-01T00:00:00Z"',
        }
        turtle = self.NODES + ':Public a :PublicPrincipal ; :principalIdentifier "*" . '
        turtle += (
            ":User :hasEffectiveAccess :Bucket, :Bucket2 . :User2 :hasEffectiveAccess :Bucket . "
        )
        cases = {}
        for prop, value in self.GOOD.items():
            name = prop.split(":")[1]
            for case, new in (
                ("No", None),
                ("Two", f"{value}, {second[prop]}"),
                ("Wrong", wrong[prop]),
            ):
                cases[f"{case}_{name}"] = name
                turtle += self.finding(f"{case}_{name}", values={prop: new})
        found = self.results(turtle + self.finding("Good"))
        for node, name in cases.items():
            with self.subTest(node=node):
                self.assertIn((name, "Violation"), self.reported(found, node))
        self.assertEqual([r for r in found if r[0] == "Good"], [])

    def test_principal_can_be_a_resource_acting_through_its_role(self):
        found = self.results(
            self.NODES
            + ":Function a :LambdaFunction ; :hasEffectiveAccess :Bucket . "
            + ':Public a :PublicPrincipal ; :principalIdentifier "*" ; :hasEffectiveAccess :Bucket . '
            + self.finding("Fn", reportsPrincipal=":Function")
            + self.finding("Pub", reportsPrincipal=":Public")
        )
        for node in ("Fn", "Pub"):
            with self.subTest(node=node):
                self.assertEqual([r for r in found if r[0] == node], [])

    def test_only_an_ended_finding_can_outlive_what_it_describes(self):
        """History survives deletions; a wrong value is wrong whether or not the finding ended."""
        turtle = self.NODES + ":User :hasEffectiveAccess :Bucket ."
        cases = {
            "Principal": ":reportsPrincipal",
            "Resource": ":reportsResource",
            "Policy": "prov:wasDerivedFrom",
        }
        # Protégé types every individual it saves as owl:NamedIndividual, which describes nothing.
        missing = {
            "Untyped": "",
            "Named": ":{0} a owl:NamedIndividual . ",
            "Thing": ":{0} a owl:Thing, owl:NamedIndividual . ",
        }
        wrong = {"Wrong": ":Run", "Text": '"x"'}
        for name, prop in cases.items():
            for case, types in missing.items():
                gone = f"Gone{case}{name}"
                turtle += types.format(gone)
                turtle += (
                    f":{gone} :hasEffectiveAccess :Bucket . :User :hasEffectiveAccess :{gone} . "
                )
                turtle += self.finding(f"{case}{name}", values={prop: f":{gone}"})
                turtle += self.finding(
                    f"{case}{name}Ended", values={prop: f":{gone}", **self.ENDED}
                )
            for case, value in wrong.items():
                turtle += self.finding(f"{case}{name}", values={prop: value})
                turtle += self.finding(f"{case}{name}Ended", values={prop: value, **self.ENDED})
        found = self.results(turtle)
        for name, prop in cases.items():
            for case in missing:
                with self.subTest(case=f"{case}{name}"):
                    # From the SPARQL constraint, so without a path.
                    self.assertEqual(self.reported(found, f"{case}{name}"), [("None", "Violation")])
                    self.assertEqual(self.reported(found, f"{case}{name}Ended"), [])
            for case in wrong:
                for node in (f"{case}{name}", f"{case}{name}Ended"):
                    with self.subTest(case=node):
                        self.assertIn((prop.split(":")[1], "Violation"), self.reported(found, node))

    def test_finding_derives_from_policies_or_other_entities(self):
        found = self.results(
            self.NODES
            + ":User :hasEffectiveAccess :Bucket . :Policy a :CustomerManagedPolicy . "
            + ":Snapshot a prov:Collection . :Rules a prov:Plan . :Export a prov:Bundle . "
            + self.finding(
                "Good",
                values={"prov:wasDerivedFrom": ":Policy, :Bucket, :Snapshot, :Rules, :Export"},
            )
        )
        self.assertEqual([r for r in found if r[0] == "Good"], [])

    def test_only_ended_findings_can_come_from_a_deleted_tool(self):
        """An analyzer can be deleted like any other resource; the runs it made stay valid."""
        found = self.results(
            self.NODES
            + ":User :hasEffectiveAccess :Bucket . "
            + ":OldRun a :AccessEvaluation ; prov:wasAssociatedWith :DeletedAnalyzer . "
            + ":DeletedAnalyzer a owl:NamedIndividual . "
            + self.finding("Current", values={"prov:wasGeneratedBy": ":OldRun"})
            + self.finding("Ended", values={"prov:wasGeneratedBy": ":OldRun", **self.ENDED})
        )
        self.assertEqual(self.reported(found, "Current"), [("None", "Violation")])
        for node in ("Ended", "OldRun"):
            with self.subTest(node=node):
                self.assertEqual([r for r in found if r[0] == node], [])

    def test_access_level_is_one_of_the_five(self):
        found = self.results(
            self.NODES
            + ":User :hasEffectiveAccess :Bucket . "
            + self.finding("Unknown", reportsAccessLevel='"write"')
            + self.finding("Longer", reportsAccessLevel='"Read-only"')
            + self.finding("Prefixed", reportsAccessLevel='"No Read"')
            + self.finding("Tagged", reportsAccessLevel='"Read"@en')
        )
        for node in ("Unknown", "Longer", "Prefixed"):
            with self.subTest(node=node):
                # Nothing is reported for a missing can* property, because there is none to name.
                self.assertEqual(self.reported(found, node), [("reportsAccessLevel", "Violation")])

        self.assertIn(("reportsAccessLevel", "Violation"), self.reported(found, "Tagged"))

    def test_times_have_a_zone_and_are_in_order(self):
        generated, invalidated = "prov:generatedAtTime", "prov:invalidatedAtTime"

        def time(value):
            return f'"{value}"^^xsd:dateTime'

        bad = {
            "GeneratedNoZone": {generated: time("2026-12-01T00:00:00")},
            "EndedNoZone": {invalidated: time("2026-12-08T00:00:00")},
            "EndedString": {invalidated: '"2026-12-08T00:00:00Z"'},
            "EndedTwice": {
                invalidated: f"{time('2026-12-08T00:00:00Z')}, {time('2026-12-09T00:00:00Z')}"
            },
            # Not a date at all: still one ordinary result, not an exception that loses the report.
            "EndedMonth13": {invalidated: time("2026-13-02T00:00:00Z")},
            "EndedWord": {invalidated: time("yesterday")},
            "GeneratedWord": {generated: time("yesterday"), **self.ENDED},
            "Backwards": {invalidated: time("2026-11-30T23:59:59Z")},
            # Later on the clock, but earlier once the zones are taken into account.
            "BackwardsZone": {invalidated: time("2026-12-01T01:00:00+02:00")},
        }
        good = {
            "Offset": {generated: time("2026-12-01T00:00:00-05:00")},
            "Ended": self.ENDED,
            "SameTime": {invalidated: self.GOOD[generated]},
        }
        found = self.results(
            self.NODES
            + ":User :hasEffectiveAccess :Bucket . "
            + "".join(self.finding(n, values=v) for n, v in {**bad, **good}.items())
        )
        for node in bad:
            with self.subTest(node=node):
                if node.startswith("Backwards"):
                    path = "None"  # From a SPARQL constraint.
                else:
                    path = ("generated" if node.startswith("Gen") else "invalidated") + "AtTime"
                self.assertEqual(set(self.reported(found, node)), {(path, "Violation")})
        for node in good:
            with self.subTest(node=node):
                self.assertEqual([r for r in found if r[0] == node], [])

    def test_current_finding_has_its_direct_access(self):
        turtle = self.NODES
        for i, (level, prop) in enumerate(self.LEVELS.items()):
            wrong = next(p for p in self.LEVELS.values() if p != prop)
            turtle += (
                f":Res{i} a :S3Bucket . :Has{i} a :IAMRole ; :{prop} :Res{i} ; "
                f"    :hasEffectiveAccess :Res{i} . "
                f":Lacks{i} a :IAMRole ; :{wrong} :Res{i} ; :hasEffectiveAccess :Res{i} . "
                + self.finding(
                    f"Good{i}",
                    reportsPrincipal=f":Has{i}",
                    reportsResource=f":Res{i}",
                    reportsAccessLevel=f'"{level}"',
                )
                + self.finding(
                    f"Bad{i}",
                    reportsPrincipal=f":Lacks{i}",
                    reportsResource=f":Res{i}",
                    reportsAccessLevel=f'"{level}"^^xsd:string',
                )
            )
        # Without a level, and with the specific level but not hasEffectiveAccess.
        turtle += ":User2 :canRead :Bucket . "
        turtle += self.finding("NoAccess")
        turtle += self.finding("NoParent", reportsPrincipal=":User2", reportsAccessLevel='"Read"')
        # Once access has ended, its direct properties are meant to be gone.
        turtle += self.finding("Ended", values=self.ENDED, reportsAccessLevel='"Write"')
        found = self.results(turtle)
        for node in [f"Bad{i}" for i in range(len(self.LEVELS))] + ["NoAccess", "NoParent"]:
            with self.subTest(node=node):
                self.assertTrue(self.fired(found, node, "Violation", "AccessFindingShape"))
        for node in [f"Good{i}" for i in range(len(self.LEVELS))] + ["Ended"]:
            with self.subTest(node=node):
                self.assertEqual([r for r in found if r[0] == node], [])

    def test_access_left_behind_by_an_ended_finding_warns(self):
        """Issue #15: access whose policy was detached looks the same as fresh access."""
        turtle = self.NODES
        expected = {}

        def case(name, stale, levels, properties, *others):
            """An ended finding, the access still recorded, and other findings for the same pair."""
            nonlocal turtle
            pair = {"reportsPrincipal": f":{name}Role", "reportsResource": f":{name}Bucket"}
            turtle += f":{name}Role a :IAMRole . :{name}Bucket a :S3Bucket . " + "".join(
                f":{name}Role :{p} :{name}Bucket . " for p in properties
            )
            level = {"reportsAccessLevel": ", ".join(f'"{x}"' for x in levels) or None}
            turtle += self.finding(name, values=self.ENDED, **pair, **level)
            for i, other in enumerate(others):
                # A typed literal is the same RDF 1.1 value, but rdflib keeps the two terms apart.
                other_level = f'"{other[0]}"^^xsd:string' if other[0] else None
                turtle += self.finding(
                    f"{name}Other{i}",
                    values=other[1],
                    **pair,
                    reportsAccessLevel=other_level,
                )
            expected[name] = stale

        parent = "hasEffectiveAccess"
        for i, (level, prop) in enumerate(self.LEVELS.items()):
            case(f"Level{i}", True, [level], [prop])
            case(f"Supported{i}", False, [level], [prop, parent], (level, {}))
            # The property left has no finding, which is allowed, and needs hasEffectiveAccess beside
            # it (REQ-045).
            ended = "Read" if level != "Read" else "Write"
            case(f"Unexplained{i}", False, [ended], [prop, parent])
        case("ParentOnly", True, [], [parent])
        case("Gone", False, ["Write"], [])
        # Current access at another level supports hasEffectiveAccess, but not canWrite.
        case("OtherLevelKept", True, ["Write"], ["canWrite", "canRead", parent], ("Read", {}))
        case("OtherLevelOnly", False, ["Write"], ["canRead", parent], ("Read", {}))
        # An ended finding without a level ends every level that no current finding reports.
        case("NoLevel", True, [], ["canWrite"])
        case("NoLevelOther", True, [], ["canWrite", "canRead", parent], ("Read", {}))
        case("NoLevelSupported", False, [], ["canRead", parent], ("Read", {}))
        case("LevelStillSomeAccess", False, ["Write"], [parent], (None, {}))
        case("NoLevelStillAccess", False, [], ["canWrite", parent], (None, {}))
        # But a current finding without a level doesn't say that the access is still Write.
        # Read ended, and then all access; the last run says that there is some again.
        case("BothKinds", False, ["Read"], ["canWrite", parent], (None, self.ENDED), (None, {}))
        # A finding without a level says nothing about links other than access.
        case("NoLevelOtherLink", False, [], ["uses"])
        case("LevelStillAccess", True, ["Write"], ["canWrite", parent], (None, {}))
        case("BothEnded", True, ["Write"], ["canWrite"], ("Write", self.ENDED))
        # The levels of one finding are judged separately.
        case("OneOfTwo", True, ["Read", "Write"], ["canRead", "canWrite", parent], ("Read", {}))
        # An unknown level names no property, so other links between the two are not reported.
        case("UnknownLevel", False, ["Full"], ["uses"])
        # A tool that reports the access again closes its earlier finding: the new one supports it,
        # and once that has ended too, nothing does.
        case(
            "Replaced", False, ["Write"], ["canWrite", parent], ("Write", {}), ("Write", self.ENDED)
        )
        # A current finding for another principal or resource is no support.
        turtle += ":P a :IAMRole ; :canWrite :B ; :hasEffectiveAccess :B . :B a :S3Bucket . "
        turtle += ":P :canWrite :B2 ; :hasEffectiveAccess :B2 . :B2 a :S3Bucket . "
        turtle += ":P2 a :IAMRole ; :canWrite :B ; :hasEffectiveAccess :B . "
        write = {"reportsAccessLevel": '"Write"'}
        turtle += self.finding(
            "Alone", values=self.ENDED, reportsPrincipal=":P", reportsResource=":B", **write
        )
        turtle += self.finding("SameP", reportsPrincipal=":P", reportsResource=":B2", **write)
        turtle += self.finding("SameB", reportsPrincipal=":P2", reportsResource=":B", **write)
        expected["Alone"] = True

        # Access without a finding isn't stale because another principal's or resource's has ended.
        turtle += ":Q a :IAMRole ; :canWrite :QB ; :hasEffectiveAccess :QB . "
        turtle += ":QB a :S3Bucket . :QB2 a :S3Bucket . :Q2 a :IAMRole . "
        for name, principal, resource in (("QOther", ":Q", ":QB2"), ("Q2Same", ":Q2", ":QB")):
            turtle += self.finding(
                name,
                values=self.ENDED,
                reportsPrincipal=principal,
                reportsResource=resource,
                **write,
            )

        found = self.results(turtle)
        self.assertEqual(self.from_shape(found, "Q", "StaleAccessShape"), [])
        for node, stale in expected.items():
            with self.subTest(node=node):
                principal = "P" if node == "Alone" else f"{node}Role"
                self.assertEqual(self.fired(found, principal, "Warning", "StaleAccessShape"), stale)
                # Never a violation: another source may still support the access.
                bad_level = [("reportsAccessLevel", "Violation")] if node == "UnknownLevel" else []
                self.assertEqual(self.reported(found, node), bad_level)

    def stale_warnings(self, turtle):
        """(principal, resource, message) for each StaleAccessShape result."""
        data = self.ontology_graph + Graph().parse(
            data=self.PREFIXES + self.NODES + turtle, format="turtle"
        )
        _, report, _ = validate(data, shacl_graph=self.shapes_graph, allow_warnings=True)
        return [
            (
                str(report.value(result, SH.focusNode)).split("#")[-1],
                str(report.value(result, SH.value)).split("#")[-1],
                str(report.value(result, SH.resultMessage)),
            )
            for result in report.subjects(SH.sourceShape, self.STALE)
        ]

    def test_stale_warning_names_the_property_to_remove(self):
        """hasEffectiveAccess is named only once no can* property is left that needs it."""
        write = self.finding("Ended", values=self.ENDED, reportsAccessLevel='"Write"')
        parent = ":User :hasEffectiveAccess :Bucket . "
        cases = {
            "canWrite": ":User :canWrite :Bucket ; :canRead :Bucket . ",
            "hasEffectiveAccess": "",
        }
        for prop, links in cases.items():
            with self.subTest(prop=prop):
                warnings = self.stale_warnings(parent + links + write)
                self.assertEqual([w[:2] for w in warnings], [("User", "Bucket")])
                self.assertIn(f"#{prop} ", warnings[0][2])

    def test_stale_warning_ignores_other_vocabularies(self):
        """A property that only shares the name canWrite isn't this ontology's."""
        turtle = ":User <http://example.org/other#canWrite> :Bucket . "
        turtle += self.finding("Ended", values=self.ENDED, reportsAccessLevel='"Write"')
        self.assertEqual(self.stale_warnings(turtle), [])

    def test_stale_access_is_reported_once_however_long_its_history(self):
        """Each run closes a tool's earlier finding, so ended findings accumulate."""
        access = ":User :canWrite :Bucket, :Bucket2 ; :hasEffectiveAccess :Bucket, :Bucket2 . "
        history = "".join(
            self.finding(
                f"{bucket}Ended{i}",
                values=self.ENDED,
                reportsResource=f":{bucket}",
                reportsAccessLevel='"Write"',
            )
            for bucket in ("Bucket", "Bucket2")
            for i in range(5)
        )
        current = self.finding("Now", reportsResource=":Bucket2", reportsAccessLevel='"Write"')
        self.assertEqual(
            [w[:2] for w in self.stale_warnings(access + history + current)], [("User", "Bucket")]
        )

    def test_evaluation_names_the_agent_that_ran_it(self):
        found = self.results(
            ":None a :AccessEvaluation . "
            ":NotAgent a :AccessEvaluation ; prov:wasAssociatedWith :Bucket . :Bucket a :S3Bucket . "
            ':Text a :AccessEvaluation ; prov:wasAssociatedWith "access-tool" . '
            ":Software a :AccessEvaluation ; prov:wasAssociatedWith :Tool . "
            ":Tool a prov:SoftwareAgent . "
            ":Analyzer a :AccessEvaluation ; prov:wasAssociatedWith :Aa . :Aa a :IAMAccessAnalyzer . "
            ":Reviewer a :AccessEvaluation ; prov:wasAssociatedWith :Someone, :Tool . "
            ":Someone a prov:Agent . "
            ":Human a :AccessEvaluation ; prov:wasAssociatedWith :Alice . :Alice a prov:Person . "
            ":Firm a :AccessEvaluation ; prov:wasAssociatedWith :Audit . "
            ":Audit a prov:Organization ."
        )
        for node in ("None", "NotAgent", "Text"):
            with self.subTest(node=node):
                self.assertTrue(self.fired(found, node, "Violation", "AccessEvaluationShape"))
        for node in ("Software", "Analyzer", "Reviewer", "Human", "Firm"):
            with self.subTest(node=node):
                self.assertEqual([r for r in found if r[0] == node], [])


class TestSevenServiceShapesRejectBadData(ShapeCases):
    """REQ-055: the S3 Vectors, S3 Tables, MWAA, IoT, SES, Payment Cryptography and Clean Rooms
    shapes fire on bad data and accept good data.

    The snippets carry no ARNs, so valid cases are checked for this round's shapes only
    (AWSResourceShape reports a missing ARN as a Warning).
    """

    def test_vector_index_is_in_one_bucket_with_a_dimension_from_1_to_4096(self):
        found = self.results(
            ":Orphan a :S3VectorIndex ; :vectorDimension 8 . "
            ":Shared a :S3VectorIndex ; :vectorDimension 8 . "
            ":B1 a :S3VectorBucket ; :hasVectorIndex :Shared, :Big, :Zero, :Text, :Good . "
            ":B2 a :S3VectorBucket ; :hasVectorIndex :Shared . "
            ":Big a :S3VectorIndex ; :vectorDimension 4097 . "
            ":Zero a :S3VectorIndex ; :vectorDimension 0 . "
            ':Text a :S3VectorIndex ; :vectorDimension "1024" . '
            ':Good a :S3VectorIndex ; :vectorDimension 4096 ; :distanceMetric "cosine" .'
        )
        for node in ("Orphan", "Shared", "Big", "Zero", "Text"):
            with self.subTest(node=node):
                self.assertTrue(self.fired(found, node, "Violation", "S3VectorIndexShape"))
        self.assertFalse(self.from_shape(found, "Good", "S3VectorIndexShape"))

    def test_vector_index_without_dimension_or_metric_warns(self):
        found = self.results(
            ":B a :S3VectorBucket ; :hasVectorIndex :Bare, :Good . "
            ":Bare a :S3VectorIndex . "
            ':Good a :S3VectorIndex ; :vectorDimension 1024 ; :distanceMetric "cosine" .'
        )
        # CreateIndex requires both, so a missing one is reported, but only as a warning.
        self.assertIn(("Bare", "vectorDimension", "Warning", "S3VectorIndexShape"), found)
        self.assertIn(("Bare", "distanceMetric", "Warning", "S3VectorIndexShape"), found)
        self.assertFalse(self.fired(found, "Bare", "Violation", "S3VectorIndexShape"))
        self.assertFalse(self.from_shape(found, "Good", "S3VectorIndexShape"))

    def test_table_is_in_one_bucket_and_one_namespace(self):
        found = self.results(
            ':Orphan a :S3Table ; :tableNamespace "sales" . '
            ':Shared a :S3Table ; :tableNamespace "sales" . '
            ":B1 a :S3TableBucket ; :hasS3Table :Shared, :TwoNs, :NoNs, :Good . "
            ":B2 a :S3TableBucket ; :hasS3Table :Shared . "
            ':TwoNs a :S3Table ; :tableNamespace "sales", "finance" . '
            ":NoNs a :S3Table . "
            ':Good a :S3Table ; :tableNamespace "sales" ; :tableFormat "ICEBERG" .'
        )
        self.assertTrue(self.fired(found, "Orphan", "Violation", "S3TableShape"))
        self.assertTrue(self.fired(found, "Shared", "Violation", "S3TableShape"))
        self.assertIn(("TwoNs", "tableNamespace", "Violation", "S3TableShape"), found)
        self.assertIn(("NoNs", "tableNamespace", "Warning", "S3TableShape"), found)
        self.assertFalse(self.from_shape(found, "Good", "S3TableShape"))

    def test_mwaa_environment_has_one_role_one_dag_bucket_and_one_vpc(self):
        found = self.results(
            ":Roles a :MWAAEnvironment ; :hasExecutionRole :R1, :R2 ; :readsDagsFrom :S1 . "
            ":Bare a :MWAAEnvironment . "
            ":Buckets a :MWAAEnvironment ; :hasExecutionRole :R1 ; :readsDagsFrom :S1, :S2 . "
            ":Vpcs a :MWAAEnvironment ; :hasExecutionRole :R1 ; :readsDagsFrom :S1 ; "
            "    :belongsToVPC :V1, :V2 . "
            ":Good a :MWAAEnvironment ; :hasExecutionRole :R1 ; :readsDagsFrom :S1 ; "
            "    :belongsToVPC :V1 . "
            ":R1 a :IAMRole . :R2 a :IAMRole . :S1 a :S3Bucket . :S2 a :S3Bucket . "
            ":V1 a :VPC . :V2 a :VPC ."
        )
        self.assertIn(("Roles", "hasExecutionRole", "Violation", "MWAAEnvironmentShape"), found)
        self.assertIn(("Bare", "hasExecutionRole", "Warning", "MWAAEnvironmentShape"), found)
        self.assertIn(("Bare", "readsDagsFrom", "Warning", "MWAAEnvironmentShape"), found)
        self.assertIn(("Buckets", "readsDagsFrom", "Violation", "MWAAEnvironmentShape"), found)
        self.assertIn(("Vpcs", "belongsToVPC", "Violation", "MWAAEnvironmentShape"), found)
        self.assertFalse(self.from_shape(found, "Good", "MWAAEnvironmentShape"))

    def test_ses_identity_has_at_most_one_default_configuration_set(self):
        found = self.results(
            ":Two a :SESIdentity ; :usesConfigurationSet :C1, :C2 . "
            ":Good a :SESIdentity ; :usesConfigurationSet :C1 . "
            ":C1 a :SESConfigurationSet . :C2 a :SESConfigurationSet ."
        )
        self.assertIn(("Two", "usesConfigurationSet", "Violation", "SESIdentityShape"), found)
        self.assertFalse(self.from_shape(found, "Good", "SESIdentityShape"))

    def test_payment_alias_points_to_at_most_one_key(self):
        found = self.results(
            ":Two a :PaymentCryptographyAlias ; :aliasForPaymentKey :K1, :K2 . "
            ":Good a :PaymentCryptographyAlias ; :aliasForPaymentKey :K1 . "
            # An alias with no key is allowed: the Alias object's KeyArn is optional.
            ":Unset a :PaymentCryptographyAlias . "
            ":K1 a :PaymentCryptographyKey . :K2 a :PaymentCryptographyKey ."
        )
        self.assertIn(
            ("Two", "aliasForPaymentKey", "Violation", "PaymentCryptographyAliasShape"), found
        )
        for node in ("Good", "Unset"):
            self.assertFalse(self.from_shape(found, node, "PaymentCryptographyAliasShape"))

    def test_clean_rooms_parents_are_single(self):
        found = self.results(
            ":Loose a :CleanRoomsMembership . "
            ":Both a :CleanRoomsMembership ; :memberOfCollaboration :C1, :C2 . "
            ":GoodM a :CleanRoomsMembership ; :memberOfCollaboration :C1 . "
            ":LooseT a :CleanRoomsAnalysisTemplate . "
            ":GoodT a :CleanRoomsAnalysisTemplate ; :analysisTemplateOf :GoodM . "
            ":BothT a :CleanRoomsAnalysisTemplate ; :analysisTemplateOf :GoodM, :Both . "
            ":TwoTables a :CleanRoomsConfiguredTable ; :configuredFromTable :G1, :G2 . "
            # A configured table over a Snowflake or Databricks table has no Glue table.
            ":External a :CleanRoomsConfiguredTable . "
            ":C1 a :CleanRoomsCollaboration . :C2 a :CleanRoomsCollaboration . "
            ":G1 a :GlueTable . :G2 a :GlueTable ."
        )
        self.assertIn(
            ("Loose", "memberOfCollaboration", "Violation", "CleanRoomsMembershipShape"), found
        )
        self.assertIn(
            ("Both", "memberOfCollaboration", "Violation", "CleanRoomsMembershipShape"), found
        )
        self.assertIn(
            ("LooseT", "analysisTemplateOf", "Violation", "CleanRoomsAnalysisTemplateShape"),
            found,
        )
        self.assertIn(
            ("BothT", "analysisTemplateOf", "Violation", "CleanRoomsAnalysisTemplateShape"),
            found,
        )
        self.assertIn(
            ("TwoTables", "configuredFromTable", "Violation", "CleanRoomsConfiguredTableShape"),
            found,
        )
        self.assertFalse(self.from_shape(found, "GoodM", "CleanRoomsMembershipShape"))
        self.assertFalse(self.from_shape(found, "GoodT", "CleanRoomsAnalysisTemplateShape"))
        self.assertFalse(self.from_shape(found, "External", "CleanRoomsConfiguredTableShape"))

    # (class, property, a known value, shape); each case also gets an unknown value.
    ENUMERATIONS = [
        ("S3VectorIndex", "distanceMetric", "euclidean", "S3VectorIndexShape"),
        ("S3Table", "tableFormat", "ICEBERG", "S3TableShape"),
        ("MWAAEnvironment", "webserverAccessMode", "PUBLIC_ONLY", "MWAAEnvironmentShape"),
        ("IoTCertificate", "certificateStatus", "REVOKED", "IoTCertificateShape"),
        ("SESIdentity", "sesIdentityType", "EMAIL_ADDRESS", "SESIdentityShape"),
        ("SESIdentity", "sesVerificationStatus", "TEMPORARY_FAILURE", "SESIdentityShape"),
        (
            "PaymentCryptographyKey",
            "paymentKeyState",
            "DELETE_PENDING",
            "PaymentCryptographyKeyShape",
        ),
        (
            "CleanRoomsConfiguredTable",
            "analysisRuleType",
            "CUSTOM",
            "CleanRoomsConfiguredTableShape",
        ),
    ]

    def test_unknown_enumerated_values_warn_without_rejecting(self):
        for cls, prop, _, shape in self.ENUMERATIONS:
            with self.subTest(prop=prop):
                found = self.results(f':X a :{cls} ; :{prop} "SOME_NEW_VALUE" .')
                self.assertIn(("X", prop, "Warning", shape), found)
                self.assertNotIn(("X", prop, "Violation", shape), found)

    def test_every_known_enumerated_value_is_accepted(self):
        known = {
            "distanceMetric": ["cosine", "euclidean"],
            "tableFormat": ["ICEBERG"],
            "webserverAccessMode": ["PRIVATE_ONLY", "PUBLIC_ONLY", "PUBLIC_AND_PRIVATE"],
            "certificateStatus": [
                "ACTIVE",
                "INACTIVE",
                "REVOKED",
                "PENDING_TRANSFER",
                "REGISTER_INACTIVE",
                "PENDING_ACTIVATION",
            ],
            "sesIdentityType": ["EMAIL_ADDRESS", "DOMAIN", "MANAGED_DOMAIN"],
            "sesVerificationStatus": [
                "PENDING",
                "SUCCESS",
                "FAILED",
                "TEMPORARY_FAILURE",
                "NOT_STARTED",
            ],
            "paymentKeyState": [
                "CREATE_IN_PROGRESS",
                "CREATE_COMPLETE",
                "DELETE_PENDING",
                "DELETE_COMPLETE",
            ],
            "analysisRuleType": ["AGGREGATION", "LIST", "CUSTOM"],
        }
        for cls, prop, _, shape in self.ENUMERATIONS:
            for value in known[prop]:
                with self.subTest(prop=prop, value=value):
                    found = self.results(f':X a :{cls} ; :{prop} "{value}" .')
                    self.assertFalse([r for r in found if r[1] == prop and r[3] == shape])

    def test_enumerated_and_typed_values_are_single_and_typed(self):
        found = self.results(
            ':Metric a :S3VectorIndex ; :distanceMetric "cosine", "euclidean" . '
            ":Mode a :MWAAEnvironment ; :webserverAccessMode 1 . "
            ':Status a :IoTCertificate ; :certificateStatus "ACTIVE", "REVOKED" . '
            ':Usage a :PaymentCryptographyKey ; :paymentKeyUsage "TR31_P0_PIN_ENCRYPTION_KEY", '
            '    "TR31_D0_SYMMETRIC_DATA_ENCRYPTION_KEY" . '
            ':Export a :PaymentCryptographyKey ; :isExportable "false" . '
            ":Rule a :CleanRoomsConfiguredTable ; :analysisRuleType 3 . "
            ":Version a :MWAAEnvironment ; :airflowVersion 2.11 . "
            ":Dims a :S3VectorIndex ; :vectorDimension 8, 16 . "
            ':Format a :S3Table ; :tableFormat "ICEBERG", "DELTA" . '
            ':Class a :MWAAEnvironment ; :environmentClass "mw1.small", "mw1.large" . '
            ':IdType a :SESIdentity ; :sesIdentityType "DOMAIN", "EMAIL_ADDRESS" . '
            ":Verified a :SESIdentity ; :sesVerificationStatus true . "
            ':State a :PaymentCryptographyKey ; :paymentKeyState "CREATE_COMPLETE", "DELETE_PENDING" .'
        )
        expected = [
            ("Metric", "distanceMetric", "S3VectorIndexShape"),
            ("Mode", "webserverAccessMode", "MWAAEnvironmentShape"),
            ("Status", "certificateStatus", "IoTCertificateShape"),
            ("Usage", "paymentKeyUsage", "PaymentCryptographyKeyShape"),
            ("Export", "isExportable", "PaymentCryptographyKeyShape"),
            ("Rule", "analysisRuleType", "CleanRoomsConfiguredTableShape"),
            ("Version", "airflowVersion", "MWAAEnvironmentShape"),
            ("Dims", "vectorDimension", "S3VectorIndexShape"),
            ("Format", "tableFormat", "S3TableShape"),
            ("Class", "environmentClass", "MWAAEnvironmentShape"),
            ("IdType", "sesIdentityType", "SESIdentityShape"),
            ("Verified", "sesVerificationStatus", "SESIdentityShape"),
            ("State", "paymentKeyState", "PaymentCryptographyKeyShape"),
        ]
        for node, prop, shape in expected:
            with self.subTest(node=node):
                self.assertIn((node, prop, "Violation", shape), found)
