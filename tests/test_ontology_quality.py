#!/usr/bin/env python3
"""
Comprehensive ontology quality tests for AWS Ontology.
Tests structure, consistency, completeness, and compliance.
"""

import sys
import unittest
from itertools import combinations
from pathlib import Path

# Add project root to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from tests.base_test import BaseOntologyTest

try:
    from rdflib import OWL, RDF, RDFS, Namespace, URIRef
    from rdflib.namespace import XSD

    RDFLIB_AVAILABLE = True
except ImportError:
    RDFLIB_AVAILABLE = False


@unittest.skipUnless(RDFLIB_AVAILABLE, "rdflib not available")
class TestOntologyQuality(BaseOntologyTest):
    """Comprehensive ontology quality tests."""

    def test_ontology_metadata(self):
        """Test that ontology has proper metadata."""
        # Check ontology declaration exists
        ontology_uri = URIRef("https://w3id.org/arango-solutions/aws-ontology")
        self.assertTrue(
            (ontology_uri, RDF.type, OWL.Ontology) in self.graph, "Ontology declaration not found"
        )

        # Check required metadata
        metadata_props = [
            (ontology_uri, RDFS.label),
            (ontology_uri, RDFS.comment),
            (ontology_uri, OWL.versionInfo),
        ]

        for subject, predicate in metadata_props:
            self.assertTrue(
                any(self.graph.triples((subject, predicate, None))),
                f"Missing metadata: {predicate}",
            )

    def test_class_consistency(self):
        """Test class definitions for consistency."""
        classes = list(self.graph.subjects(RDF.type, OWL.Class))

        # Ensure we have classes
        self.assertGreater(len(classes), 20, "Expected more than 20 classes")

        # Check that all classes have labels
        missing_labels = []
        for cls in classes:
            if not any(self.graph.triples((cls, RDFS.label, None))):
                missing_labels.append(cls)

        self.assertEqual(len(missing_labels), 0, f"Classes missing labels: {missing_labels}")

        # Check that all classes have comments
        missing_comments = []
        for cls in classes:
            if not any(self.graph.triples((cls, RDFS.comment, None))):
                missing_comments.append(cls)

        self.assertEqual(len(missing_comments), 0, f"Classes missing comments: {missing_comments}")

    def test_property_consistency(self):
        """Test property definitions for consistency."""
        # Get all object and data properties
        obj_props = list(self.graph.subjects(RDF.type, OWL.ObjectProperty))
        data_props = list(self.graph.subjects(RDF.type, OWL.DatatypeProperty))

        all_props = obj_props + data_props

        # Ensure we have properties
        self.assertGreater(len(all_props), 15, "Expected more than 15 properties")

        # Check that all properties have labels
        missing_labels = []
        for prop in all_props:
            if not any(self.graph.triples((prop, RDFS.label, None))):
                missing_labels.append(prop)

        self.assertEqual(len(missing_labels), 0, f"Properties missing labels: {missing_labels}")

        # Check that all properties have comments
        missing_comments = []
        for prop in all_props:
            if not any(self.graph.triples((prop, RDFS.comment, None))):
                missing_comments.append(prop)

        self.assertEqual(
            len(missing_comments), 0, f"Properties missing comments: {missing_comments}"
        )

    def declares(self, prop, predicate) -> bool:
        """Whether prop has a domain/range, directly or via a super- or equivalent property.

        Both rdfs:subPropertyOf and owl:equivalentProperty carry domain and range over under
        RDFS/OWL semantics, so a declaration there counts.
        """
        related = set(self.graph.transitive_objects(prop, RDFS.subPropertyOf))
        for other in list(related):
            related |= set(self.graph.objects(other, OWL.equivalentProperty))
            related |= set(self.graph.subjects(OWL.equivalentProperty, other))
        return any((other, predicate, None) in self.graph for other in related)

    def test_domain_range_consistency(self):
        """REQ-016: properties specify both rdfs:domain and rdfs:range.

        Deliberately generic properties and inverse properties (whose domain and range follow
        from their inverse) are exempt.
        """
        props = list(self.graph.subjects(RDF.type, OWL.ObjectProperty)) + list(
            self.graph.subjects(RDF.type, OWL.DatatypeProperty)
        )

        for prop in props:
            # Skip properties that intentionally have no domain/range restrictions
            # or are inverse properties where domain/range can be inferred
            prop_name = str(prop).split("#")[-1]
            inverse_props = [
                "containedBy",
                "containerImageUsedBy",
                "controls",
                "createdAfter",
                "dependencyOf",
                "enforcedBy",
                "hasMember",
                "hasSource",
                "hasSubscriber",
                "managedBy",
                "methodOf",
                "migratedTo",
                "monitoredBy",
                "nodeGroupOf",
                "optimizes",
                "podRunsOn",
                "precedes",
                "queueReceivesFrom",
                "receivesCostFrom",
                "receivesEventFrom",
                "regionOf",
                "replaces",
                "repositoryContains",
                "resourceOf",
                "ruleOf",
                "securityGroupRuleOf",
                "stageOf",
                "stepFunctionTriggeredBy",
                "targetOf",
                "taskDefinitionOf",
                "topicReceivesFrom",
                "usedBy",
            ]
            if (
                prop_name
                in [
                    "uses",
                    "manages",
                    "dependsOn",
                    "contains",
                    "attachedTo",
                    "isSourceFor",
                    "subscribesTo",
                ]
                + inverse_props
            ):
                continue

            self.assertTrue(
                self.declares(prop, RDFS.domain), f"Property {prop_name} has no rdfs:domain"
            )
            self.assertTrue(
                self.declares(prop, RDFS.range), f"Property {prop_name} has no rdfs:range"
            )

    def test_class_hierarchy_consistency(self):
        """Test that class hierarchy is properly structured."""
        # Check that AWSResource is the root class for most classes
        aws_resource = self.aws.AWSResource

        # Get all classes that should be subclasses of AWSResource
        resource_classes = [
            self.aws.ComputeResource,
            self.aws.StorageResource,
            self.aws.NetworkingResource,
            self.aws.SecurityResource,
            self.aws.IdentityResource,
            self.aws.DatabaseResource,
            self.aws.MonitoringResource,
        ]

        for cls in resource_classes:
            self.assertTrue(
                (cls, RDFS.subClassOf, aws_resource) in self.graph,
                f"{cls} should be subclass of AWSResource",
            )

        # Check that infrastructure classes are also subclasses of AWSResource
        infrastructure_classes = [
            self.aws.AWSAccount,
            self.aws.AWSRegion,
            self.aws.AvailabilityZone,
        ]

        for cls in infrastructure_classes:
            self.assertTrue(
                (cls, RDFS.subClassOf, aws_resource) in self.graph,
                f"{cls} should be subclass of AWSResource",
            )

    def test_inverse_properties(self):
        """Test that inverse properties are properly defined."""
        # Define expected inverse property pairs
        expected_inverses = [
            (self.aws.hasRegion, self.aws.regionOf),
            (self.aws.hasAvailabilityZone, self.aws.availabilityZoneOf),
            (self.aws.contains, self.aws.containedBy),
            (self.aws.attachedTo, self.aws.attachmentOf),
            (self.aws.memberOf, self.aws.hasMember),
            (self.aws.uses, self.aws.usedBy),
            (self.aws.manages, self.aws.managedBy),
            (self.aws.monitors, self.aws.monitoredBy),
            (self.aws.dependsOn, self.aws.dependencyOf),
            (self.aws.isSourceFor, self.aws.hasSource),
        ]

        for prop1, prop2 in expected_inverses:
            # Check if inverse relationship is declared
            inverse_declared = (prop1, OWL.inverseOf, prop2) in self.graph or (
                prop2,
                OWL.inverseOf,
                prop1,
            ) in self.graph

            self.assertTrue(
                inverse_declared, f"Inverse relationship not declared between {prop1} and {prop2}"
            )

    # REQ-047: (domain, range, parent property or None) for each relationship of the REQ-046 classes.
    MONITOR_ROUND_PROPERTIES = {
        "usesCertificate": ("AWSResource", "ACMCertificate", "uses"),
        "issuedByCertificateAuthority": (
            "ACMCertificate",
            "PrivateCertificateAuthority",
            "dependsOn",
        ),
        "trustsCertificateAuthority": (
            "RolesAnywhereTrustAnchor",
            "PrivateCertificateAuthority",
            "dependsOn",
        ),
        "accessPointFor": ("S3AccessPoint", "AWSResource", "dependsOn"),
        "restrictedToVPC": ("S3AccessPoint", "VPC", None),
        "hasZoneOfTrust": ("IAMAccessAnalyzer", "AWSResource", None),
        "storesVectorsIn": ("BedrockKnowledgeBase", "AWSResource", "uses"),
        "hasAcceleratorEndpoint": ("GlobalAccelerator", "AWSResource", "dependsOn"),
        "peersWithTransitGateway": ("CloudWANCoreNetwork", "TransitGateway", None),
    }

    def assert_categories(self, classes: dict[str, str]):
        """Each class is an OWL class directly under exactly the given category."""
        for name, category in classes.items():
            with self.subTest(cls=name):
                cls = self.aws[name]
                self.assertIn((cls, RDF.type, OWL.Class), self.graph)
                self.assertEqual(
                    set(self.graph.objects(cls, RDFS.subClassOf)), {self.aws[category]}
                )

    def assert_relationships(self, properties: dict[str, tuple[str, str, str | None]]):
        """Each object property has exactly the given domain, range and parent (or none)."""
        for name, (domain, range_, parent) in properties.items():
            with self.subTest(prop=name):
                prop = self.aws[name]
                self.assertIn((prop, RDF.type, OWL.ObjectProperty), self.graph)
                self.assertEqual(set(self.graph.objects(prop, RDFS.domain)), {self.aws[domain]})
                self.assertEqual(set(self.graph.objects(prop, RDFS.range)), {self.aws[range_]})
                parents = set(self.graph.objects(prop, RDFS.subPropertyOf))
                self.assertEqual(parents, {self.aws[parent]} if parent else set())

    def test_monitor_round_relationships(self):
        """REQ-047: each relationship has the domain, range and parent property the PRD states."""
        self.assert_relationships(self.MONITOR_ROUND_PROPERTIES)

    # REQ-050 and REQ-051 (CodeBuild and QuickSight): each class's category, and each relationship's
    # (domain, range, parent property or None).
    BUILD_AND_BI_CLASSES = {
        "CodeBuildProject": "DeploymentResource",
        "CodeBuildBuild": "DeploymentResource",
        "CodeBuildReportGroup": "DeploymentResource",
        "QuickSightDataSource": "AnalyticsResource",
        "QuickSightDataSet": "AnalyticsResource",
        "QuickSightAnalysis": "AnalyticsResource",
        "QuickSightDashboard": "AnalyticsResource",
    }
    BUILD_AND_BI_PROPERTIES = {
        "usesBuildProject": ("CodePipelineStage", "CodeBuildProject", "uses"),
        "buildOf": ("CodeBuildBuild", "CodeBuildProject", "dependsOn"),
        "exportsReportsTo": ("CodeBuildProject", "CodeBuildReportGroup", "uses"),
        "connectsToDataStore": ("QuickSightDataSource", "AWSResource", "uses"),
        "usesDataSource": ("QuickSightDataSet", "QuickSightDataSource", "uses"),
        "usesDataSet": ("AnalyticsResource", "QuickSightDataSet", "uses"),
        "linkedToAnalysis": ("QuickSightDashboard", "QuickSightAnalysis", None),
    }

    def test_build_and_bi_classes(self):
        """REQ-050: CodeBuild and QuickSight classes sit directly under their category."""
        self.assert_categories(self.BUILD_AND_BI_CLASSES)

    def test_build_and_bi_relationships(self):
        """REQ-051: CodeBuild and QuickSight relationships have the stated domain, range and parent."""
        self.assert_relationships(self.BUILD_AND_BI_PROPERTIES)

    # REQ-053 and REQ-054 (S3 Vectors, S3 Tables, MWAA, IoT Core, SES, Payment Cryptography and
    # Clean Rooms): each class's category, and each relationship's (domain, range, parent or None).
    SEVEN_SERVICE_CLASSES = {
        "S3VectorBucket": "StorageResource",
        "S3VectorIndex": "StorageResource",
        "S3TableBucket": "StorageResource",
        "S3Table": "StorageResource",
        "MWAAEnvironment": "IntegrationResource",
        "IoTThing": "ComputeResource",
        "IoTCertificate": "SecurityResource",
        "IoTPolicy": "SecurityResource",
        "IoTTopicRule": "IntegrationResource",
        "SESIdentity": "IntegrationResource",
        "SESConfigurationSet": "IntegrationResource",
        "PaymentCryptographyKey": "SecurityResource",
        "PaymentCryptographyAlias": "SecurityResource",
        "CleanRoomsCollaboration": "AnalyticsResource",
        "CleanRoomsMembership": "AnalyticsResource",
        "CleanRoomsConfiguredTable": "AnalyticsResource",
        "CleanRoomsAnalysisTemplate": "AnalyticsResource",
    }
    SEVEN_SERVICE_PROPERTIES = {
        "hasVectorIndex": ("S3VectorBucket", "S3VectorIndex", "contains"),
        "hasS3Table": ("S3TableBucket", "S3Table", "contains"),
        "readsDagsFrom": ("MWAAEnvironment", "S3Bucket", "uses"),
        "hasDeviceCertificate": ("IoTThing", "IoTCertificate", "uses"),
        "hasIoTPolicy": ("IoTCertificate", "IoTPolicy", None),
        "routesMessagesTo": ("IoTTopicRule", "AWSResource", None),
        "usesConfigurationSet": ("SESIdentity", "SESConfigurationSet", "uses"),
        "aliasForPaymentKey": ("PaymentCryptographyAlias", "PaymentCryptographyKey", None),
        "memberOfCollaboration": ("CleanRoomsMembership", "CleanRoomsCollaboration", "dependsOn"),
        "configuredFromTable": ("CleanRoomsConfiguredTable", "GlueTable", "dependsOn"),
        "associatedWithMembership": ("CleanRoomsConfiguredTable", "CleanRoomsMembership", None),
        "analysisTemplateOf": ("CleanRoomsAnalysisTemplate", "CleanRoomsMembership", "dependsOn"),
    }

    def test_seven_service_classes(self):
        """REQ-053: S3 Vectors, S3 Tables, MWAA, IoT, SES, Payment Cryptography, Clean Rooms classes."""
        self.assert_categories(self.SEVEN_SERVICE_CLASSES)

    def test_seven_service_relationships(self):
        """REQ-054: the REQ-053 relationships have the stated domain, range and parent."""
        self.assert_relationships(self.SEVEN_SERVICE_PROPERTIES)

    def test_identity_center_relationships(self):
        """REQ-056: an account assignment links its permission set, principal, account and provisioned role."""
        self.assert_relationships(
            {
                "assignsPermissionSet": ("AccountAssignment", "PermissionSet", None),
                "assignsPrincipal": ("AccountAssignment", "IdentityCenterPrincipal", None),
                "assignsToAccount": ("AccountAssignment", "AWSAccount", None),
                "provisionsRole": ("AccountAssignment", "IAMRole", "manages"),
            }
        )

    def test_identity_center_group_membership(self):
        """REQ-056: an Identity Center user is a member of Identity Center groups, not through memberOf."""
        self.assert_relationships(
            {"memberOfIdentityCenterGroup": ("IdentityCenterUser", "IdentityCenterGroup", None)}
        )
        # memberOf's domain is IAMUser, so a sub-property would make every member an IAM user.
        self.assertNotIn(
            (self.aws["memberOfIdentityCenterGroup"], RDFS.subPropertyOf, self.aws["memberOf"]),
            self.graph,
        )

    PRINCIPALS_WITHOUT_ARN = (
        "ServicePrincipal",
        "PublicPrincipal",
        "FederatedPrincipal",
        "CanonicalUserPrincipal",
    )

    def test_principal_hierarchy(self):
        """REQ-058: identities and accounts are principals; so are four kinds that are not AWS resources."""
        principal = self.aws["Principal"]
        for name in (
            "IAMUser",
            "IAMRole",
            "IAMGroup",
            "IdentityCenterUser",
            "IdentityCenterGroup",
            "AWSAccount",
        ):
            with self.subTest(cls=name):
                self.assertTrue(self._is_subclass_of(self.aws[name], principal))
                self.assertTrue(self._is_subclass_of(self.aws[name], self.aws["AWSResource"]))
        self.assertEqual(set(self.graph.objects(principal, RDFS.subClassOf)), set())
        self.assert_categories(
            {name: "NonResourcePrincipal" for name in self.PRINCIPALS_WITHOUT_ARN}
        )
        self.assert_categories({"NonResourcePrincipal": "Principal"})
        self.assertIn(
            (self.aws["NonResourcePrincipal"], OWL.disjointWith, self.aws["AWSResource"]),
            self.graph,
        )
        for first, second in combinations(self.PRINCIPALS_WITHOUT_ARN, 2):
            with self.subTest(disjoint=(first, second)):
                a, b = self.aws[first], self.aws[second]
                self.assertTrue(
                    (a, OWL.disjointWith, b) in self.graph or (b, OWL.disjointWith, a) in self.graph
                )

    def test_effective_access_is_recorded_for_any_principal(self):
        """REQ-045: hasEffectiveAccess goes from a principal, with or without an ARN, to a resource."""
        self.assert_relationships({"hasEffectiveAccess": ("Principal", "AWSResource", None)})
        identifier = self.aws["principalIdentifier"]
        self.assertEqual(
            set(self.graph.objects(identifier, RDFS.domain)), {self.aws["NonResourcePrincipal"]}
        )
        self.assertEqual(set(self.graph.objects(identifier, RDFS.range)), {XSD.string})

    def test_administrator_flag_applies_to_any_iam_identity(self):
        """REQ-045: a group can grant administrator access to its members.

        With IAMEntity as the domain, a reasoner would conclude that a flagged group is a user or role.
        """
        flag = self.aws["isAdministrator"]
        self.assertEqual(set(self.graph.objects(flag, RDFS.domain)), {self.aws["IAMIdentity"]})
        for name in ("IAMUser", "IAMGroup", "IAMRole"):
            with self.subTest(identity=name):
                self.assertTrue(self._is_subclass_of(self.aws[name], self.aws["IAMIdentity"]))
        self.assertFalse(self._is_subclass_of(self.aws["IAMGroup"], self.aws["IAMEntity"]))

    def test_access_provenance_terms(self):
        """REQ-060: an access finding (PROV-O entity) and the evaluation that generated it (activity).

        Neither is an AWS resource; an IAM Access Analyzer analyzer is a tool that can run one.
        """
        aws, prov = self.aws, Namespace("http://www.w3.org/ns/prov#")
        for name, parent in (
            ("AccessFinding", prov.Entity),
            ("AccessEvaluation", prov.Activity),
        ):
            with self.subTest(cls=name):
                self.assertIn((aws[name], RDF.type, OWL.Class), self.graph)
                self.assertEqual(set(self.graph.objects(aws[name], RDFS.subClassOf)), {parent})
                for other in ("AWSResource", "Principal"):
                    self.assertIn((aws[name], OWL.disjointWith, aws[other]), self.graph)
        self.assertIn((aws["AccessFinding"], OWL.disjointWith, aws["AccessEvaluation"]), self.graph)
        self.assertTrue(self._is_subclass_of(aws["IAMAccessAnalyzer"], prov.Agent))
        self.assertTrue(self._is_subclass_of(aws["IAMAccessAnalyzer"], aws["SecurityResource"]))
        self.assert_relationships(
            {
                "reportsPrincipal": ("AccessFinding", "Principal", None),
                "reportsResource": ("AccessFinding", "AWSResource", None),
            }
        )
        level = aws["reportsAccessLevel"]
        self.assertEqual(set(self.graph.objects(level, RDFS.domain)), {aws["AccessFinding"]})
        self.assertEqual(set(self.graph.objects(level, RDFS.range)), {XSD.string})

    def test_prov_terms_match_prov_o(self):
        """REQ-026, REQ-060: PROV-O terms are declared locally, with the domains and ranges PROV-O gives them.

        From https://www.w3.org/ns/prov.ttl; PROV-O itself is not imported.
        """
        prov = Namespace("http://www.w3.org/ns/prov#")
        expected = {
            "wasGeneratedBy": (OWL.ObjectProperty, prov.Entity, prov.Activity),
            "wasDerivedFrom": (OWL.ObjectProperty, prov.Entity, prov.Entity),
            "wasAssociatedWith": (OWL.ObjectProperty, prov.Activity, prov.Agent),
            "generatedAtTime": (OWL.DatatypeProperty, prov.Entity, XSD.dateTime),
            "invalidatedAtTime": (OWL.DatatypeProperty, prov.Entity, XSD.dateTime),
        }
        for name, (kind, domain, range_) in expected.items():
            with self.subTest(prop=name):
                prop = prov[name]
                self.assertEqual(set(self.graph.objects(prop, RDF.type)), {kind})
                self.assertEqual(set(self.graph.objects(prop, RDFS.domain)), {domain})
                self.assertEqual(set(self.graph.objects(prop, RDFS.range)), {range_})
        self.assertIn((prov.SoftwareAgent, RDFS.subClassOf, prov.Agent), self.graph)
        # Every PROV-O term the ontology or its examples use is declared.
        examples = self.load_examples_graph()
        used = {t for triple in self.graph + examples for t in triple if t in prov}
        declared = {t for t in used if (t, RDF.type, None) in self.graph}
        self.assertEqual(used - declared, set(), "PROV-O terms used but not declared")
        self.assertIsNone(self.graph.value(predicate=OWL.imports))

    def test_required_aws_classes(self):
        """Test that all required AWS classes from PRD are present."""
        required_classes = [
            # Infrastructure
            "AWSAccount",
            "AWSRegion",
            "AvailabilityZone",
            # Compute
            "EC2Instance",
            "EC2AMI",
            "EC2SecurityGroup",
            "EC2LoadBalancer",
            "LambdaFunction",
            # Container Services
            "ECSCluster",
            "ECSService",
            "ECSTask",
            "ECSTaskDefinition",
            "EKSCluster",
            "EKSNodeGroup",
            "EKSPod",
            "FargateService",
            "ECRRepository",
            "ContainerImage",
            # API & Integration Services
            "APIGateway",
            "APIGatewayStage",
            "APIGatewayResource",
            "APIGatewayMethod",
            "StepFunction",
            "StepFunctionActivity",
            "EventBridge",
            "EventBridgeRule",
            "SQSQueue",
            "SNSTopic",
            "SNSSubscription",
            "EventBridgeTarget",
            # Storage
            "S3Bucket",
            "S3Object",
            "EBSVolume",
            "EBSSnapshot",
            "RDSInstance",
            "RDSDatabase",
            # Networking
            "VPC",
            "Subnet",
            "RouteTable",
            "InternetGateway",
            "NATGateway",
            # IAM
            "IAMUser",
            "IAMRole",
            "IAMGroup",
            "IAMPolicy",
            # Monitoring
            "CloudWatchMetric",
            "CloudWatchAlarm",
            "CloudTrailLog",
        ]

        existing_classes = [
            str(cls).split("#")[-1] for cls in self.graph.subjects(RDF.type, OWL.Class)
        ]

        for required_class in required_classes:
            self.assertIn(
                required_class, existing_classes, f"Required class missing: {required_class}"
            )

    def test_container_services_structure(self):
        """Test container services specific ontology structure."""
        # Test container-specific properties exist
        container_properties = [
            "runsOnCluster",
            "hasTaskDefinition",
            "usesContainerImage",
            "storedInRepository",
            "hasNodeGroup",
            "runsPod",
        ]

        existing_properties = [
            str(prop).split("#")[-1] for prop in self.graph.subjects(RDF.type, OWL.ObjectProperty)
        ]

        for required_prop in container_properties:
            self.assertIn(
                required_prop,
                existing_properties,
                f"Required container property missing: {required_prop}",
            )

        # Test container data properties exist
        container_data_properties = [
            "launchType",
            "desiredCount",
            "taskDefinitionRevision",
            "containerPort",
            "cpu",
            "memory",
            "kubernetesVersion",
            "nodeInstanceType",
            "imageTag",
            "usesFargate",
        ]

        existing_data_properties = [
            str(prop).split("#")[-1] for prop in self.graph.subjects(RDF.type, OWL.DatatypeProperty)
        ]

        for required_prop in container_data_properties:
            self.assertIn(
                required_prop,
                existing_data_properties,
                f"Required container data property missing: {required_prop}",
            )

        # Test ECS specific relationships
        ecs_service = self.aws.ECSService
        compute_resource = self.aws.ComputeResource

        # ECS services should be compute resources
        self.assertTrue(
            (ecs_service, RDFS.subClassOf, compute_resource) in self.graph,
            "ECSService should be a subclass of ComputeResource",
        )

        # EKS specific relationships
        eks_cluster = self.aws.EKSCluster
        self.assertTrue(
            (eks_cluster, RDFS.subClassOf, compute_resource) in self.graph,
            "EKSCluster should be a subclass of ComputeResource",
        )

    def test_api_integration_services_structure(self):
        """Test API & Integration services specific ontology structure."""
        # Test API & Integration specific properties exist
        api_integration_properties = [
            "hasStage",
            "hasResource",
            "hasMethod",
            "integrationWith",
            "triggersStepFunction",
            "hasActivity",
            "publishesToTopic",
            "subscribesTo",
            "sendsToQueue",
            "hasRule",
            "hasTarget",
            "routesEventTo",
        ]

        existing_properties = [
            str(prop).split("#")[-1] for prop in self.graph.subjects(RDF.type, OWL.ObjectProperty)
        ]

        for required_prop in api_integration_properties:
            self.assertIn(
                required_prop,
                existing_properties,
                f"Required API/Integration property missing: {required_prop}",
            )

        # Test API & Integration data properties exist
        api_integration_data_properties = [
            "apiGatewayType",
            "stageName",
            "httpMethod",
            "resourcePath",
            "stateMachineDefinition",
            "stateMachineType",
            "eventPattern",
            "queueType",
            "subscriptionProtocol",
            "eventBusName",
        ]

        existing_data_properties = [
            str(prop).split("#")[-1] for prop in self.graph.subjects(RDF.type, OWL.DatatypeProperty)
        ]

        for required_prop in api_integration_data_properties:
            self.assertIn(
                required_prop,
                existing_data_properties,
                f"Required API/Integration data property missing: {required_prop}",
            )

        # Test base class relationships
        api_gateway = self.aws.APIGateway
        step_function = self.aws.StepFunction
        event_bridge = self.aws.EventBridge
        sqs_queue = self.aws.SQSQueue
        sns_topic = self.aws.SNSTopic

        networking_resource = self.aws.NetworkingResource
        compute_resource = self.aws.ComputeResource
        integration_resource = self.aws.IntegrationResource

        # API Gateway should be a networking resource
        self.assertTrue(
            (api_gateway, RDFS.subClassOf, networking_resource) in self.graph,
            "APIGateway should be a subclass of NetworkingResource",
        )

        # Step Functions should be compute resources
        self.assertTrue(
            (step_function, RDFS.subClassOf, compute_resource) in self.graph,
            "StepFunction should be a subclass of ComputeResource",
        )

        # EventBridge should be integration resource
        self.assertTrue(
            (event_bridge, RDFS.subClassOf, integration_resource) in self.graph,
            "EventBridge should be a subclass of IntegrationResource",
        )

        # SQS and SNS should be integration resources
        self.assertTrue(
            (sqs_queue, RDFS.subClassOf, integration_resource) in self.graph,
            "SQSQueue should be a subclass of IntegrationResource",
        )

        self.assertTrue(
            (sns_topic, RDFS.subClassOf, integration_resource) in self.graph,
            "SNSTopic should be a subclass of IntegrationResource",
        )

    def test_iam_specific_structure(self):
        """Test IAM-specific ontology structure."""
        # Check IAM policy hierarchy
        iam_policy = self.aws.IAMPolicy
        policy_types = [
            self.aws.ManagedPolicy,
            self.aws.InlinePolicy,
            self.aws.IAMPermissionBoundary,
            self.aws.IAMTrustPolicy,
            self.aws.ServiceControlPolicy,
        ]

        for policy_type in policy_types:
            # Check if it's a subclass of IAMPolicy (directly or indirectly)
            self.assertTrue(
                self._is_subclass_of(policy_type, iam_policy),
                f"{policy_type} should be subclass of IAMPolicy",
            )

        # Check that IAMRole has trust relationship constraint
        role_restrictions = list(self.graph.objects(self.aws.IAMRole, RDFS.subClassOf))
        has_trust_constraint = any(
            self._is_cardinality_restriction(restriction, self.aws.hasTrustRelationship)
            for restriction in role_restrictions
        )

        self.assertTrue(
            has_trust_constraint,
            "IAMRole should have cardinality constraint on hasTrustRelationship",
        )

    def test_owl_dl_compliance(self):
        """Test basic OWL DL compliance."""
        # Check for potential OWL DL violations

        # 1. No class should be both a class and an individual
        classes = set(self.graph.subjects(RDF.type, OWL.Class))
        individuals = set(self.graph.subjects(RDF.type, OWL.NamedIndividual))
        overlap = classes.intersection(individuals)

        self.assertEqual(
            len(overlap), 0, f"Resources cannot be both classes and individuals: {overlap}"
        )

        # 2. Properties should have consistent types
        obj_props = set(self.graph.subjects(RDF.type, OWL.ObjectProperty))
        data_props = set(self.graph.subjects(RDF.type, OWL.DatatypeProperty))
        prop_overlap = obj_props.intersection(data_props)

        self.assertEqual(
            len(prop_overlap),
            0,
            f"Properties cannot be both object and data properties: {prop_overlap}",
        )

    def test_naming_conventions(self):
        """Test naming conventions."""
        classes = list(self.graph.subjects(RDF.type, OWL.Class))
        properties = list(self.graph.subjects(RDF.type, OWL.ObjectProperty)) + list(
            self.graph.subjects(RDF.type, OWL.DatatypeProperty)
        )

        # Check class naming (should start with uppercase)
        for cls in classes:
            class_name = str(cls).split("#")[-1]
            if class_name:  # Skip empty names
                self.assertTrue(
                    class_name[0].isupper(), f"Class name should start with uppercase: {class_name}"
                )

        # Check property naming (should start with lowercase)
        for prop in properties:
            prop_name = str(prop).split("#")[-1]
            if prop_name:  # Skip empty names
                self.assertTrue(
                    prop_name[0].islower(),
                    f"Property name should start with lowercase: {prop_name}",
                )

    def test_data_property_ranges(self):
        """Test that data properties have appropriate ranges."""
        data_props = list(self.graph.subjects(RDF.type, OWL.DatatypeProperty))

        for prop in data_props:
            ranges = list(self.graph.objects(prop, RDFS.range))
            prop_name = str(prop).split("#")[-1]

            # Most data properties should have ranges
            if prop_name not in ["path"]:  # Some exceptions allowed
                self.assertGreater(len(ranges), 0, f"Data property {prop_name} should have a range")

            # Check that ranges are valid XSD types
            for range_val in ranges:
                if str(range_val).startswith(str(XSD)):
                    valid_types = [
                        XSD.string,
                        XSD.integer,
                        XSD.boolean,
                        XSD.dateTime,
                        XSD.decimal,
                        XSD.float,
                    ]
                    self.assertIn(range_val, valid_types, f"Invalid XSD type: {range_val}")

    def _is_subclass_of(self, subclass, superclass):
        """Check if subclass is a subclass of superclass (transitively)."""
        if (subclass, RDFS.subClassOf, superclass) in self.graph:
            return True

        # Check transitively
        for intermediate in self.graph.objects(subclass, RDFS.subClassOf):
            if self._is_subclass_of(intermediate, superclass):
                return True

        return False

    def _is_cardinality_restriction(self, restriction, on_property):
        """Check if restriction is a cardinality restriction on given property."""
        if (restriction, RDF.type, OWL.Restriction) not in self.graph:
            return False

        # Check if it's on the right property
        if (restriction, OWL.onProperty, on_property) not in self.graph:
            return False

        # Check if it has cardinality constraints
        cardinality_props = [
            OWL.cardinality,
            OWL.minCardinality,
            OWL.maxCardinality,
            OWL.qualifiedCardinality,
            OWL.minQualifiedCardinality,
            OWL.maxQualifiedCardinality,
        ]

        return any((restriction, prop, None) in self.graph for prop in cardinality_props)


def run_quality_tests():
    """Run all ontology quality tests."""
    if not RDFLIB_AVAILABLE:
        print("❌ rdflib not available. Install with: pip install rdflib")
        return False

    suite = unittest.TestLoader().loadTestsFromTestCase(TestOntologyQuality)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    print("Running ontology quality tests...")
    success = run_quality_tests()

    if success:
        print("\n✅ All quality tests passed!")
        exit(0)
    else:
        print("\n❌ Some quality tests failed!")
        exit(1)
