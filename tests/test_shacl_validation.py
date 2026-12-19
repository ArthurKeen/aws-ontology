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

from rdflib import OWL, RDF, RDFS, BNode, Graph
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
    """The CodeBuild and QuickSight shapes fire on bad data and accept good data.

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
