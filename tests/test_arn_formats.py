#!/usr/bin/env python3
"""REQ-049: every example ARN has the format AWS documents for its resource type.

ARN_FORMATS maps each class to the ARN template(s) copied from AWS documentation, read on
2026-12-19. Most come verbatim from the Service Authorization Reference (SAR,
https://docs.aws.amazon.com/service-authorization/latest/reference/). A few objects carry an
ARN in their API but are not SAR resource types; their templates are built from AWS's own
documented examples, noted beside them. Classes whose instances have no ARN in AWS are listed
in the aws.shapes.ttl header and NO_ARN_CLASSES in test_shacl_validation.py.
"""

import re
import sys
import unittest
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from tests.base_test import BaseOntologyTest

try:
    from rdflib import RDF

    RDFLIB_AVAILABLE = True
except ImportError:
    RDFLIB_AVAILABLE = False

_EC2 = "arn:${Partition}:ec2:${Region}:${Account}:"
_IAM = "arn:${Partition}:iam::${Account}:"
_RDS_CLUSTER = "arn:${Partition}:rds:${Region}:${Account}:cluster:${DbClusterInstanceName}"

ARN_FORMATS = {
    # Identity and security
    "IAMRole": (_IAM + "role/${RoleNameWithPath}",),
    "IAMUser": (_IAM + "user/${UserNameWithPath}",),
    "IAMGroup": (_IAM + "group/${GroupNameWithPath}",),
    "CustomerManagedPolicy": (_IAM + "policy/${PolicyNameWithPath}",),
    "IAMPermissionBoundary": (_IAM + "policy/${PolicyNameWithPath}",),
    # The SAR's policy row with "aws" as the account; the IAM User Guide's identifiers page
    # says an AWS managed policy "has AWS in place of the account ID".
    "AWSManagedPolicy": ("arn:${Partition}:iam::aws:policy/${PolicyNameWithPath}",),
    "IAMInstanceProfile": (_IAM + "instance-profile/${InstanceProfileNameWithPath}",),
    "IAMOIDCProvider": (_IAM + "oidc-provider/${OidcProviderName}",),
    "IAMSAMLProvider": (_IAM + "saml-provider/${SamlProviderName}",),
    "IdentityCenterInstance": ("arn:${Partition}:sso:::instance/${InstanceId}",),
    "PermissionSet": ("arn:${Partition}:sso:::permissionSet/${InstanceId}/${PermissionSetId}",),
    "IdentityCenterUser": ("arn:${Partition}:identitystore:::user/${UserId}",),
    "IdentityCenterGroup": ("arn:${Partition}:identitystore:::group/${GroupId}",),
    "AWSAccount": (
        "arn:${Partition}:organizations::${Account}:account/o-${OrganizationId}/${AccountId}",
    ),
    "Organization": (
        "arn:${Partition}:organizations::${Account}:organization/o-${OrganizationId}",
    ),
    "OrganizationalUnit": (
        "arn:${Partition}:organizations::${Account}:ou/o-${OrganizationId}/ou-${OrganizationalUnitId}",
    ),
    "ServiceControlPolicy": (
        "arn:${Partition}:organizations::${Account}:policy/o-${OrganizationId}/${PolicyType}/p-${PolicyId}",
        # The SAR's awspolicy row: AWS-managed policies such as FullAWSAccess.
        "arn:${Partition}:organizations::aws:policy/${PolicyType}/p-${PolicyId}",
    ),
    "ControlTowerLandingZone": (
        "arn:${Partition}:controltower:${Region}:${Account}:landingzone/${LandingZoneId}",
    ),
    "IAMAccessAnalyzer": (
        "arn:${Partition}:access-analyzer:${Region}:${Account}:analyzer/${AnalyzerName}",
    ),
    "ACMCertificate": ("arn:${Partition}:acm:${Region}:${Account}:certificate/${CertificateId}",),
    "PrivateCertificateAuthority": (
        "arn:${Partition}:acm-pca:${Region}:${Account}:certificate-authority/${CertificateAuthorityId}",
    ),
    "RolesAnywhereTrustAnchor": (
        "arn:${Partition}:rolesanywhere:${Region}:${Account}:trust-anchor/${TrustAnchorId}",
    ),
    "KMSKey": ("arn:${Partition}:kms:${Region}:${Account}:key/${KeyId}",),
    "KMSAlias": ("arn:${Partition}:kms:${Region}:${Account}:alias/${Alias}",),
    "SecretsManagerSecret": (
        "arn:${Partition}:secretsmanager:${Region}:${Account}:secret:${SecretId}",
    ),
    "WAFWebACL": ("arn:${Partition}:wafv2:${Region}:${Account}:${Scope}/webacl/${Name}/${Id}",),
    "WAFRuleGroup": (
        "arn:${Partition}:wafv2:${Region}:${Account}:${Scope}/rulegroup/${Name}/${Id}",
    ),
    "WAFIPSet": ("arn:${Partition}:wafv2:${Region}:${Account}:${Scope}/ipset/${Name}/${Id}",),
    "NetworkFirewall": ("arn:${Partition}:network-firewall:${Region}:${Account}:firewall/${Name}",),
    "GuardDutyDetector": (
        "arn:${Partition}:guardduty:${Region}:${Account}:detector/${DetectorId}",
    ),
    # Not a SAR resource type. The API's Finding has an "arn" field; the format follows the
    # example in the AWS CLI reference for `guardduty get-findings`.
    "GuardDutyFinding": (
        "arn:${Partition}:guardduty:${Region}:${Account}:detector/${DetectorId}/finding/${FindingId}",
    ),
    "SecurityHubHub": ("arn:${Partition}:securityhub:${Region}:${Account}:hub/default",),
    # Not a SAR resource type. StandardsSubscriptionArn; the format follows the example in the
    # AWS CLI reference for `securityhub get-enabled-standards` (subscription/pci-dss/v/3.2.1).
    "SecurityHubStandardsSubscription": (
        "arn:${Partition}:securityhub:${Region}:${Account}:subscription/${StandardsId}/v/${Version}",
    ),
    "CognitoUserPool": (
        "arn:${Partition}:cognito-idp:${Region}:${Account}:userpool/${UserPoolId}",
    ),
    "CognitoIdentityPool": (
        "arn:${Partition}:cognito-identity:${Region}:${Account}:identitypool/${IdentityPoolId}",
    ),
    # Compute and containers
    "EC2Instance": (_EC2 + "instance/${InstanceId}",),
    "EBSVolume": (_EC2 + "volume/${VolumeId}",),
    "AutoScalingGroup": (
        "arn:${Partition}:autoscaling:${Region}:${Account}:autoScalingGroup:${GroupId}:autoScalingGroupName/${GroupFriendlyName}",
    ),
    "LambdaFunction": ("arn:${Partition}:lambda:${Region}:${Account}:function:${FunctionName}",),
    "ECSCluster": ("arn:${Partition}:ecs:${Region}:${Account}:cluster/${ClusterName}",),
    "ECSContainerInstance": (
        "arn:${Partition}:ecs:${Region}:${Account}:container-instance/${ClusterName}/${ContainerInstanceId}",
    ),
    "ECSService": (
        "arn:${Partition}:ecs:${Region}:${Account}:service/${ClusterName}/${ServiceName}",
    ),
    "FargateService": (
        "arn:${Partition}:ecs:${Region}:${Account}:service/${ClusterName}/${ServiceName}",
    ),
    "ECSTask": ("arn:${Partition}:ecs:${Region}:${Account}:task/${ClusterName}/${TaskId}",),
    "ECSTaskDefinition": (
        "arn:${Partition}:ecs:${Region}:${Account}:task-definition/${TaskDefinitionFamilyName}:${TaskDefinitionRevisionNumber}",
    ),
    "ECRRepository": ("arn:${Partition}:ecr:${Region}:${Account}:repository/${RepositoryName}",),
    "EKSCluster": ("arn:${Partition}:eks:${Region}:${Account}:cluster/${ClusterName}",),
    "EKSNodeGroup": (
        "arn:${Partition}:eks:${Region}:${Account}:nodegroup/${ClusterName}/${NodegroupName}/${UUID}",
    ),
    # Networking and DNS
    "VPC": (_EC2 + "vpc/${VpcId}",),
    "Subnet": (_EC2 + "subnet/${SubnetId}",),
    "EC2SecurityGroup": (_EC2 + "security-group/${SecurityGroupId}",),
    "SecurityGroupRule": (_EC2 + "security-group-rule/${SecurityGroupRuleId}",),
    "NetworkACL": (_EC2 + "network-acl/${NaclId}",),
    "NetworkInterface": (_EC2 + "network-interface/${NetworkInterfaceId}",),
    "ElasticIP": (_EC2 + "elastic-ip/${AllocationId}",),
    "VPCEndpoint": (_EC2 + "vpc-endpoint/${VpcEndpointId}",),
    "TransitGateway": (_EC2 + "transit-gateway/${TransitGatewayId}",),
    "TransitGatewayAttachment": (
        _EC2 + "transit-gateway-attachment/${TransitGatewayAttachmentId}",
    ),
    "TransitGatewayRouteTable": (
        _EC2 + "transit-gateway-route-table/${TransitGatewayRouteTableId}",
    ),
    "IPAM": ("arn:${Partition}:ec2::${Account}:ipam/${IpamId}",),
    "ELBv2TargetGroup": (
        "arn:${Partition}:elasticloadbalancing:${Region}:${Account}:targetgroup/${TargetGroupName}/${TargetGroupId}",
    ),
    "DirectConnectConnection": (
        "arn:${Partition}:directconnect:${Region}:${Account}:dxcon/${ConnectionId}",
    ),
    "DirectConnectGateway": (
        "arn:${Partition}:directconnect::${Account}:dx-gateway/${DirectConnectGatewayId}",
    ),
    "DirectConnectVirtualInterface": (
        "arn:${Partition}:directconnect:${Region}:${Account}:dxvif/${VirtualInterfaceId}",
    ),
    "CloudWANCoreNetwork": (
        "arn:${Partition}:networkmanager::${Account}:core-network/${ResourceId}",
    ),
    "GlobalAccelerator": (
        "arn:${Partition}:globalaccelerator::${Account}:accelerator/${ResourceId}",
    ),
    "VPCLatticeService": (
        "arn:${Partition}:vpc-lattice:${Region}:${Account}:service/${ServiceId}",
    ),
    "CloudFrontDistribution": (
        "arn:${Partition}:cloudfront::${Account}:distribution/${DistributionId}",
    ),
    "Route53HostedZone": ("arn:${Partition}:route53:::hostedzone/${Id}",),
    "Route53HealthCheck": ("arn:${Partition}:route53:::healthcheck/${Id}",),
    "Route53ResolverEndpoint": (
        "arn:${Partition}:route53resolver:${Region}:${Account}:resolver-endpoint/${ResourceId}",
    ),
    # Storage and databases
    "S3Bucket": ("arn:${Partition}:s3:::${BucketName}",),
    "S3AccessPoint": ("arn:${Partition}:s3:${Region}:${Account}:accesspoint/${AccessPointName}",),
    "EFSFileSystem": (
        "arn:${Partition}:elasticfilesystem:${Region}:${Account}:file-system/${FileSystemId}",
    ),
    "FSxFileSystem": ("arn:${Partition}:fsx:${Region}:${Account}:file-system/${FileSystemId}",),
    "BackupVault": (
        "arn:${Partition}:backup:${Region}:${Account}:backup-vault:${BackupVaultName}",
    ),
    "DynamoDBTable": ("arn:${Partition}:dynamodb:${Region}:${Account}:table/${TableName}",),
    # DocumentDB and Neptune clusters are managed through the rds namespace (the SAR's RDS
    # page lists their SDK clients against rds actions); there is no docdb service prefix.
    "RDSCluster": (_RDS_CLUSTER,),
    "DocumentDBCluster": (_RDS_CLUSTER,),
    "NeptuneCluster": (_RDS_CLUSTER,),
    "RDSSnapshot": (
        "arn:${Partition}:rds:${Region}:${Account}:cluster-snapshot:${ClusterSnapshotName}",
        "arn:${Partition}:rds:${Region}:${Account}:snapshot:${SnapshotName}",
    ),
    "RedshiftCluster": ("arn:${Partition}:redshift:${Region}:${Account}:cluster:${ClusterName}",),
    "ElastiCacheCluster": (
        "arn:${Partition}:elasticache:${Region}:${Account}:cluster:${CacheClusterId}",
    ),
    "ElastiCacheReplicationGroup": (
        "arn:${Partition}:elasticache:${Region}:${Account}:replicationgroup:${ReplicationGroupId}",
    ),
    "ElastiCacheServerlessCache": (
        "arn:${Partition}:elasticache:${Region}:${Account}:serverlesscache:${ServerlessCacheName}",
    ),
    "AuroraDSQLCluster": ("arn:${Partition}:dsql:${Region}:${Account}:cluster/${Identifier}",),
    # Integration and deployment
    "SNSTopic": ("arn:${Partition}:sns:${Region}:${Account}:${TopicName}",),
    # Not a SAR resource type. SubscriptionArn; the format follows the example in the SNS API
    # reference for Subscribe (topic ARN, then ":" and the subscription ID).
    "SNSSubscription": (
        "arn:${Partition}:sns:${Region}:${Account}:${TopicName}:${SubscriptionId}",
    ),
    "SQSQueue": ("arn:${Partition}:sqs:${Region}:${Account}:${QueueName}",),
    "EventBridge": ("arn:${Partition}:events:${Region}:${Account}:event-bus/${EventBusName}",),
    "EventBridgeRule": (
        "arn:${Partition}:events:${Region}:${Account}:rule/${EventBusName}/${RuleName}",
        "arn:${Partition}:events:${Region}:${Account}:rule/${RuleName}",
    ),
    "StepFunction": (
        "arn:${Partition}:states:${Region}:${Account}:stateMachine:${StateMachineName}",
    ),
    "StepFunctionActivity": (
        "arn:${Partition}:states:${Region}:${Account}:activity:${ActivityName}",
    ),
    "APIGateway": ("arn:${Partition}:apigateway:${Region}::/restapis/${RestApiId}",),
    "APIGatewayStage": (
        "arn:${Partition}:apigateway:${Region}::/restapis/${RestApiId}/stages/${StageName}",
    ),
    "APIGatewayResource": (
        "arn:${Partition}:apigateway:${Region}::/restapis/${RestApiId}/resources/${ResourceId}",
    ),
    "APIGatewayMethod": (
        "arn:${Partition}:apigateway:${Region}::/restapis/${RestApiId}/resources/${ResourceId}/methods/${HttpMethodType}",
    ),
    "CloudFormationStack": (
        "arn:${Partition}:cloudformation:${Region}:${Account}:stack/${StackName}/${Id}",
    ),
    "CloudFormationStackSet": (
        "arn:${Partition}:cloudformation:${Region}:${Account}:stackset/${StackSetName}:${Id}",
    ),
    "CloudFormationChangeSet": (
        "arn:${Partition}:cloudformation:${Region}:${Account}:changeSet/${ChangeSetName}/${Id}",
    ),
    "CodePipelinePipeline": ("arn:${Partition}:codepipeline:${Region}:${Account}:${PipelineName}",),
    "CodePipelineStage": (
        "arn:${Partition}:codepipeline:${Region}:${Account}:${PipelineName}/${StageName}",
    ),
    "ConfigRule": ("arn:${Partition}:config:${Region}:${Account}:config-rule/${ConfigRuleId}",),
    "ConfigConformancePack": (
        "arn:${Partition}:config:${Region}:${Account}:conformance-pack/${ConformancePackName}/${ConformancePackId}",
    ),
    "ConfigurationRecorder": (
        "arn:${Partition}:config:${Region}:${Account}:configuration-recorder/${RecorderName}/${RecorderId}",
    ),
    "CodeBuildProject": ("arn:${Partition}:codebuild:${Region}:${Account}:project/${ProjectName}",),
    "CodeBuildBuild": ("arn:${Partition}:codebuild:${Region}:${Account}:build/${BuildId}",),
    "CodeBuildReportGroup": (
        "arn:${Partition}:codebuild:${Region}:${Account}:report-group/${ReportGroupName}",
    ),
    "SSMDocument": ("arn:${Partition}:ssm:${Region}:${Account}:document/${DocumentName}",),
    "SSMParameter": (
        "arn:${Partition}:ssm:${Region}:${Account}:parameter/${ParameterNameWithoutLeadingSlash}",
    ),
    "SSMPatchBaseline": (
        "arn:${Partition}:ssm:${Region}:${Account}:patchbaseline/${PatchBaselineIdResourceId}",
    ),
    # Analytics
    "AthenaWorkGroup": ("arn:${Partition}:athena:${Region}:${Account}:workgroup/${WorkGroupName}",),
    "AthenaDataCatalog": (
        "arn:${Partition}:athena:${Region}:${Account}:datacatalog/${DataCatalogName}",
    ),
    "GlueCrawler": ("arn:${Partition}:glue:${Region}:${Account}:crawler/${CrawlerName}",),
    "GlueDatabase": ("arn:${Partition}:glue:${Region}:${Account}:database/${DatabaseName}",),
    "GlueJob": ("arn:${Partition}:glue:${Region}:${Account}:job/${JobName}",),
    "GlueTable": ("arn:${Partition}:glue:${Region}:${Account}:table/${DatabaseName}/${TableName}",),
    "KinesisStream": ("arn:${Partition}:kinesis:${Region}:${Account}:stream/${StreamName}",),
    "KinesisFirehoseDeliveryStream": (
        "arn:${Partition}:firehose:${Region}:${Account}:deliverystream/${DeliveryStreamName}",
    ),
    "KinesisAnalyticsApplication": (
        "arn:${Partition}:kinesisanalytics:${Region}:${Account}:application/${ApplicationName}",
    ),
    "EMRCluster": ("arn:${Partition}:elasticmapreduce:${Region}:${Account}:cluster/${ClusterId}",),
    "EMRNotebook": ("arn:${Partition}:elasticmapreduce:${Region}:${Account}:editor/${EditorId}",),
    "OpenSearchDomain": ("arn:${Partition}:es:${Region}:${Account}:domain/${DomainName}",),
    "OpenSearchServerlessCollection": (
        "arn:${Partition}:aoss:${Region}:${Account}:collection/${CollectionId}",
    ),
    "QuickSightDataSource": (
        "arn:${Partition}:quicksight:${Region}:${Account}:datasource/${ResourceId}",
    ),
    "QuickSightDataSet": (
        "arn:${Partition}:quicksight:${Region}:${Account}:dataset/${ResourceId}",
    ),
    "QuickSightAnalysis": (
        "arn:${Partition}:quicksight:${Region}:${Account}:analysis/${ResourceId}",
    ),
    "QuickSightDashboard": (
        "arn:${Partition}:quicksight:${Region}:${Account}:dashboard/${ResourceId}",
    ),
    "MSKCluster": ("arn:${Partition}:kafka:${Region}:${Account}:cluster/${ClusterName}/${Uuid}",),
    # AI
    "BedrockAgent": ("arn:${Partition}:bedrock:${Region}:${Account}:agent/${AgentId}",),
    "BedrockGuardrail": ("arn:${Partition}:bedrock:${Region}:${Account}:guardrail/${GuardrailId}",),
    "BedrockKnowledgeBase": (
        "arn:${Partition}:bedrock:${Region}:${Account}:knowledge-base/${KnowledgeBaseId}",
    ),
    "FoundationModel": ("arn:${Partition}:bedrock:${Region}::foundation-model/${ResourceId}",),
    "SageMakerEndpoint": (
        "arn:${Partition}:sagemaker:${Region}:${Account}:endpoint/${EndpointName}",
    ),
    "SageMakerModel": ("arn:${Partition}:sagemaker:${Region}:${Account}:model/${ModelName}",),
    "SageMakerNotebookInstance": (
        "arn:${Partition}:sagemaker:${Region}:${Account}:notebook-instance/${NotebookInstanceName}",
    ),
    "SageMakerTrainingJob": (
        "arn:${Partition}:sagemaker:${Region}:${Account}:training-job/${TrainingJobName}",
    ),
    # S3 Vectors, S3 Tables, MWAA, IoT Core, SES, Payment Cryptography and Clean Rooms
    # (read 2026-12-25 from list_amazons3vectors, list_amazons3tables,
    # list_amazonmanagedworkflowsforapacheairflow, list_awsiot, list_amazonsimpleemailservicev2,
    # list_payment-cryptography and list_cleanrooms)
    "S3VectorBucket": ("arn:${Partition}:s3vectors:${Region}:${Account}:bucket/${BucketName}",),
    "S3VectorIndex": (
        "arn:${Partition}:s3vectors:${Region}:${Account}:bucket/${BucketName}/index/${IndexName}",
    ),
    "S3TableBucket": ("arn:${Partition}:s3tables:${Region}:${Account}:bucket/${TableBucketName}",),
    "S3Table": (
        "arn:${Partition}:s3tables:${Region}:${Account}:bucket/${TableBucketName}/table/${TableID}",
    ),
    "MWAAEnvironment": (
        "arn:${Partition}:airflow:${Region}:${Account}:environment/${EnvironmentName}",
    ),
    "IoTThing": ("arn:${Partition}:iot:${Region}:${Account}:thing/${ThingName}",),
    "IoTCertificate": ("arn:${Partition}:iot:${Region}:${Account}:cert/${Certificate}",),
    "IoTPolicy": ("arn:${Partition}:iot:${Region}:${Account}:policy/${PolicyName}",),
    "IoTTopicRule": ("arn:${Partition}:iot:${Region}:${Account}:rule/${RuleName}",),
    "SESIdentity": ("arn:${Partition}:ses:${Region}:${Account}:identity/${IdentityName}",),
    "SESConfigurationSet": (
        "arn:${Partition}:ses:${Region}:${Account}:configuration-set/${ConfigurationSetName}",
    ),
    "PaymentCryptographyKey": (
        "arn:${Partition}:payment-cryptography:${Region}:${Account}:key/${KeyId}",
    ),
    "PaymentCryptographyAlias": (
        "arn:${Partition}:payment-cryptography:${Region}:${Account}:alias/${Alias}",
    ),
    "CleanRoomsCollaboration": (
        "arn:${Partition}:cleanrooms:${Region}:${Account}:collaboration/${CollaborationId}",
    ),
    "CleanRoomsMembership": (
        "arn:${Partition}:cleanrooms:${Region}:${Account}:membership/${MembershipId}",
    ),
    "CleanRoomsConfiguredTable": (
        "arn:${Partition}:cleanrooms:${Region}:${Account}:configuredtable/${ConfiguredTableId}",
    ),
    "CleanRoomsAnalysisTemplate": (
        "arn:${Partition}:cleanrooms:${Region}:${Account}:membership/${MembershipId}"
        "/analysistemplate/${AnalysisTemplateId}",
    ),
}

# Placeholders with a known shape. Any other placeholder is exactly one segment: no "/" or ":".
_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
PLACEHOLDERS = {
    "Partition": "aws",
    "Region": r"[a-z]{2}(?:-[a-z]+)+-\d",
    "Account": r"\d{12}",
    "GroupId": _UUID,
    "ContainerInstanceId": r"[0-9a-f]{32}",
    "Scope": r"(?:regional|global)",
    # Names AWS documents as paths, which may contain "/".
    "RoleNameWithPath": r"[^:]+",
    "UserNameWithPath": r"[^:]+",
    "GroupNameWithPath": r"[^:]+",
    "PolicyNameWithPath": r"[^:]+",
    "InstanceProfileNameWithPath": r"[^:]+",
    "ParameterNameWithoutLeadingSlash": r"[^:]+",
    "SecretId": r"[^:]+",
    "OidcProviderName": r"[^:]+",
    # Names whose API pattern allows "/" (but not ":"): KMS CreateAlias AliasName, ECR
    # CreateRepository repositoryName, and EventBridge partner event bus names.
    "Alias": r"[^:]+",
    "RepositoryName": r"[^:]+",
    "EventBusName": r"[^:]+",
}

# Placeholders whose shape depends on the class, because the ID itself contains ":": foundation
# model IDs (anthropic.claude-3-sonnet-20240229-v1:0) and identity pool IDs (<region>:<GUID>).
CLASS_PLACEHOLDERS = {
    ("FoundationModel", "ResourceId"): r"[^/]+",
    # A CodeBuild build ID is the project name, ":", and an ID, as in the AWS CLI reference's
    # `codebuild batch-get-builds` example (codebuild-demo-project:a1b2c3d4-...).
    ("CodeBuildBuild", "BuildId"): r"[^/:]+:[^/:]+",
    ("CognitoIdentityPool", "IdentityPoolId"): r"[a-z]{2}(?:-[a-z]+)+-\d:[0-9a-f-]+",
}


def template_regex(template, cls=None):
    """Compile a documented ARN template into a regex that must match the whole ARN."""
    parts = re.split(r"\$\{(\w+)\}", template)
    pattern = ""
    for i, part in enumerate(parts):
        if i % 2 == 0:
            pattern += re.escape(part)
        else:
            pattern += CLASS_PLACEHOLDERS.get((cls, part), PLACEHOLDERS.get(part, r"[^/:]+"))
    return re.compile(pattern)


@unittest.skipUnless(RDFLIB_AVAILABLE, "rdflib not available")
class TestArnFormats(BaseOntologyTest):
    def setUp(self):
        super().setUp()
        self.examples = self.load_examples_graph()

    def test_every_example_arn_has_its_documented_format(self):
        """REQ-049: each example ARN matches a documented template for one of its classes."""
        compiled = {c: [template_regex(t, c) for t in ts] for c, ts in ARN_FORMATS.items()}
        for node, arn in self.examples.subject_objects(self.aws["arn"]):
            with self.subTest(node=str(node)):
                types = {
                    str(t).split("#")[-1]
                    for t in self.examples.objects(node, RDF.type)
                    if str(t).startswith(str(self.aws))
                }
                documented = [rx for t in types for rx in compiled.get(t, [])]
                self.assertTrue(documented, f"No documented ARN format for {sorted(types)}")
                self.assertTrue(any(rx.fullmatch(str(arn)) for rx in documented), str(arn))

    def test_every_format_is_for_an_ontology_class(self):
        """ARN_FORMATS names only classes the ontology declares."""
        classes = {str(c).split("#")[-1] for c in self.get_all_classes()}
        self.assertEqual(sorted(set(ARN_FORMATS) - classes), [])


if __name__ == "__main__":
    unittest.main()
