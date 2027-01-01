# Changelog

All notable changes to the AWS Ontology project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Identity Center group membership.** `memberOfIdentityCenterGroup` (`IdentityCenterUser` →
  `IdentityCenterGroup`) says which groups of the Identity Center directory a user is in, so the
  graph can be followed from a user through a group's account assignment to the role that grants
  the access; the `SamLeeSSOUser` example shows it. `memberOf` could not say this: it relates IAM
  users to IAM groups. SHACL shapes report a group or an IAM user as the member, since Identity
  Center [doesn't support nested groups](https://docs.aws.amazon.com/singlesignon/latest/userguide/users-groups-provisioning.html),
  a target that isn't an Identity Center group, and an Identity Center user with an IAM `memberOf`.
  Counts: 213 classes, 197 object properties, 153 datatype properties, 2,895 triples, 288 examples.
- **CloudFormation coverage check.** `tools/monitor_aws_changes.py --source cloudformation` was a stub
  that compared seven fixed types. It now downloads the resource types AWS publishes and compares them
  with `tools/cloudformation_types.json`, which gives each of the 1,960 types of 2026-12-30 the class
  that models it, or none: the ontology covers 179 types, in 75 of 313 services. The ontology coverage
  monitor lists newly published types in its proposals, and types with a class that AWS has stopped
  listing. It lists each once: a type that a merged or open proposal already lists is left out. It
  fails if the list can't be read, has a malformed name, or lacks more than a twentieth of the
  known types. `--update-snapshot` records new types, and keeps the class of a withdrawn type in
  case AWS lists it again. The `--compare` option, which used a local cache, is gone.
- The ontology coverage monitor can use [Meta's Model API](https://dev.meta.ai/docs/): set a
  `MODEL_API_KEY` repository secret, and optionally a `META_MODEL` variable (default
  `muse-spark-1.3`). With several keys set, Claude is used before OpenAI and OpenAI before Meta,
  unless a new `MONITOR_PROVIDER` variable (`claude`, `openai` or `meta`) names one. A named
  provider whose key is missing fails the run; the monitor never falls back to another. It now
  also checks that the answer has every field a proposal is written from, whichever provider
  gave it, and logs which provider it asked. The tests run the real OpenAI SDK against a
  stand-in server, so CI installs the `monitor` dependency group.
- The ontology coverage monitor (`tools/propose_ontology_updates.py`) can use OpenAI: set an
  `OPENAI_API_KEY` repository secret, and optionally an `OPENAI_MODEL` variable (default
  `gpt-5.5`). Claude is still used when `ANTHROPIC_API_KEY` is set.
- **18 classes from the coverage monitor's proposals** (PR #29), each with an ARN format
  checked against the [Service Authorization Reference](https://docs.aws.amazon.com/service-authorization/latest/reference/reference_policies_actions-resources-contextkeys.html):
  - Security: `ACMCertificate`, `PrivateCertificateAuthority`, `IAMAccessAnalyzer`,
    `NetworkFirewall`; identity: `RolesAnywhereTrustAnchor`.
  - Storage: `BackupVault`, `FSxFileSystem`, `S3AccessPoint`; database: `NeptuneCluster`,
    `ElastiCacheServerlessCache`, `AuroraDSQLCluster`; analytics: `MSKCluster`,
    `OpenSearchServerlessCollection`.
  - Networking: `Route53ResolverEndpoint`, `VPCLatticeService`, `GlobalAccelerator`,
    `CloudWANCoreNetwork`, `IPAM`.
  - Object properties: `usesCertificate` (`AWSResource` → `ACMCertificate`, sub-property of
    `uses`), `issuedByCertificateAuthority` and `trustsCertificateAuthority` (to
    `PrivateCertificateAuthority`, sub-properties of `dependsOn`), `accessPointFor`
    (`S3AccessPoint` → `AWSResource`), `storesVectorsIn` (`BedrockKnowledgeBase` → `AWSResource`),
    `hasAcceleratorEndpoint` (`GlobalAccelerator` → `AWSResource`) and
    `peersWithTransitGateway` (`CloudWANCoreNetwork` → `TransitGateway`), and `hasZoneOfTrust`
    (`IAMAccessAnalyzer` → `AWSResource`): the account or organization an analyzer reports on.
    `accessPointFor` ranges over `AWSResource` because an access point can be attached to an
    FSx volume instead of a bucket. `restrictedToVPC` (`S3AccessPoint` → `VPC`) records an access
    point's VPC network origin; the access point is not deployed in the VPC, so `belongsToVPC`
    does not apply.
  - Datatype properties: `certificateType`, `analyzerType`, `fileSystemType`, `kafkaVersion`,
    `collectionType`, `resolverEndpointDirection`.
  - SHACL: `S3AccessPointShape` (exactly one data source and at most one VPC network origin per
    access point), the known API values of `certificateType`, `fileSystemType` and
    `collectionType` (an unknown value is a warning, since AWS keeps adding values),
    `PrivateCAIssuedCertificateShape` (only PRIVATE certificates are issued by a Private CA), and
    at most one zone of trust (an AWS account or organization) and type per analyzer and one
    direction per Resolver endpoint. `analyzerType` and `resolverEndpointDirection` get no value
    list, because AWS has added values to both since they were introduced.
    `tests/test_shacl_validation.py` has a bad-data case for each new shape's main rule.
  - One example per class (two for ACM), connected to existing examples: the CDN distribution
    presents an ACM certificate, the product-docs knowledge base stores its vectors in an
    OpenSearch Serverless collection, the access analyzer covers the organization, the Cloud WAN
    core network peers with the main Transit Gateway, and the accelerator routes to the load
    balancer's Elastic IP. Global Accelerator, Cloud WAN and IPAM ARNs have no region, as AWS
    defines them.
- **AWS CodeBuild and Amazon QuickSight** (proposed by the coverage monitor in #33). Seven
  classes, each with an ARN format from the Service Authorization Reference:
  - Deployment: `CodeBuildProject`, `CodeBuildBuild`, `CodeBuildReportGroup`.
  - Analytics: `QuickSightDataSource`, `QuickSightDataSet`, `QuickSightAnalysis`,
    `QuickSightDashboard`.

  New relationships: `usesBuildProject` (pipeline stage to project), `buildOf`,
  `exportsReportsTo`, `connectsToDataStore`, `usesDataSource`, `usesDataSet` and
  `linkedToAnalysis`. A project's service role and VPC reuse `hasExecutionRole` and `belongsToVPC`.
  SHACL shapes follow the API reference's limits:
  - A project has one service role (a warning when it has none) and at most one VPC.
  - A build belongs to exactly one project.
  - A dashboard links at most 5 analyses, and an analysis uses at most 100 datasets.
  - Build status, report-group type and import mode are checked against their known values, as
    warnings.

  The examples extend existing ones. The release pipeline gains a Build stage that runs a
  project, and a QuickSight dashboard reads the clickstream data through the existing Athena
  workgroup. Counts: 188 classes, 181 object properties, 137 datatype properties, 2,564 triples,
  242 examples.
- **S3 Vectors, S3 Tables, MWAA, IoT Core, SES, Payment Cryptography and Clean Rooms**
  (shortlisted from the coverage monitor's proposals in #40). 17 classes, each with an ARN
  template read verbatim from the Service Authorization Reference:
  - Storage: `S3VectorBucket`, `S3VectorIndex`, `S3TableBucket`, `S3Table`.
  - Integration: `MWAAEnvironment`, `IoTTopicRule`, `SESIdentity`, `SESConfigurationSet`.
  - Compute: `IoTThing`. Security: `IoTCertificate`, `IoTPolicy`, `PaymentCryptographyKey`,
    `PaymentCryptographyAlias`.
  - Analytics: `CleanRoomsCollaboration`, `CleanRoomsMembership`, `CleanRoomsConfiguredTable`,
    `CleanRoomsAnalysisTemplate`.

  New relationships: `hasVectorIndex`, `hasS3Table`, `readsDagsFrom`, `hasDeviceCertificate`,
  `hasIoTPolicy`, `routesMessagesTo`, `usesConfigurationSet`, `aliasForPaymentKey`,
  `memberOfCollaboration`, `configuredFromTable`, `associatedWithMembership` and
  `analysisTemplateOf`. Existing properties cover the rest: an Airflow environment's execution
  role, VPC and security group, a topic rule's role, encryption with a KMS key, an SES
  configuration set's SNS destination, and a knowledge base's vector store.
  SHACL shapes follow the API references:
  - A vector index is in exactly one bucket and has a dimension from 1 to 4096 (a warning when
    its dimension or distance metric is missing, since CreateIndex requires both). A table is in
    exactly one table bucket and one namespace (a warning when it has none).
  - An Airflow environment has one execution role and one DAG bucket (warnings when missing,
    since AWS requires both) and at most one VPC.
  - An SES identity has at most one default configuration set, and a Payment Cryptography
    alias points to at most one key.
  - A Clean Rooms membership belongs to exactly one collaboration and an analysis template to
    exactly one membership. A configured table references at most one Glue table, and may have
    none, because it can point at Snowflake or Databricks instead.
  - Distance metric, table format, web server access mode, certificate status, SES identity
    type and verification status, payment key state and analysis rule type are checked against
    their known values, as warnings.

  Vector indexes, tables and analysis templates have ARNs that extend their parent's, and the
  child-ARN test now covers them. The examples connect to existing ones: a second knowledge base
  stores its vectors in an S3 vector index encrypted with the application data key, the Airflow
  environment runs in the production VPC, and a Clean Rooms configured table shares the
  clickstream Glue table. Counts: 205 classes, 193 object properties, 151 datatype properties,
  2,770 triples, 266 examples.
- **The IAM role behind an Identity Center assignment** (#13): `provisionsRole`
  (`AccountAssignment` → `IAMRole`, sub-property of `manages`) links an account assignment to the
  `AWSReservedSSO_…` role that IAM Identity Center
  [creates in the account](https://docs.aws.amazon.com/singlesignon/latest/userguide/referencingpermissionsets.html).
  The graph can now be followed from an Identity Center user to the role that grants their access;
  the `JaneDoeSSOUser` example shows it. SHACL shapes allow at most one role per assignment, and
  let assignments share a role only if they assign the same permission set to the same account.
  They also check the role's reserved path and name, and that it is in the assigned account. A missing role is not reported, because the
  APIs that list assignments don't return it. Counts: 205 classes, 194 object properties, 151
  datatype properties, 2,776 triples, 267 examples.
- **Principals, including those without an ARN** (#14): `Principal` is a new superclass of IAM
  identities, Identity Center users and groups, and AWS accounts, and the new domain of
  `hasEffectiveAccess` (previously `AWSResource`). `NonResourcePrincipal`, disjoint with
  `AWSResource`, covers the
  [principals that have no ARN](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_elements_principal.html):
  `ServicePrincipal` (`lambda.amazonaws.com`), `PublicPrincipal` (`*`), `FederatedPrincipal` (SAML
  and OIDC) and `CanonicalUserPrincipal`. Each is identified by `principalIdentifier`, the value
  that names it in a policy. SHACL shapes require exactly one identifier and no ARN, require the
  public principal's to be `*`, and warn about unusual service and federated identifiers.
  Existing data stays valid. One inference changes: the subject of `hasEffectiveAccess` is now
  inferred to be a `Principal`, not an `AWSResource`. Counts: 211 classes, 194 object properties,
  152 datatype properties, 2,814 triples, 273 examples.
- **Provenance for derived access** (#15): `hasEffectiveAccess` and the `can*` properties said what
  a principal can do, but not which tool worked it out, when, or from which policies. An
  `AccessFinding` now records that for one principal (`reportsPrincipal`), one resource
  (`reportsResource`) and any of the five access levels (`reportsAccessLevel`), using PROV-O:
  `prov:wasGeneratedBy` an `AccessEvaluation` (one run of a tool, named with
  `prov:wasAssociatedWith`), `prov:generatedAtTime`, and optionally `prov:wasDerivedFrom` the
  policies. `prov:invalidatedAtTime` marks a finding that is no longer current, because
  the access ended or a later run replaced it. `IAMAccessAnalyzer` is now also a
  `prov:SoftwareAgent`. The direct properties stay as the queryable shortcut, and existing data
  stays valid: a finding is optional. SHACL shapes check that a finding is complete and that its
  direct properties are there while it holds, and warn when access is still recorded although every
  finding for it has ended. Neither new class is an `AWSResource`, because an Access Analyzer finding
  has an ID but no ARN. The PROV-O terms in use are declared in the ontology, which still doesn't
  import PROV-O. Counts, without those 9 PROV-O terms: 213 classes, 196 object properties, 153
  datatype properties, 2,890 triples, 285 examples.
- **Checks on derived access** (#16): `EffectiveAccessShape` requires the object of
  `hasEffectiveAccess` and the `can*` properties to be an AWS resource that the data describes.
  Before, access to a mistyped or missing resource passed validation. Data with such access now
  gets a violation.
- **The ArangoDB import adds missing `hasEffectiveAccess` edges** (#16):
  `tools/import_to_arangodb.py` adds one beside every `canRead`, `canWrite` or other specific access
  level, so an AQL traversal finds access that was recorded only at that level. Code that calls
  ArangoRDF directly can use its `add_effective_access` function.
- **PRD v2.14**: REQ-056 now covers `memberOfIdentityCenterGroup` and an example path from a user
  through a group's account assignment to the role, and REQ-057 its SHACL rules. The tests from
  #60 cite them.
- **PRD v2.13**: REQ-045 now covers administrator groups, the import tool adding missing
  `hasEffectiveAccess` edges, and the SHACL check on what access points to. The tests from #51
  cite it.
- **PRD v2.12**: new REQ-060 (access findings and evaluations, with examples from two tools and one
  whose access has ended) and REQ-061 (their SHACL rules). The tests from #48 cite them.
- **PRD v2.11**: new REQ-058 (the `Principal` classes, with an example of each kind without an
  ARN) and REQ-059 (their SHACL rules). REQ-045 now names `Principal` and `AWSResource` as the
  two ends of `hasEffectiveAccess`. The tests from #46 cite them.
- **PRD v2.10**: new REQ-056 (the relationships from an Identity Center account assignment to its
  permission set, principal, account and provisioned role, and an example path from a user to that
  role) and REQ-057 (their SHACL rules). The tests from #44 cite them, and a new test checks that
  an assignment has exactly one permission set, principal and account. The check that a role is
  in the assigned account now reads every form of account ARN, such as
  `arn:aws:iam::<id>:root`, not only the Organizations one.
- **PRD v2.9**: §3 Scope lists S3 Vectors, S3 Tables, MWAA, IoT Core, SES, Payment
  Cryptography and Clean Rooms. New REQ-053 (the 17 classes, each with an example), REQ-054 (their
  relationships' domains, ranges and parents) and REQ-055 (the SHACL rules, with out-of-list
  values of eight attributes reported as warnings). REQ-049's list of nested ARN formats adds S3
  vector indexes, S3 tables and Clean Rooms analysis templates. The tests from #42 cite them,
  and the single-value test now covers all 13 single-valued attributes REQ-055 names, not 7.
- **PRD v2.8**: §3 Scope lists AWS CodeBuild and Amazon QuickSight. New REQ-050 (the seven
  classes, each with an example), REQ-051 (their relationships' domains, ranges and parents) and
  REQ-052 (the SHACL rules, with out-of-list status, report-type and import-mode values reported
  as warnings). The tests from #37 cite them, and a new test checks that each class has an example.
- **PRD v2.7**: new REQ-049. Every example ARN has the format AWS documents for its resource type.
  Where AWS nests a child under its parent's ARN (API Gateway, CodePipeline stages), the child
  extends its linked parent's ARN, and an EventBridge rule names its bus. The no-ARN list in the
  shapes header matches the tests.
  The ARN tests from #32 and #34 now cite it.
- **PRD v2.6**: §3 Scope names VPC endpoints. `VPCEndpoint` has been modelled all along, but
  §3 didn't name it, so the coverage monitor kept proposing it as new (#33).
- **PRD v2.5**: §3 Scope lists the 18 services above, so the coverage monitor, which reads its
  "already covered" list from §3, stops proposing them. New REQ-046 (the classes, with example
  ARNs following the Service Authorization Reference), REQ-047 (their relationships) and REQ-048
  (their SHACL rules: an enumeration value outside the known list is a warning, never a
  violation). Tests now cite REQ-046 to REQ-048, and `test_monitor_round_relationships` pins each
  REQ-047 property's domain, range and parent.
- **Identity attachments, tags and exposure** for security and access analysis:
  - `hasExecutionRole` (`AWSResource` → `IAMRole`, sub-property of `uses`): the role the
    resource itself uses to call AWS services, e.g. a Lambda function's
    [execution role](https://docs.aws.amazon.com/lambda/latest/dg/lambda-intro-execution-role.html).
    Not a role an AWS service uses only to operate the resource: for ECS, the task definition's
    task role, not the task execution role the ECS agent uses.
    The domain is `AWSResource` rather than `ComputeResource` because resources in categories
    disjoint with compute (SageMaker training jobs, Glue jobs, EventBridge rules invoking their
    targets, ...) also act with their own roles. `LambdaFunctionShape` allows at most one
    execution role and warns when one is missing.
  - `hasInstanceProfile` (`EC2Instance` → `IAMInstanceProfile`, sub-property of `attachedTo`).
    AWS allows [one role per instance](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/iam-roles-for-amazon-ec2.html):
    `EC2InstanceShape` allows one instance profile per instance and `IAMInstanceProfileShape`
    one role per instance profile.
  - `Tag` class with `hasTag` (`AWSResource` → `Tag`), `tagKey` and `tagValue`. `Tag` is
    disjoint with `AWSResource` (tags have no ARN). `TagShape` checks AWS's 128/256-character
    key/value limits and `TaggedResourceShape` the limit of 50 user-applied tags per resource
    (system tags with `aws:` keys don't count).
  - `accessLevel` on `Action`: AWS's [access level](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_understand-policy-summary-access-level-summaries.html)
    for an API action (List, Read, Write, Permissions management, Tagging), checked by `ActionShape`.
  - `isPubliclyAccessible` (`AWSResource` → `xsd:boolean`).
  - Examples: the user-management Lambda, the EKS node group and the order-processing Step
    Functions state machine now use `hasExecutionRole`; the web server has an instance profile,
    tags and `isPubliclyAccessible true`; 12 example actions carry their access level from the
    Service Authorization Reference.
- **Derived access relationships** for recording the result of IAM
  [policy evaluation](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html).
  These are computed, not stored by AWS:
  - `hasEffectiveAccess` (`AWSResource` → `AWSResource`) with one sub-property per AWS access
    level: `canList`, `canRead`, `canWrite`, `canManagePermissions` and `canTag`, matching the
    five values of `accessLevel`. The sub-properties inherit the domain and range. The domain is
    `AWSResource` rather than `IAMIdentity` because access is also reported for principals that
    aren't IAM identities: Identity Center users, external AWS accounts, and resources acting
    through their execution role.
  - `isAdministrator` (`IAMEntity` → `xsd:boolean`, functional), checked by
    `AdministratorFlagShape`.
  - Examples assert `hasEffectiveAccess` alongside each specific level, so queries and graph
    imports that don't apply RDFS reasoning still find the access. The Lambda execution role can
    list and read the artifacts bucket, the EC2 service role can list the web server, and a new
    break-glass role with `AdministratorAccess` has all five access levels on the bucket.
- **PRD v2.2**: new REQ-042 (security-analysis relationships), REQ-043 (`Tag` class) and REQ-044
  (the SHACL limits behind them), covering the additions above.
- **PRD v2.3**: new REQ-045 (derived access relationships), with a test that every specific
  access level in the examples is paired with `hasEffectiveAccess`; REQ-019 now requires the
  RDF/XML to be generated deterministically (byte-identical to the generator's output), which
  `tests/test_format_sync.py` already enforces.
- **`hasTaskExecutionRole`** (`ECSTaskDefinition` → `IAMRole`, sub-property of `uses`): the
  [task execution role](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_execution_IAM_role.html)
  the ECS agent uses to pull images and write logs, kept distinct from the task role the task's own
  code uses (`hasExecutionRole`). The ECS example now records both on its task definition, with a
  new `WebApplicationTaskRole`. PRD v2.4 adds it to REQ-042.

### Changed
- The ontology coverage monitor runs every Monday and Thursday instead of weekly, and looks
  back to the last successful scheduled run instead of 8 days, so a late or failed run leaves no gap
  and fewer things are proposed twice. The AWS feed holds only the latest 100 announcements, and in November two weekly
  runs in a row found it full, so announcements may have been missed.
- `isAdministrator` now applies to any IAM identity (`IAMIdentity`), not only users and roles
  (`IAMEntity`), because administrator access is often granted through a group (#16). Before, a
  reasoner inferred that a flagged group was a user or role. Existing data stays valid.
- Each new ontology coverage proposal PR carries forward the proposal files of earlier open
  proposal PRs and then closes them (deleting their branches), so only one proposal is open and no
  unreviewed finding is lost. Only the monitor's own PRs are touched (labelled
  `ontology-proposal`, from a same-repository `ontology-proposal/` branch, adding only new
  `docs/proposals/` files). One that a person has committed to, reviewed or commented on stays
  open, as does one that changes during the run; the new PR's description says which PRs it
  closed and which it copied but left open. Runs no longer overlap (`concurrency` group), and a run
  with no findings changes nothing.
- `w3id/arango-solutions/` now follows w3id.org's current rules and matches what was submitted
  as perma-id/w3id.org#7517: it lives at `ids/arango-solutions/` there, the `.htaccess` names a
  maintainer with a GitHub username, drops the `Options` line, redirects the namespace root to the
  GitHub organization, and serves the examples as Turtle only.
- The ontology coverage monitor assigns its proposal PRs to `plosiewicz` (override with a
  `MONITOR_ASSIGNEE` repository variable; if assigning fails the PR is still opened). Each run's
  proposal is identified by date, run number and attempt, which name its file, heading, branch and
  PR, so two runs on the same day, or a re-run, don't collide.

### Fixed
- **An unreadable AWS What's New feed fails the run.** The coverage monitor and
  `tools/monitor_aws_changes.py` reported no changes and succeeded when the feed was down, so that
  week's announcements could be missed without anyone knowing. Both now exit 1 with the reason, and
  give up after 30 seconds without a reply. The coverage monitor workflow can also be started by
  hand with a `days` look-back. Both warn when the feed, which holds only the
  latest 100 announcements, doesn't go back far enough. The scheduler's weekly task sends a failure
  notification, as the daily one does.
- **Documentation checked against the code.** The guides' SPARQL, AQL and Python
  examples were run, and their counts, term names, links, tool options and make targets checked.
  Corrected: tools, options and functions that don't exist (`docs/MAINTENANCE_STRATEGY.md`,
  `tools/README.md`), an AQL query, a Python example and install steps that didn't work
  (`docs/USAGE_GUIDE.md`), missing SPARQL prefixes, the disjoint-classes query, which returned
  nothing, and the services missing from the README's list. The guides now say to edit `aws.ttl`,
  never `aws.owl`, that the deprecated scheduler daemon doesn't start, and that the README's counts
  describe `main`, not v0.6.0. `CONTRIBUTING.md` now gives the PRD's six-month notice period for
  deprecated terms.
- `tools/monitor_aws_changes.py` no longer counts its unimplemented `api-docs` source as changes.
  `--source all`, which `make monitor-weekly` and `make monitor-all` use, reported one "Unknown"
  change per service. It now logs a warning that it is not implemented, no longer prints
  "No significant changes detected" when run alone, and is listed
  under `not_checked` in JSON reports.
- **A permission set is no longer inferred to be an IAM identity.** `hasPolicyAttachment` had the
  domain `IAMIdentity`, and it is equivalent to `hasPolicy`, which every `PermissionSet` must have.
  A reasoner therefore put `PermissionSet` under `IAMIdentity` and `Principal`, although a
  [permission set](https://docs.aws.amazon.com/singlesignon/latest/userguide/permissionsetsconcept.html)
  is a collection of policies. The domain is now `IdentityResource`, which covers both. Having a
  `hasPolicyAttachment` value no longer implies being an `IAMIdentity`. A new test fails when a
  reasoner infers a parent class that the ontology doesn't state.
- `make install-deps` installs `owlready2` when it falls back to pip. Without it, the HermiT
  consistency test was skipped.
- **ARNs for API Gateway resources and methods, CodePipeline stages and Config recorders.** The
  SHACL shapes header listed these four classes as having no ARN in AWS, but the
  [Service Authorization Reference](https://docs.aws.amazon.com/service-authorization/latest/reference/reference_policies_actions-resources-contextkeys.html)
  defines one for each:
  - API Gateway: `arn:aws:apigateway:<region>::/restapis/<id>/resources/<id>[/methods/<verb>]`,
    with no account segment.
  - CodePipeline: `arn:aws:codepipeline:<region>:<account>:<pipeline>/<stage>`.
  - AWS Config: `arn:aws:config:<region>:<account>:configuration-recorder/<name>/<id>`.

  The eight affected examples now carry ARNs, so SHACL warnings drop from 49 to 41. The four classes
  are off the no-ARN list in the header and in `test_only_by_design_warnings`. New tests pin the
  ARN formats and check that each method's, resource's and stage's ARN extends its parent's.
  `ProductionStage`'s ARN now ends in its stage name (`/stages/prod`, not `/stages/production`).
  This corrects the v0.6.0 notes below: they say `ConfigurationRecorder` and `CodePipelineStage`
  were verified to have no ARN, which was wrong. The other no-ARN classes those notes call
  verified (such as `AthenaQueryExecution`, `EMRStep` and `OpenSearchIndex`) were rechecked in the
  next entry.
- **Every example ARN checked against AWS's documentation.** The examples' 178 ARNs were
  compared, resource type by resource type, with the Service Authorization Reference. Where
  the reference doesn't list an object, they were compared with the service's API reference.
  Fixes:
  - `LogsDocumentCluster` (DocumentDB): `arn:aws:rds:…:cluster:logs-cluster`. There is no `docdb`
    service prefix; DocumentDB clusters use the RDS namespace.
  - `JaneDoeSSOUser`: Identity Store user ARNs have no account segment
    (`arn:aws:identitystore:::user/…`).
  - The Auto Scaling group and the ECS container instance had the text `uuid` where an ID
    belongs.
  - The three EventBridge rules belong to the custom bus `production-event-bus`, so their ARNs
    are now `rule/production-event-bus/<name>`. The bus's `eventBusName` now matches its ARN.
  - Three examples had ARNs that AWS doesn't give them. An Identity Center account
    assignment, a Bedrock knowledge-base data source and an agent's synchronous model
    invocation have no ARN in the reference or in their API. (Bedrock's asynchronous
    invocations and batch jobs do have ARNs; `ModelInvocation`'s comment now says it covers
    only the synchronous kind.) Their classes join the no-ARN list. The data source had
    been carrying its S3 bucket's ARN; the bucket is now its own example, `ProductDocsBucket`,
    which the data source `:uses`.

  Each of the 17 no-ARN classes was checked against both references. SNS subscriptions,
  GuardDuty findings and Security Hub standards subscriptions aren't reference resource types,
  but their APIs return ARNs, so they keep them. New tests:
  - `tests/test_arn_formats.py` holds each class's documented ARN template and fails on any
    example ARN that doesn't match, or whose class has no template.
  - Another test checks that a rule's ARN names its event bus.

  SHACL warnings go from 41 to 44, all three from the newly listed no-ARN classes.
- **REQ-016: every property now has a domain and a range** (generic and inverse properties
  excepted). Added domains to `belongsToRegion`, `belongsToVPC`, `publishesToTopic`,
  `sendsToQueue`, `triggersStepFunction`, `usesContainerImage` (`AWSResource`) and `runsPod`
  (`ComputeResource`), and ranges to `integrationWith`, `routesEventTo`, `routesTrafficThrough`,
  `compliesWith`, `violates` and `enforces` (`AWSResource`). `test_domain_range_consistency` now
  requires both, declared or carried over from a super- or equivalent property, for object and
  datatype properties; before, either one was enough, which is how these gaps went unnoticed.
- **`usesFargate` is now a boolean datatype property.** It was declared an object property but
  only ever used with `true`, which is not valid OWL 2 DL.
- **`integrationWith` example.** The examples also asserted it on the API Gateway itself, so a
  reasoner classified the gateway as an `APIGatewayMethod` (the property's domain). The
  integrations stay on the methods.

## [0.6.0] - 2026-10-26

First release under the [Arango Solutions](https://github.com/arango-solutions-org) GitHub
organization, with a permanent namespace.

### Changed (breaking)
- **Permanent namespace.** The ontology IRI moves from the provisional Protégé default
  `http://www.semanticweb.org/aws-ontology` to `https://w3id.org/arango-solutions/aws-ontology`
  (terms: `https://w3id.org/arango-solutions/aws-ontology#`). Added
  `owl:versionIRI <https://w3id.org/arango-solutions/aws-ontology/0.6.0>`. Redirect rules for
  w3id.org live in `w3id/`.
- **`hasResource` split.** It was overloaded for API Gateway resources *and* IAM policy
  statement resources. `hasResource` now relates only `APIGateway` → `APIGatewayResource`; the
  new `hasStatementResource` relates `PolicyStatement` → `Resource`.
- **IAM identity hierarchy.** New `IAMIdentity` (users, groups, roles) and `IAMEntity` (users,
  roles), using AWS's own terms. `IAMGroup` is now a subclass of `IAMIdentity`; `IAMUser` and
  `IAMRole` are subclasses of `IAMEntity`. `hasPolicyAttachment` (and its equivalent
  `hasPolicy`) has domain `IAMIdentity`; `hasPermissionBoundary` and `canAssumeRole` have
  domain `IAMEntity`.
- **PRD v2.1**: REQ-015 now requires HermiT-verified consistency of ontology + examples; REQ-019
  names the second serialization correctly (RDF/XML); new REQ-041 fixes the persistent w3id
  namespace and per-release `owl:versionIRI`; the intro no longer references private tooling.
- `examples.ttl` is now its own ontology, `https://w3id.org/arango-solutions/aws-ontology/examples`,
  importing the main ontology by IRI (it previously redeclared the main ontology IRI and
  imported `<file:aws.owl>`). `ontology/catalog-v001.xml` resolves the imports locally in Protégé.

### Fixed
- **Ontology + examples were logically inconsistent.** HermiT reported the combination as
  inconsistent: 15 example individuals were entailed into disjoint categories. Causes:
  - multiple `rdfs:domain` values on `hasResource`, `hasPolicyAttachment`, and
    `hasPermissionBoundary` (OWL reads these as an *intersection*, so every API Gateway was
    inferred to be a policy statement, every IAM user a group and a role, and so on);
  - the security-group rule example used the IAM-only `memberOf`; it now uses the new
    `securityGroupRuleOf` / `hasSecurityGroupRule` (sub-property of `contains`);
  - two `appliesTo` example triples pointed the wrong way (resource → security group);
  - `cidrBlock` was restricted to `NetworkingResource`, though security group rules and network
    ACL entries also carry CIDR blocks; its domain is now `AWSResource`.
- **`tools/import_to_arangodb.py` could not import anything.** It assigned the boolean
  returned by `create_database()` to the database handle, and called a non-existent
  `ArangoRDF.insert_rdf()`. It now uses ArangoRDF's `rdf_to_arangodb_by_pgt` / `_rpt` / `_lpg`
  (new `--model` and `--graph-name` options, PGT by default), its `--test-queries` match the
  PGT layout and fail the run when the graph is empty, and it reads `ARANGO_HOST`,
  `ARANGO_USERNAME`, and `ARANGO_DATABASE`.
- `tools/propose_ontology_updates.py` now uses `claude-opus-5-5` with explicit effort and the
  server-side refusal fallback.
- Documentation counts, Python version (3.11+), serialization name (RDF/XML), and the AQL and
  SPARQL examples now match the code. `docs/ARANGODB_INTEGRATION.md` and
  `docs/ENVIRONMENT_VARIABLES.md` were rewritten to document only real APIs and variables, and
  no longer suggest a default database password.

### Removed
- Unused runtime dependencies `owlready2` (now a dev dependency, for HermiT) and `requests`;
  `anthropic` moved to the optional `monitor` dependency group.
- `PRIVATE_REPO_TEMPLATE.md` and `docs/CODE_QUALITY_IMPROVEMENTS.md` (internal planning
  documents), and the maintainer's local AI-assistant harness (`.claude/`, `.cursor/`,
  `CLAUDE.md`) from version control.

### Added
- `tests/test_consistency.py`: a HermiT OWL 2 DL consistency check over ontology + examples
  (required in CI), a fast disjointness-clash check, and a lint that rejects intersection
  domains/ranges.
- `tests/test_arangodb_import.py`: an end-to-end import of all three ArangoRDF models into a
  live ArangoDB (a service container in CI).
- `CONTRIBUTING.md`, `SECURITY.md`, `CITATION.cff`, issue and PR templates, Dependabot,
  `.mailmap`, and a non-affiliation disclaimer; the ontology header now carries
  `dcterms:publisher` and `dcterms:license`.
- **Ontology-level provenance annotations (PRD v2.0, REQ-040)**: `dcterms:source`/`creator`/
  `contributor`/`created`/`modified`/`description` on the `owl:Ontology` header, plus two new local
  annotation properties, `:provenanceMethod` and `:verificationMethod`, declaring machine-readably
  how the ontology was authored (`domain-knowledge-authored-and-verified` — modeled from AWS public
  documentation and API reference knowledge, NOT extracted from a fixed ingested document corpus
  and NOT derived from live AWS API introspection) and how it was independently checked afterward
  (`owl-dl-reasoning`, `shacl-validation`, `automated-test-suite`). Motivated by a concrete external
  finding: an ontology-import tool (arango-ontoextract) was scoring this ontology's Faithfulness
  and Semantic Validity as blank/failing because those signals are LLM-judge outputs tied to
  document-extraction provenance a hand-authored ontology never has — these annotations let a
  consumer distinguish "no provenance available" from "authored and verified by a different,
  non-document-grounded method." 160 classes unchanged; 2181→2199 triples (metadata only, no new
  resource classes). PRD REQ-040.
- **PRD v1.9**: one `new-requirement` patch (REQ-039) for the round-5 expansion below, proposed
  via `/prd-sync` and accepted; the §3 Future scope subsection is now removed entirely (empty —
  every item from the original modernization roadmap has been implemented and reconciled)
- **Service coverage expansion round 5**: Cognito federation providers beyond user pools —
  `CognitoIdentityProvider` (SAML/OIDC/social provider configured inside a user pool, no `:arn`,
  same sub-resource discipline as `Route53RecordSet`) under `:IdentityResource`, plus
  `IAMSAMLProvider` and `IAMOIDCProvider` (the OTHER federation path: IAM identity-provider trusts
  attached directly to a Cognito identity pool, which DO have real ARNs) — 160 classes total (was
  157), 153 object + 119 datatype properties, 2,181 triples. This was the last item on the original
  PRD §3 Future-scope roadmap; the section is now empty. New examples wire into both existing
  Cognito individuals from the original backfill round: `AppUserPool` gains a Google sign-in
  provider, `AppIdentityPool` gains a direct SAML federation. PRD REQ-039.
- **PRD v1.8**: one `new-requirement` patch (REQ-038) for the round-4 expansion below, proposed
  via `/prd-sync` and accepted
- **Service coverage expansion round 4**: AWS WAF (`WAFWebACL`, `WAFRuleGroup`, `WAFIPSet` under
  `:SecurityResource`), AWS Config (`ConfigRule`, `ConfigurationRecorder`, `ConfigConformancePack`
  under `:MonitoringResource`), AWS Direct Connect (`DirectConnectGateway`,
  `DirectConnectConnection`, `DirectConnectVirtualInterface` under `:NetworkingResource`), and a
  new `:DeploymentResource` category (disjoint from the other 10) for AWS CloudFormation
  (`CloudFormationStack`, `CloudFormationStackSet`, `CloudFormationChangeSet`) and AWS CodePipeline
  (`CodePipelinePipeline`, `CodePipelineStage`) — 157 classes total (was 142), 151 object + 118
  datatype properties, 2,152 triples. Reused the existing generic `:appliesTo` (WebACL → protected
  resource) and `:complianceStatus` properties instead of inventing redundant ones. New examples
  wire into 3 existing individuals from prior rounds: a CloudFormation stack now provisions the
  existing `WebServerInstance`, a Config rule evaluates the existing `ProductionVPC`, and a new
  Direct Connect gateway attaches into the existing `MainTransitGateway` — fulfilling the
  `TransitGatewayAttachment` class comment's original mention of Direct Connect gateways.
  `ConfigurationRecorder` and `CodePipelineStage` deliberately have no `:arn` (verified against
  each service's documented IAM resource types — account/region-level singleton settings and
  pipeline-internal sub-objects aren't independently ARNed). Caught a real name collision before
  it shipped: a draft `:hasStage` for CodePipeline would have collided with the existing
  `APIGateway`-scoped `:hasStage`, entailing a disjointness contradiction between
  `:DeploymentResource` and `:IntegrationResource` under OWL DL — renamed to `:hasPipelineStage`.
  SHACL warnings 45→47 (the two new no-ARN individuals), fully explained in
  `ontology/aws.shapes.ttl`'s header, which was also backfilled with the no-ARN types from rounds
  2–3 that had never been retroactively documented there. PRD REQ-038.
- **PRD v1.7**: one `new-requirement` patch (REQ-037) for the round-3 analytics expansion below,
  proposed via `/prd-sync` once `arangodb-memory-mcp` write access returned, and accepted
- **Service coverage expansion round 3**: a new `:AnalyticsResource` category (disjoint from the
  other 9, justified the same way `:AIResource` was) covering AWS Glue (`GlueDatabase`,
  `GlueTable`, `GlueCrawler`, `GlueJob`), Amazon Athena (`AthenaWorkGroup`, `AthenaDataCatalog`,
  `AthenaQueryExecution`), Amazon Kinesis (`KinesisStream`, `KinesisFirehoseDeliveryStream`,
  `KinesisAnalyticsApplication`), Amazon EMR (`EMRCluster`, `EMRStep`, `EMRNotebook`), and Amazon
  OpenSearch Service (`OpenSearchDomain`, `OpenSearchIndex`) — 142 classes total (was 126), 139
  object + 112 datatype properties, 1982 triples. Example instances form one coherent clickstream
  pipeline spanning all five services rather than disconnected one-offs. `AthenaQueryExecution`,
  `EMRStep`, and `OpenSearchIndex` deliberately have no `:arn`, verified against each service's
  documented IAM resource types rather than assumed. PRD REQ-037.
- **PRD v1.6**: four `new-requirement` patches (REQ-033–036) for the round-2 service expansion
  below, proposed via `/prd-sync` and accepted
- **Service coverage expansion round 2**: Amazon Route 53 (`Route53HostedZone`, `Route53RecordSet`,
  `Route53HealthCheck`), AWS Transit Gateway (`TransitGateway`, `TransitGatewayAttachment`,
  `TransitGatewayRouteTable`), Amazon ElastiCache (`ElastiCacheCluster`,
  `ElastiCacheReplicationGroup`), and AWS Systems Manager (`SSMParameter`, `SSMDocument`,
  `SSMPatchBaseline`) — 126 classes total (was 115), 128 object + 107 datatype properties, 1816
  triples. Same accuracy discipline as prior rounds: `Route53RecordSet` deliberately has no `:arn`
  (record sets aren't independently ARN-addressable in real AWS). Remaining §3 roadmap items
  (analytics, WAF/Config, CloudFormation/IaC, CodePipeline) deferred to a future round.
- **Agentic ontology-coverage monitor**: `.github/workflows/ontology-monitor.yml` (weekly cron +
  manual dispatch) + `tools/propose_ontology_updates.py` — checks the AWS "What's New" feed against
  the PRD's own declared scope using Claude, opens a PR with draft proposals when it finds
  something new (never edits `ontology/aws.ttl` directly). Replaces the broken `automation/` daemon
  (marked deprecated, not deleted — see `automation/README.md`). Requires an `ANTHROPIC_API_KEY`
  repo secret. PRD REQ-032.
- **Service coverage expansion**: AWS Organizations & Control Tower (`Organization`,
  `OrganizationalUnit`, `ControlTowerLandingZone`), Amazon Cognito (`CognitoUserPool`,
  `CognitoUserPoolClient`, `CognitoIdentityPool`), GuardDuty & Security Hub
  (`GuardDutyDetector`/`Finding`, `SecurityHubHub`/`StandardsSubscription`), and Amazon SageMaker
  (`NotebookInstance`, `Model`, `Endpoint`, `TrainingJob`, the latter also `prov:Activity`) —
  115 classes total (was 101), 121 object + 103 datatype properties, 1712 triples
- **PRD v1.4**: four `new-requirement` patches (REQ-028–031) proposed via the new bidirectional
  `/prd-sync` protocol and accepted, promoting the four service areas above from §3's roadmap
  into numbered requirements
- **Example data completeness** (closes drift alerts REQ-018-arn-completeness and
  REQ-018-policy-statement-coverage): backfilled `:arn` on all 70 example individuals whose AWS
  type has a real ARN, including 7 real public AWS-managed-policy ARNs (`AmazonEKSClusterPolicy`,
  `AmazonS3ReadOnlyAccess`, etc.); added 7 new `:PolicyStatement` individuals mirroring existing
  `:policyDocument` JSON, linked via `:hasStatement`. SHACL warnings dropped from 110 to 40 — the
  remainder is individuals of types confirmed to have no real AWS ARN (regions, availability
  zones, policy statements, trust policies, etc.) or AWS-managed policies whose content is owned
  by AWS, both expected by design rather than a backlog (see `ontology/aws.shapes.ttl` header)

## [0.5.0] - 2026-07-22

### Added
- **AI/Generative AI resources** (PRD REQ-022): `AIResource` category with `FoundationModel`,
  `BedrockAgent`, `BedrockKnowledgeBase`, `BedrockGuardrail`, `BedrockDataSource`, and
  `ModelInvocation`, plus `invokesModel`/`usesKnowledgeBase`/`ingestsDataSource`/`hasGuardrail`/
  `invocationOf` properties and example instances
- **IAM Identity Center resources** (PRD REQ-023): `IdentityCenterInstance`,
  `IdentityCenterPrincipal`/`IdentityCenterUser`/`IdentityCenterGroup`, `PermissionSet`, and
  `AccountAssignment`, plus `hasPermissionSet`/`assignsPermissionSet`/`assignsPrincipal`/
  `assignsToAccount` properties and example instances
- **Property hierarchy** (PRD REQ-024): eight previously-flat properties
  (`podRunsOn`, `runsOnCluster`, `usesContainerImage`, `hasNodeGroup`, `hasTaskDefinition`,
  `attachedTo`, `encryptedWith`, `routesTrafficThrough`) declared `rdfs:subPropertyOf` their
  generic superproperty (`dependsOn`, `uses`, or `contains`)
- **SHACL shapes** (PRD REQ-025): `ontology/aws.shapes.ttl` with closed-world validation shapes
  for `VPC`, `StepFunction`, `PermissionSet`, `AccountAssignment`, `S3Bucket`, and `IAMPolicy`,
  checked in CI via `tests/test_shacl_validation.py` (new `pyshacl` dependency)
- **PROV-O alignment** (PRD REQ-026): `AWSResource rdfs:subClassOf prov:Entity`;
  `ModelInvocation rdfs:subClassOf prov:Activity`
- **SKOS concept scheme** (PRD REQ-027): `AWSResourceCategoryScheme` with the 9 top-level
  resource categories punned as `skos:Concept` (legal OWL 2 DL class/individual punning) —
  a browsable taxonomy orthogonal to the strict `owl:disjointWith` partitioning
- **Modern Python toolchain**: `pyproject.toml` (PEP 621) as the canonical dependency
  manifest with a `uv.lock` lockfile; ruff replaces black/isort/flake8/mypy; pytest runs
  the suite (`make test`, `make lint`, `make format`)
- **GitHub Actions CI**: lint + test matrix (Python 3.11/3.14) + TTL/OWL sync verification
  on every push and pull request
- **CLI smoke tests** (`tests/test_tools_smoke.py`): every tool must answer `--help` and
  byte-compile — guards against the argparse-crash class of bug
- **OWL 2 DL compliance tests** (`tests/test_dl_compliance.py`): undeclared-term references
  and illegal axiom constructs (e.g. inverse-functional datatype properties) now fail CI

- **PRD-required IAM properties** (closes drift alerts REQ-009/REQ-010): `canAssumeRole`
  (IAM principal → assumable role) and `hasPolicy` (declared `owl:equivalentProperty` to the
  existing `hasPolicyAttachment`)
- **PRD v1.2, then v1.3**: all testable requirements now carry stable `REQ-NNN` identifiers used
  by drift tooling; scope updated to reflect implemented service coverage (including this
  release's AI/GenAI and Identity Center additions)

### Removed
- Dead code: `utils/config_validation.py` (296 lines, never imported), `mypy.ini`,
  `.coveragerc` (coverage config folded into `pyproject.toml`)

### Fixed
- **Ontology axioms**: Declared previously-missing `belongsToRegion` object property
  (was referenced only by VPC's cardinality restriction)
- **OWL 2 DL compliance**: Removed illegal `owl:InverseFunctionalProperty` typing from the
  `arn` datatype property; ARN uniqueness is now expressed with a DL-legal `owl:hasKey`
  axiom on `AWSResource`
- **Version metadata**: `owl:versionInfo` synchronized with CHANGELOG (0.4.0 → 0.4.2)
- **Documentation accuracy**: Corrected example-instance count (115 typed individuals, not
  535+), fixed README quick-example to use the real `encrypted` property, refreshed stale
  class/property counts, and corrected CHANGELOG release dates to match git history
- **Tooling**: Fixed `--quiet` argparse crash in `tools/monitor_aws_changes.py`; removed
  hardcoded ArangoDB password fallback in `tools/import_to_arangodb.py`
- **Example data gaps surfaced by SHACL**: `ProductionVPC` was missing both `:arn` and
  `:belongsToRegion` despite the latter being required by `VPC`'s cardinality restriction since
  the previous release; `DevOpsCustomPolicy` had a free-text `:policyDocument` but no structured
  `:hasStatement` link to its existing `:AllowEC2Describe` statement. Both fixed. The broader gap
  (most pre-2026 example individuals predate `:arn`) is tracked as a Warning-severity SHACL
  finding rather than backfilled wholesale — see the shapes file header for rationale.

### Changed
- **README.md**: Enhanced project introduction and value proposition
  - Added "Why Use the AWS Ontology?" section explaining project development benefits
  - Included Protégé visualization showing ontology class hierarchy and relationships
- **ArangoDB Documentation**: Comprehensive enhancement of integration guide
  - **Query Examples by Schema Type**: Added distinct query examples for RDF, LPG, and PG formats
  - **Import Script Clarity**: Enhanced import script to clearly specify graph schema types (RDF default, LPG, PG options)
  - **Schema Selection Guidance**: Added detailed comparison of when to use each graph type
  - **Multi-Format Support**: Complete examples for all three physical graph representations
  - Added detailed explanation of flexible physical schema options (LPG, PG, RDF)
  - Highlighted accelerated project development advantages for AWS graph use cases
  - Updated installation instructions to focus on Docker deployment
  - Added ArangoGraph free trial information
  - Included reference to official ArangoDB installation guide with Kubernetes and Linux coverage

## [0.4.2] - 2025-09-04

### Added
- **ArangoDB Integration**: Complete graph database integration using ArangoRDF
  - New comprehensive integration guide: `docs/ARANGODB_INTEGRATION.md`
  - Production-ready import tool: `tools/import_to_arangodb.py`
  - AQL query examples and performance optimization guidance
  - Troubleshooting documentation for common integration issues
- **Code Quality Improvements**: Comprehensive refactoring to eliminate code duplication
  - New shared utilities module: `utils/common.py` with centralized RDF operations
  - Base test class: `tests/base_test.py` reducing test setup duplication by 60%
  - Updated all test files to use common utilities and base classes
  - Enhanced error handling and validation across all tools

### Changed
- **Documentation**: Updated `README.md` and `docs/USAGE_GUIDE.md` with ArangoDB integration instructions
- **Testing Framework**: Refactored test suite with improved maintainability and consistency
- **Development Environment**: Enhanced with better code organization and shared utilities

### Fixed
- **Code Duplication**: Eliminated 6 instances of duplicate code patterns across test files
- **Build Artifacts**: Cleaned up all `__pycache__` directories and `.pyc` files
- **Test Reliability**: Fixed test compatibility issues with new base class structure

## [0.4.1] - 2025-09-04

### Fixed
- **Dependencies**: Installed missing `feedparser` dependency for AWS change monitoring tool
- **Virtual Environment**: Set up proper Python virtual environment with all required dependencies
- **Documentation**: Updated README.md metrics to reflect accurate example instance count (535+)
- **Monitoring**: AWS change monitoring tool now fully functional, tracking 52 recent changes across 11 services

### Changed
- **Development Environment**: Enhanced with complete dependency management and virtual environment setup
- **Testing**: All quality tests continue to pass with updated environment

## [0.4.0] - 2025-09-04

### Added
- **Missing AWS Services**: Comprehensive addition of 17 new AWS service classes to complete ontology coverage
  - **Compute Services**: `AutoScalingGroup`, `ECSContainerInstance`
  - **Storage Services**: `EFSFileSystem`, `RDSCluster`, `RDSSnapshot`
  - **Database Services**: `DynamoDBTable`, `DocumentDBCluster`, `RedshiftCluster`
  - **Networking Services**: `ElasticIP`, `ELBv2TargetGroup`, `NetworkInterface`, `NetworkACL`, `VPCEndpoint`
  - **Security Services**: `KMSKey`, `KMSAlias`, `SecretsManagerSecret`, `SecurityGroupRule`
  - **Identity Services**: `IAMInstanceProfile`
  - **Content Delivery**: `CloudFrontDistribution`
- **Comprehensive Examples**: 143+ new example instances covering all newly added services with realistic configurations
- **Enhanced Service Coverage**: Complete mapping support for common AWS node labels and resource types

### Changed
- **Ontology Growth**: 6.3% increase in triples (1,095 → 1,169), 24% increase in classes (71 → 88)
- **Example Growth**: 37% increase in example instances (390+ → 533+)
- **Complete Service Coverage**: Now supports all major AWS services for infrastructure modeling

### Fixed
- **Property Domain/Range Issues**: Fixed missing domain and range declarations for inverse properties (`approvesUseOf`, `attachmentOf`, `audits`, `availabilityZoneOf`)
- **Format Synchronization**: Maintained OWL ↔ TTL consistency throughout all additions
- **Quality Assurance**: All ontology quality tests passing after enhancements

## [0.3.0] - 2025-07-31

### Added
- **Container Services**: Complete ECS, EKS, Fargate, and ECR modeling (10 classes, 18 properties)
- **API & Integration Services**: API Gateway, Step Functions, EventBridge, SNS, SQS (12 classes, 38 properties)
- **Enhanced Relationships**: Temporal (`createdBefore`, `replacedBy`), cost (`incursChargeFor`, `optimizedBy`), and compliance (`compliesWith`, `auditedBy`) modeling (23 object properties, 18 data properties)
- **Semantic Axioms**: Cardinality constraints, disjoint class declarations, property characteristics (functional, transitive, symmetric)
- **Protégé Integration**: Complete visual exploration guide and 22 SPARQL query examples
- **Format Import Statements**: Examples file now properly imports the main ontology
- **Comprehensive Documentation**: Protégé guide, SPARQL examples, usage documentation

### Changed
- **Ontology Growth**: 84% increase in triples (596 → 1,095), doubled classes (35 → 71), tripled properties (45 → 155)
- **Enhanced Examples**: 390+ example instances with container, API, and integration scenarios
- **Improved Testing**: Extended test suite for container services, API services, and relationship validation

### Fixed
- **Format Synchronization**: Robust OWL ↔ TTL conversion and validation
- **Import Dependencies**: Proper ontology imports in examples file
- **Test Coverage**: Comprehensive validation across all new service categories
- Updated requirements.txt with optional testing dependencies

## [0.2.0] - 2025-07-30

### Added
- Comprehensive IAM classes and properties
- Data properties for all resource types
- OWL axioms and cardinality constraints
- Extensive example instances in TTL format
- Dual-format support (OWL and TTL)
- Format synchronization tools and tests
- IAM policy document structures
- Trust relationships and permission boundaries

### Changed
- Fixed class hierarchy inconsistencies
- Enhanced property domains and ranges
- Improved inverse property declarations
- Updated version info to 0.2.0

### Fixed
- AWSAccount now properly subclass of AWSResource
- Corrected cardinality constraints for IAM entities
- Fixed property inheritance issues

## [0.1.0] - 2025-07-30

### Added
- Initial ontology structure with core AWS classes
- Basic class hierarchy for AWS resources
- Fundamental object and data properties
- Project documentation (README, PRD, LICENSE)
- Git repository setup
- Initial examples for core services

### Infrastructure
- Project repository structure
- Development tooling setup
- Documentation framework

## Template for Future Releases

```markdown
## [X.Y.Z] - YYYY-MM-DD

### Added
- New service classes: ServiceX, ServiceY
- New properties: hasFeatureZ, supportsPatternW
- New example instances for ServiceX

### Changed
- Updated IAMPolicy to support new condition types
- Enhanced EC2Instance with new instance types
- Improved documentation for PropertyABC

### Deprecated
- OldServiceClass (will be removed in vX.0.0)
- Use NewServiceClass instead

### Removed
- UnsupportedFeature (deprecated in vX.Y.0)

### Fixed
- Corrected domain/range for propertyABC
- Fixed cardinality constraint for ClassXYZ

### Security
- Updated IAM policy patterns for new security features
```

## Version History Summary

- **v0.6.0**: Permanent w3id namespace, HermiT-verified consistency, working ArangoDB import,
  service coverage rounds 1-5 (162 classes), ontology provenance annotations
- **v0.5.0**: AI/GenAI, workforce identity, governance, detective security, SHACL, PROV-O, SKOS

- **v0.4.2**: ArangoDB integration, code quality improvements
- **v0.4.1**: Documentation and metrics corrections
- **v0.4.0**: Expanded service coverage (security, analytics-adjacent, storage), new properties
- **v0.3.0**: Container services, API integration, Protégé support
- **v0.2.0**: Enhanced IAM focus, dual-format support, comprehensive testing
- **v0.1.0**: Initial ontology with core AWS service coverage

## Migration Notes

### From v0.5.0 to v0.6.0
- Replace the namespace `http://www.semanticweb.org/aws-ontology#` with
  `https://w3id.org/arango-solutions/aws-ontology#` in data and queries (a plain text
  substitution is sufficient).
- Policy statement data: rename `aws:hasResource` to `aws:hasStatementResource` where the
  subject is a `PolicyStatement`.
- Security group rules linked with `aws:memberOf` should use `aws:securityGroupRuleOf`.
- Data that relied on `aws:appliesTo` running from a resource to its security group should be
  reversed (security group → resource).

### From v0.1.0 to v0.2.0
- No breaking changes
- All v0.1.0 queries remain compatible
- New IAM capabilities available
- Examples significantly expanded

## Links
- [GitHub Releases](https://github.com/arango-solutions-org/aws-ontology/releases)
- [Contributing Guide](CONTRIBUTING.md)
- [Maintenance Strategy](docs/MAINTENANCE_STRATEGY.md) 