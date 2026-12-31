# AWS Object and Relationship Ontology Development - Product Requirements Document

**Document Version:** 2.14
**Date:** December 2026

> **Requirement identifiers.** Every testable requirement in this document carries a stable
> `REQ-NNN` identifier, referenced from tests and changelog entries. IDs are never renumbered;
> retired requirements are marked **RETIRED** in place.

## 1. Introduction

This document outlines the requirements for an ontology of Amazon Web Services (AWS) objects and
their interrelationships. The goal is a machine-readable model that ensures consistent data
representation, facilitates advanced querying, and enables comprehensive analysis of AWS
configurations.

## 2. Objective

Define a comprehensive and semantically rich ontology of AWS resources and their operational,
structural, and logical connections, serving as a foundational knowledge base for understanding
complex AWS environments.

## 3. Scope

The ontology primarily covers core and widely used AWS services:

- **Compute:** EC2 (Instances, AMIs, Security Groups, Load Balancers, Auto Scaling Groups), Lambda
- **Containers:** ECS, EKS, Fargate, ECR
- **Storage:** S3 (Buckets, Objects), EBS (Volumes, Snapshots), EFS, RDS (Instances, Databases); S3
  access points; Amazon FSx (file systems); AWS Backup (vaults); Amazon S3 Vectors (vector
  buckets, indexes); Amazon S3 Tables (table buckets, tables)
- **Networking:** VPC (Subnets, Route Tables, Internet Gateways, NAT Gateways, VPC endpoints),
  Security Groups, Network ACLs, CloudFront; Transit Gateway (attachments, route tables);
  Direct Connect (gateways, connections, virtual interfaces); Amazon VPC Lattice (services);
  AWS Global Accelerator (accelerators); AWS Cloud WAN (core networks);
  Amazon VPC IP Address Manager (IPAM)
- **DNS:** Amazon Route 53 (hosted zones, record sets, health checks); Route 53 Resolver (endpoints)
- **Identity & Access Management (IAM):** Users, Roles, Policies, Groups; IAM Access Analyzer
  (analyzers); IAM Roles Anywhere (trust anchors)
- **Databases:** DynamoDB, Aurora (as part of RDS), DocumentDB, Redshift; ElastiCache (Redis/
  Memcached clusters, replication groups); ElastiCache serverless caches; Amazon Neptune
  (clusters); Amazon Aurora DSQL (clusters)
- **Integration:** API Gateway, Step Functions, EventBridge, SNS, SQS; Amazon MWAA (environments);
  AWS IoT Core (things, certificates, policies, topic rules); Amazon SES (identities,
  configuration sets)
- **Security:** KMS, Secrets Manager; AWS WAF (web ACLs, rule groups, IP sets);
  AWS Certificate Manager (certificates); AWS Private CA (certificate authorities);
  AWS Network Firewall (firewalls); AWS Payment Cryptography (keys, aliases)
- **Monitoring & Logging:** CloudWatch, CloudTrail; Systems Manager (parameters, documents, patch
  baselines); AWS Config (rules, configuration recorder, conformance packs)
- **Deployment & CI/CD:** AWS CloudFormation (stacks, StackSets, change sets); AWS CodePipeline
  (pipelines, stages); AWS CodeBuild (projects, builds, report groups)
- **AI/Generative AI:** Amazon Bedrock (foundation models, agents, knowledge bases, guardrails);
  Amazon SageMaker (notebooks, training jobs, models, endpoints)
- **Workforce Identity:** IAM Identity Center (instances, permission sets, account assignments)
- **Consumer Identity:** Amazon Cognito (user pools, user pool clients, identity pools); identity
  providers (SAML, OIDC, social) configured within a user pool; IAM SAML/OIDC providers federated
  directly into an identity pool
- **Governance:** AWS Organizations (Organization, Organizational Units), Control Tower
  (Landing Zones)
- **Detective Security:** GuardDuty (detectors, findings), Security Hub (hub, standards
  subscriptions)
- **Analytics:** AWS Glue (databases, tables, crawlers, jobs); Amazon Athena (workgroups, data
  catalogs, query executions); Amazon Kinesis (streams, Firehose, analytics applications); Amazon
  EMR (clusters, steps, notebooks); Amazon OpenSearch Service (domains, indexes); Amazon MSK
  (clusters); Amazon OpenSearch Serverless (collections); Amazon QuickSight (data sources,
  datasets, analyses, dashboards); AWS Clean Rooms (collaborations, memberships,
  configured tables, analysis templates)

## 4. Key Entities (Classes)

| ID | Requirement |
|----|-------------|
| REQ-001 | Infrastructure classes MUST exist: `AWSAccount`, `AWSRegion`, `AvailabilityZone` |
| REQ-002 | Compute classes MUST exist: `EC2Instance`, `EC2AMI`, `EC2SecurityGroup`, `EC2LoadBalancer`, `LambdaFunction` |
| REQ-003 | Storage classes MUST exist: `S3Bucket`, `S3Object`, `EBSVolume`, `EBSSnapshot`, `RDSInstance`, `RDSDatabase` |
| REQ-004 | Identity classes MUST exist: `IAMUser`, `IAMRole`, `IAMPolicy`, `IAMGroup` |
| REQ-005 | Networking classes MUST exist: `VPC`, `Subnet`, `RouteTable`, `InternetGateway`, `NATGateway` |
| REQ-006 | Monitoring classes MUST exist: `CloudWatchMetric`, `CloudWatchAlarm`, `CloudTrailLog` |
| REQ-007 | Database classes MUST cover DynamoDB (`DynamoDBTable`) and Aurora (as part of the RDS class family) |
| REQ-022 | AI/GenAI classes MUST exist: `FoundationModel`, `BedrockAgent`, `BedrockKnowledgeBase`, `BedrockGuardrail`, `ModelInvocation` |
| REQ-023 | Identity Center classes MUST exist: `IdentityCenterInstance`, `PermissionSet`, `AccountAssignment` |
| REQ-028 | Governance classes MUST exist: `Organization`, `OrganizationalUnit`, `ControlTowerLandingZone` |
| REQ-029 | Cognito classes MUST exist: `CognitoUserPool`, `CognitoUserPoolClient`, `CognitoIdentityPool` |
| REQ-030 | Detective security classes MUST exist: `GuardDutyDetector`, `GuardDutyFinding`, `SecurityHubHub`, `SecurityHubStandardsSubscription` |
| REQ-031 | SageMaker classes MUST exist: `SageMakerNotebookInstance`, `SageMakerModel`, `SageMakerEndpoint`, `SageMakerTrainingJob` |
| REQ-033 | Route 53 classes MUST exist: `Route53HostedZone`, `Route53RecordSet`, `Route53HealthCheck` |
| REQ-034 | Transit Gateway classes MUST exist: `TransitGateway`, `TransitGatewayAttachment`, `TransitGatewayRouteTable` |
| REQ-035 | ElastiCache classes MUST exist: `ElastiCacheCluster`, `ElastiCacheReplicationGroup` |
| REQ-036 | Systems Manager classes MUST exist: `SSMParameter`, `SSMDocument`, `SSMPatchBaseline` |
| REQ-037 | Analytics classes MUST exist: `GlueDatabase`, `GlueTable`, `GlueCrawler`, `GlueJob`, `AthenaWorkGroup`, `AthenaDataCatalog`, `AthenaQueryExecution`, `KinesisStream`, `KinesisFirehoseDeliveryStream`, `KinesisAnalyticsApplication`, `EMRCluster`, `EMRStep`, `EMRNotebook`, `OpenSearchDomain`, `OpenSearchIndex` |
| REQ-038 | Deployment/security/monitoring/networking classes MUST exist: `WAFWebACL`, `WAFRuleGroup`, `WAFIPSet`, `ConfigRule`, `ConfigurationRecorder`, `ConfigConformancePack`, `CloudFormationStack`, `CloudFormationStackSet`, `CloudFormationChangeSet`, `CodePipelinePipeline`, `CodePipelineStage`, `DirectConnectGateway`, `DirectConnectConnection`, `DirectConnectVirtualInterface` |
| REQ-039 | Cognito federation classes MUST exist: `CognitoIdentityProvider`, `IAMSAMLProvider`, `IAMOIDCProvider` |
| REQ-043 | A `Tag` class MUST model AWS resource tags as key-value metadata (`tagKey`, `tagValue`), disjoint with `AWSResource` because tags have no ARN of their own |
| REQ-046 | Certificate, security, identity, storage, database, analytics and networking classes MUST exist: `ACMCertificate`, `PrivateCertificateAuthority`, `RolesAnywhereTrustAnchor`, `IAMAccessAnalyzer`, `NetworkFirewall`, `BackupVault`, `FSxFileSystem`, `S3AccessPoint`, `NeptuneCluster`, `ElastiCacheServerlessCache`, `AuroraDSQLCluster`, `MSKCluster`, `OpenSearchServerlessCollection`, `Route53ResolverEndpoint`, `VPCLatticeService`, `GlobalAccelerator`, `CloudWANCoreNetwork`, `IPAM`. Each MUST have an example whose ARN has the structure given in the AWS Service Authorization Reference (no region for `GlobalAccelerator`, `CloudWANCoreNetwork` and `IPAM`; the `rds` prefix for `NeptuneCluster`) |
| REQ-050 | Build and business-intelligence classes MUST exist: `CodeBuildProject`, `CodeBuildBuild` and `CodeBuildReportGroup` (deployment resources); `QuickSightDataSource`, `QuickSightDataSet`, `QuickSightAnalysis` and `QuickSightDashboard` (analytics resources). Each MUST have an example |
| REQ-053 | Vector and table storage, workflow, IoT, email, payment cryptography and data collaboration classes MUST exist: `S3VectorBucket`, `S3VectorIndex`, `S3TableBucket` and `S3Table` (storage resources); `MWAAEnvironment`, `IoTTopicRule`, `SESIdentity` and `SESConfigurationSet` (integration resources); `IoTThing` (a compute resource); `IoTCertificate`, `IoTPolicy`, `PaymentCryptographyKey` and `PaymentCryptographyAlias` (security resources); `CleanRoomsCollaboration`, `CleanRoomsMembership`, `CleanRoomsConfiguredTable` and `CleanRoomsAnalysisTemplate` (analytics resources). Each MUST have an example |
| REQ-058 | A `Principal` class MUST be a superclass of `IAMIdentity`, `IdentityCenterPrincipal` and `AWSAccount`, and of `NonResourcePrincipal`: principals that have no ARN of their own, disjoint with `AWSResource`. `NonResourcePrincipal` MUST have the mutually disjoint subclasses `ServicePrincipal`, `PublicPrincipal`, `FederatedPrincipal` and `CanonicalUserPrincipal`, each identified by the string `principalIdentifier`: the value that names the principal in a policy's `Principal` element. Each of the four MUST have an example with recorded access |

Additional classes may be added as necessary to represent the AWS ecosystem accurately; the
implemented ontology may exceed this list.

## 5. Relationships (Properties)

| ID | Requirement |
|----|-------------|
| REQ-008 | Structural/compositional properties MUST exist: `hasRegion`, `hasAvailabilityZone`, `contains`, `attachedTo`, `belongsToVPC` |
| REQ-009 | `canAssumeRole` MUST relate IAM principals (users/roles) to IAM roles they may assume |
| REQ-010 | `hasPolicy` MUST relate IAM entities (users/roles/groups) to attached policies (the equivalent `hasPolicyAttachment` satisfies this via an `owl:equivalentProperty` axiom) |
| REQ-011 | `appliesTo` MUST relate security groups to the resources they protect |
| REQ-012 | Operational/functional properties MUST exist: `uses`, `manages`, `monitors`, `logsActivityOf`, `routesTrafficThrough` |
| REQ-013 | Dependency properties MUST exist: `dependsOn` (general), `isSourceFor` (e.g., snapshot → volume) |
| REQ-014 | Inverse properties MUST be defined where semantically meaningful |
| REQ-024 | Specific relationships that are semantically special cases of a generic cross-cutting property (REQ-016's exemption list) MUST be declared `rdfs:subPropertyOf` that generic property, so transitive/general-purpose queries over the generic property also match the specific ones |
| REQ-042 | Security-analysis relationships MUST exist: `hasExecutionRole` relating a resource to the IAM role the resource itself uses to call AWS services (sub-property of `uses`; e.g. a Lambda function's execution role, a Step Functions state machine's role, or an ECS task definition's task role), not a role an AWS service uses only to operate the resource on its behalf, such as the ECS task execution role; `hasTaskExecutionRole` relating an ECS task definition to that task execution role (sub-property of `uses`), so it stays distinguishable from the task's own role; `hasInstanceProfile` relating an EC2 instance to its IAM instance profile (sub-property of `attachedTo`); `hasTag` relating a resource to its tags (REQ-043); `accessLevel` on API actions using AWS's five access levels (List, Read, Write, Permissions management, Tagging); and `isPubliclyAccessible` on resources |
| REQ-045 | Derived access relationships MUST exist for recording the results of IAM policy evaluation, which are computed facts rather than AWS attributes: `hasEffectiveAccess` from a principal (`Principal`, REQ-058), with or without an ARN, to a resource (`AWSResource`), with one sub-property per AWS access level (`canList`, `canRead`, `canWrite`, `canManagePermissions`, `canTag`), and a functional boolean `isAdministrator` on IAM identities (`IAMIdentity`: users, groups and roles; for a group, it describes the permissions its members inherit). Data MUST assert `hasEffectiveAccess` alongside each specific access level, so consumers that don't apply RDFS reasoning still find the access, and the ArangoDB import tool (REQ-020) MUST add it where it is missing. A SHACL shape MUST require the object of each of these relationships to be an `AWSResource` that the data describes |
| REQ-060 | The provenance of derived access (REQ-045) MUST be recordable with PROV-O (REQ-026). An `AccessFinding` (a `prov:Entity`) reports one principal (`reportsPrincipal` → `Principal`), one resource (`reportsResource` → `AWSResource`) and any of AWS's five access levels (`reportsAccessLevel`). It is linked by `prov:wasGeneratedBy` to an `AccessEvaluation` (a `prov:Activity`: one run of a tool, named with `prov:wasAssociatedWith`), carries `prov:generatedAtTime`, and optionally `prov:wasDerivedFrom` the policies the access results from. `prov:invalidatedAtTime` marks a finding that is no longer current, because the access ended or a later run of the same tool replaced it. Neither class is an `AWSResource`; `IAMAccessAnalyzer` is a `prov:SoftwareAgent`. The direct REQ-045 properties stay as the queryable shortcut, and a finding is optional. The PROV-O terms used MUST be declared with PROV-O's own domains and ranges. The examples MUST include findings from two tools, and one whose access has ended |
| REQ-047 | Relationships for the REQ-046 classes MUST exist, with these domains, ranges and parent properties: `usesCertificate` (`AWSResource` → `ACMCertificate`, sub-property of `uses`: the certificate a resource presents); `issuedByCertificateAuthority` (`ACMCertificate` → `PrivateCertificateAuthority`) and `trustsCertificateAuthority` (`RolesAnywhereTrustAnchor` → `PrivateCertificateAuthority`), sub-properties of `dependsOn`; `accessPointFor` (`S3AccessPoint` → `AWSResource`, sub-property of `dependsOn`: the access point's one data source, a bucket or an FSx volume); `storesVectorsIn` (`BedrockKnowledgeBase` → `AWSResource`, sub-property of `uses`: the knowledge base's vector store); `hasAcceleratorEndpoint` (`GlobalAccelerator` → `AWSResource`, sub-property of `dependsOn`: a load balancer, EC2 instance or Elastic IP the accelerator routes to). Three have no parent, because none is a one-way dependency or usage: `restrictedToVPC` (`S3AccessPoint` → `VPC`: the access point's VPC network origin, distinct from `belongsToVPC` because the access point is not deployed in the VPC); `hasZoneOfTrust` (`IAMAccessAnalyzer` → `AWSResource`: the account or organization the analyzer reports on, not `appliesTo`, which denotes enforcement); `peersWithTransitGateway` (`CloudWANCoreNetwork` → `TransitGateway`: a mutual peering) |
| REQ-051 | Relationships for the REQ-050 classes MUST exist, with these domains, ranges and parent properties: `usesBuildProject` (`CodePipelineStage` → `CodeBuildProject`), `exportsReportsTo` (`CodeBuildProject` → `CodeBuildReportGroup`), `connectsToDataStore` (`QuickSightDataSource` → `AWSResource`: the workgroup, cluster or bucket it reads from), `usesDataSource` (`QuickSightDataSet` → `QuickSightDataSource`) and `usesDataSet` (`AnalyticsResource` → `QuickSightDataSet`: an analysis or dashboard's datasets), sub-properties of `uses`; `buildOf` (`CodeBuildBuild` → `CodeBuildProject`), a sub-property of `dependsOn`. `linkedToAnalysis` (`QuickSightDashboard` → `QuickSightAnalysis`) has no parent, because a dashboard neither uses nor depends on the analyses linked to it. A CodeBuild project's service role and VPC use `hasExecutionRole` and `belongsToVPC` |
| REQ-054 | Relationships for the REQ-053 classes MUST exist, with these domains, ranges and parent properties: `hasVectorIndex` (`S3VectorBucket` → `S3VectorIndex`) and `hasS3Table` (`S3TableBucket` → `S3Table`), sub-properties of `contains`; `readsDagsFrom` (`MWAAEnvironment` → `S3Bucket`), `hasDeviceCertificate` (`IoTThing` → `IoTCertificate`) and `usesConfigurationSet` (`SESIdentity` → `SESConfigurationSet`: the identity's default configuration set), sub-properties of `uses`; `memberOfCollaboration` (`CleanRoomsMembership` → `CleanRoomsCollaboration`), `configuredFromTable` (`CleanRoomsConfiguredTable` → `GlueTable`) and `analysisTemplateOf` (`CleanRoomsAnalysisTemplate` → `CleanRoomsMembership`), sub-properties of `dependsOn`. Four have no parent, like their existing counterparts: `hasIoTPolicy` (`IoTCertificate` → `IoTPolicy`), like `hasPolicy`; `routesMessagesTo` (`IoTTopicRule` → `AWSResource`), like `routesEventTo`; `aliasForPaymentKey` (`PaymentCryptographyAlias` → `PaymentCryptographyKey`), like `targetKeyId`; and `associatedWithMembership` (`CleanRoomsConfiguredTable` → `CleanRoomsMembership`), an association rather than a use or dependency |
| REQ-056 | Relationships from an Identity Center `AccountAssignment` MUST exist, with these ranges: `assignsPermissionSet` (`PermissionSet`), `assignsPrincipal` (`IdentityCenterPrincipal`), `assignsToAccount` (`AWSAccount`) and `provisionsRole` (`IAMRole`, sub-property of `manages`: the `AWSReservedSSO_...` role that Identity Center creates in the account for the permission set). `memberOfIdentityCenterGroup` MUST relate an `IdentityCenterUser` to an `IdentityCenterGroup`; it is a separate property from `memberOf`, which relates IAM users to IAM groups. The examples MUST lead from an Identity Center user to the role that grants their access, for a user who is assigned directly and for a user who is assigned only through a group |

## 6. Output Format

| ID | Requirement |
|----|-------------|
| REQ-015 | The ontology MUST adhere to OWL 2 DL, and the ontology together with its example instances MUST be consistent with no unsatisfiable classes, as verified by an OWL 2 DL reasoner (HermiT) in CI |
| REQ-016 | Properties MUST specify `rdfs:domain` and `rdfs:range`, EXCEPT deliberately generic properties (`contains`, `uses`, `dependsOn`, and similar cross-cutting relations) where broad applicability is intended |
| REQ-017 | Every class and property MUST have an `rdfs:label` and `rdfs:comment` |
| REQ-018 | The ontology MUST ship with at least 50 example instances spanning all major service categories |
| REQ-019 | The ontology MUST be published in two synchronized serializations: Turtle, the editing source, and RDF/XML generated from it deterministically, so the committed RDF/XML is byte-identical to the generator's output and changes only where the ontology does. Both MUST be verified semantically identical |
| REQ-025 | The ontology MUST ship SHACL shapes (`ontology/aws.shapes.ttl`) providing closed-world validation of instance data where OWL's open-world semantics cannot flag a specific individual as non-conforming |
| REQ-044 | SHACL shapes MUST enforce the AWS limits behind REQ-042 and REQ-043: at most one execution role per Lambda function (warning when none), at most one instance profile per EC2 instance, at most one role per instance profile, at most 50 user-applied tags per resource (system tags, whose keys start with `aws:`, don't count), tag keys of 1-128 and values of 0-256 characters, access levels from the five-level set, and a single boolean `isPubliclyAccessible` |
| REQ-048 | SHACL shapes MUST enforce the AWS rules behind REQ-046 and REQ-047: exactly one data source and at most one VPC network origin per S3 access point; at most one `certificateType`, `fileSystemType` and `collectionType` value, checked against the values their APIs had when the shapes were written; only PRIVATE certificates issued by a Private CA; at most one zone of trust (an AWS account or organization) and one type per analyzer; at most one direction per Resolver endpoint. Because AWS adds values to these enumerations over time, a `certificateType`, `fileSystemType` or `collectionType` value outside its known list MUST be reported as a warning, never rejected as a violation; `analyzerType` and `resolverEndpointDirection`, whose lists change most often, get no value list. (Fixed rules may still be enforced as violations: REQ-044's five access levels, and that a certificate issued by a Private CA has type PRIVATE, which holds whatever types AWS adds.) Each shape MUST have a test that it fires on bad data |
| REQ-049 | Every example ARN MUST have the format AWS documents for its class's resource type: the Service Authorization Reference, or for objects it does not list, the service's API reference. Where AWS's format nests a sub-resource under its parent's ARN (API Gateway methods, resources and stages; CodePipeline stages; S3 vector indexes and S3 tables; Clean Rooms analysis templates), the example's ARN MUST extend the ARN of the parent it is linked to, and an EventBridge rule on a custom event bus MUST name the bus it is linked to. No two examples may share an ARN. A class whose instances have no ARN in AWS (no reference resource type and no ARN field in its API) MUST be listed in the SHACL shapes header's no-ARN list, which MUST match the test suite's. |
| REQ-052 | SHACL shapes MUST enforce the AWS rules behind REQ-050 and REQ-051: at most one service role per CodeBuild project, with a warning when it has none (`CreateProject` requires one), and at most one VPC; exactly one project per build; at most 5 analyses linked to a dashboard and at most 100 datasets per analysis; at most one `buildEnvironmentType`, `buildComputeType`, `buildStatus`, `reportGroupType`, `dataSourceType` and `dataSetImportMode` value. A `buildStatus`, `reportGroupType` or `dataSetImportMode` value outside the list its API had when the shapes were written MUST be reported as a warning, never rejected as a violation; `buildEnvironmentType`, `buildComputeType` and `dataSourceType`, whose lists change most often, get no value list. Each shape MUST have a test that it fires on bad data |
| REQ-055 | SHACL shapes MUST enforce the AWS rules behind REQ-053 and REQ-054: an S3 vector index is in exactly one vector bucket and has at most one integer dimension, from 1 to 4096, and at most one distance metric, with a warning when either is missing (`CreateIndex` requires both); an S3 table is in exactly one table bucket and one namespace, with a warning when it has none; an MWAA environment has at most one execution role, DAG bucket and VPC, with a warning when it has no execution role or DAG bucket (`CreateEnvironment` requires both); an SES identity has at most one default configuration set; a Payment Cryptography alias points to at most one key; a Clean Rooms membership belongs to exactly one collaboration and an analysis template to exactly one membership, and a configured table references at most one Glue table (it may have none, since it can reference a Snowflake or Databricks table). Each single-valued attribute has at most one value of its datatype. A `distanceMetric`, `tableFormat`, `webserverAccessMode`, `certificateStatus`, `sesIdentityType`, `sesVerificationStatus`, `paymentKeyState` or `analysisRuleType` value outside the list its API had when the shapes were written MUST be reported as a warning, never rejected as a violation; `environmentClass`, `airflowVersion` and `paymentKeyUsage`, whose lists change most often, get no value list. Each shape MUST have a test that it fires on bad data |
| REQ-057 | SHACL shapes MUST enforce the AWS rules behind REQ-056 as violations: an account assignment has exactly one permission set, principal and account, and at most one provisioned role, which is an IAM role in the assigned account (compared when both ARNs are present). A missing role is not reported, because the APIs that list assignments don't return it. Assignments that share a role assign the same permission set to the same account. The role's ARN, when present, has the path `aws-reserved/sso.amazonaws.com/`, optionally followed by a region, and a name of the form `AWSReservedSSO_<permission set>_<suffix>`. Group membership is checked as violations too: the member of an Identity Center group is an Identity Center user, never a group (Identity Center doesn't support a group within a group) or an IAM user; `memberOfIdentityCenterGroup` points to an Identity Center group; and an Identity Center user has no `memberOf` |
| REQ-059 | SHACL shapes MUST enforce the rules behind REQ-058. As violations: a `NonResourcePrincipal` has exactly one `principalIdentifier`, a string, and no `arn`; a `PublicPrincipal`'s identifier is `*`. As warnings: a `ServicePrincipal`'s identifier does not end in `.amazonaws.com` or `.amazonaws.com.cn`; a `FederatedPrincipal`'s identifier is neither the ARN of an IAM SAML or OIDC provider nor the domain of an identity provider built in to AWS |
| REQ-061 | SHACL shapes MUST enforce the rules behind REQ-060. As violations: an access finding has exactly one principal, resource, evaluation and `prov:generatedAtTime`, and at most one `prov:invalidatedAtTime`, which is not earlier; both times have a time zone; its access levels are from the five-level set; its sources are nodes, not text; an access evaluation names at least one agent. A current finding's principal MUST have `hasEffectiveAccess` and the matching `can*` properties to its resource. Only an ended finding may refer to a principal, resource, source or tool that is no longer in the data. As a warning, once per recorded access: a `can*` property whose every finding has ended, or `hasEffectiveAccess` in the same case once no `can*` property needs it. Each shape MUST have a test that it fires on bad data |
| REQ-026 | The ontology MUST align with PROV-O (`AWSResource rdfs:subClassOf prov:Entity`, model-invocation-style events as `prov:Activity`) to support provenance-chain queries, without importing PROV-O's full axiomatization (avoids a network-fetch dependency at load time) |
| REQ-027 | The ontology MUST provide a SKOS concept scheme grouping the top-level resource categories, as a browsable taxonomy orthogonal to the strict OWL disjoint-class partitioning |
| REQ-040 | The ontology MUST declare its own provenance on the `owl:Ontology` header (`dcterms:source`, `dcterms:creator`, `dcterms:created`/`modified`) plus a machine-readable `:provenanceMethod` and `:verificationMethod`, distinguishing content authored from domain knowledge and independently verified (this ontology) from content extracted from a document corpus with per-claim citations |
| REQ-041 | The ontology MUST use the persistent namespace `https://w3id.org/arango-solutions/aws-ontology#`, declare an `owl:versionIRI` of the form `https://w3id.org/arango-solutions/aws-ontology/<version>` for each release, and publish example instances as a separate ontology that imports the main ontology by IRI |

## 7. Data Sources

AWS Service Documentation, AWS Whitepapers, and AWS API Reference documentation
(publicly available information only).

## 8. Quality Criteria

Consistency (no contradictions), completeness (coverage of specified scope), accuracy
(faithful to AWS behavior), expressiveness (effective OWL constructs), usability
(querying/reasoning/integration), modularity (structured for extension).

## 9. Integration and Performance

| ID | Requirement |
|----|-------------|
| REQ-020 | The ontology MUST be transformable into at least one graph database (ArangoDB via ArangoRDF), with a working import tool |
| REQ-021 | Performance budgets: complete ontology loads in <5s in standard tools; common SPARQL/AQL queries respond in <1s; ArangoDB transformation completes in <30s; reasoning stays under 500MB RAM |
| REQ-032 | The project MUST provide automated tooling that periodically checks for new AWS services/features and proposes ontology extensions for human review, supporting the §10 quarterly-review commitment |

### Coverage targets (informational)

- Service coverage: >90% of the services listed in §3
- Relationship coverage: >80% of critical service relationships
- IAM coverage: 100% of core IAM concepts (Users, Roles, Policies, Groups)
- Tool compatibility: minimum 3 major ontology tools (Protégé, Apache Jena, rdflib)

## 10. Maintenance and Versioning Strategy

### Version Control
- **Semantic Versioning:** MAJOR (breaking structure changes) / MINOR (new services,
  non-breaking additions) / PATCH (bug fixes, documentation, examples)
- `owl:versionInfo` MUST match the latest CHANGELOG release

### Update Schedule
- **Quarterly Reviews:** assessment of new AWS services and features
- **Annual Major Updates:** comprehensive review and potential restructuring
- **On-Demand Updates:** critical security-related updates as needed

### Backward Compatibility
- Maintain backward compatibility for existing relationships and classes
- 6-month notice period for deprecated concepts (mark with `owl:deprecated`)
- Provide transformation scripts for major version updates

### Change Management
- All modifications documented in CHANGELOG with rationale
- All changes validated against the test suite and example instances
- Major changes reviewed by project stakeholders before implementation

## 11. Security and Privacy Considerations

- **Public information only:** based exclusively on publicly available AWS documentation;
  no proprietary AWS architecture or internal information
- **Sanitized examples:** fictional or anonymized data only; no PII; generic resource names
- **License compliance:** all dependencies and tools comply with project licensing
- **No credentials in code:** database and service credentials come from environment
  variables, never hardcoded defaults

## 12. Constraints and Assumptions

- Based on publicly available information only
- Represents a conceptual model of AWS resources
- Prioritizes common and general relationships over edge cases
- No access to internal AWS system diagrams or proprietary information
