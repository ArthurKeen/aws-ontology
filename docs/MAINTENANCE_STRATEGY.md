# AWS Ontology Maintenance Strategy

This document outlines strategies and processes for keeping the AWS Ontology synchronized with AWS service evolution, new features, and changes.

## 1. Change Detection Sources

### 1.1 AWS Official Sources
- **AWS What's New**: Primary source for new services and features
  - RSS Feed: `https://aws.amazon.com/new/feed/`
  - Website: `https://aws.amazon.com/new/`
- **AWS Documentation Updates**: Service-specific documentation changes
- **AWS API Reference Changes**: New APIs, parameters, and relationships
- **AWS CloudFormation Resource Types**: New resource types indicate new services/features
- **AWS Well-Architected Framework**: Architectural pattern updates

### 1.2 Community Sources
- **AWS Blog**: In-depth technical explanations
- **AWS re:Invent Sessions**: Annual conference announcements
- **AWS GitHub Repositories**: Open-source tool updates
- **AWS Developer Forums**: Community discussions on new features

### 1.3 Programmatic Monitoring
- **AWS CLI Updates**: New commands and options
- **AWS SDK Changes**: New service clients and methods
- **Terraform AWS Provider**: New resources and data sources
- **CDK Construct Library**: New construct patterns

## 2. Monitoring Strategy

### 2.1 Automated Monitoring
The [ontology coverage monitor](../.github/workflows/ontology-monitor.yml) runs every Monday and
Thursday in GitHub Actions. It uses an LLM to compare AWS "What's New" announcements with the scope in
[PRD §3](PRD.md), and opens a pull request with proposed additions for human review. It never edits
the ontology itself.

Each run looks back to the start of the last successful scheduled run, plus 12 hours. If the feed can't
be read, the run fails, and the next one covers what it missed. To catch up sooner, re-run the failed
run. A manual run does the same unless you set `days`, but the next scheduled run then covers the same
announcements again.

The feed holds only the latest 100 announcements, which in a busy week can be less than a week's worth. A
run warns when the feed doesn't go back far enough; check the missing days on the
[What's New page](https://aws.amazon.com/new/).

To look at changes by hand:

```bash
# Announcements from the last 7 days
python tools/monitor_aws_changes.py --source whats-new --days 7
```

Announcements show what AWS has just released, not what the ontology lacks. So each run also compares the
resource types CloudFormation publishes with
[`tools/cloudformation_types.json`](../tools/cloudformation_types.json), and the proposal lists the types
that file doesn't have yet, and the types with a class that AWS no longer lists. Each is proposed once:
a run leaves out the types that a merged or open proposal already lists.
If CloudFormation's list can't be read, the run fails; re-running it later loses nothing from that list.

```bash
# New types, and how much of CloudFormation the ontology covers
python tools/monitor_aws_changes.py --source cloudformation

# Record the new types; then set the class of each one the ontology models
python tools/monitor_aws_changes.py --source cloudformation --update-snapshot
```

Tracking API documentation (`--source api-docs`) is not implemented yet. The option runs, but finds
nothing.

### 2.2 Manual Review Process
- **Weekly Triage**: Review the monitor's proposal pull request
- **Monthly Review**: Systematic review of AWS What's New
- **Quarterly Deep Dive**: Comprehensive service documentation review
- **Annual Assessment**: Full ontology alignment with AWS architecture

### 2.3 Impact Assessment
For each detected change, evaluate:
1. **Relevance**: Does it affect services in our ontology scope?
2. **Impact Level**: New service, new feature, parameter change, deprecation
3. **Urgency**: Critical security/compliance vs. enhancement
4. **Effort**: Time required for ontology updates

## 3. Change Classification

### 3.1 High Priority Changes
- **New Core Services**: EC2, IAM, S3, VPC additions
- **Security/Compliance**: IAM policy changes, new security features
- **Architectural Patterns**: New service relationships
- **Deprecations**: Removal of services or features

### 3.2 Medium Priority Changes
- **Service Enhancements**: New parameters or options
- **Regional Availability**: Services in new regions
- **Performance Improvements**: Generally don't affect ontology
- **New Integrations**: Cross-service relationships

### 3.3 Low Priority Changes
- **UI/Console Changes**: Usually don't affect ontology
- **Pricing Changes**: Outside ontology scope
- **Documentation Updates**: May indicate minor clarifications

## 4. Update Process

### 4.1 Change Evaluation Workflow
```mermaid
graph TD
    A[Change Detected] --> B[Impact Assessment]
    B --> C{High Impact?}
    C -->|Yes| D[Immediate Update]
    C -->|No| E[Batch for Next Release]
    D --> F[Create Issue]
    E --> F
    F --> G[Design Update]
    G --> H[Implement Changes]
    H --> I[Test Changes]
    I --> J[Review & Approve]
    J --> K[Deploy Update]
    K --> L[Update Documentation]
```

### 4.2 Implementation Steps
1. **Create GitHub Issue**: Document the change and rationale
2. **Design Impact**: Identify affected classes, properties, examples
3. **Update Ontology**: Edit `ontology/aws.ttl`, then regenerate `aws.owl` with `make sync-ttl-to-owl`.
   For a new class, set it for its type in `tools/cloudformation_types.json`, if it has one
4. **Update Examples**: Add/modify example instances
5. **Run Tests**: Ensure all quality tests pass
6. **Update Documentation**: README, PRD, comments, and a CHANGELOG entry under `[Unreleased]`
7. **Open a Pull Request**: See [CONTRIBUTING.md](../CONTRIBUTING.md); CI must pass
8. **Version Bump**: Increment the ontology version when releasing, not in each change

### 4.3 Version Management
```
Major.Minor.Patch (e.g., 1.2.3)

Major: Breaking changes, significant restructuring
Minor: New services, classes, or properties (backward compatible)
Patch: Bug fixes, clarifications, minor updates
```

## 5. Automation Tools

### 5.1 Coverage Monitor
[`tools/propose_ontology_updates.py`](../tools/propose_ontology_updates.py), run twice a week by the
workflow in §2.1, drafts proposed classes for services the ontology doesn't cover. Its API keys and
settings are in [ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md).

### 5.2 Change Detection Script
[`tools/monitor_aws_changes.py`](../tools/monitor_aws_changes.py) lists recent AWS announcements
and writes change reports. It needs no API key.

### 5.3 Validation Pipeline
The test suite (`make test`) runs in [CI](../.github/workflows/ci.yml) on every pull request. It
covers OWL 2 DL consistency (HermiT), SHACL validation, documented ARN formats, OWL/TTL
synchronization and the ArangoDB import. Backward compatibility is checked in review.

## 6. Maintenance Schedule

### 6.1 Regular Activities
- **Weekly**: Review the coverage monitor's proposal pull request, process low-impact updates
- **Monthly**: 
  - Review AWS blog posts and major announcements
  - Process medium-impact changes
  - Update examples with new best practices
- **Quarterly**: 
  - Deep dive review of all monitored services
  - Architectural review for new patterns
  - Comprehensive testing and validation
- **Annually**: 
  - Full ontology review and refactoring
  - Update maintenance tools
  - Review and update this strategy

### 6.2 Emergency Response
For critical security or compliance changes:
1. **Same Day**: Create issue and begin assessment
2. **Within 48 Hours**: Implement and test changes
3. **Within 1 Week**: Deploy update and notify users

## 7. Change Documentation

### 7.1 Change Log Format
```markdown
## [Version] - YYYY-MM-DD

### Added
- New service classes: ServiceX, ServiceY
- New properties: hasFeatureZ, supportsPatternW

### Changed
- Updated IAMPolicy to support new condition types
- Enhanced EC2Instance with new instance types

### Deprecated
- OldServiceClass (will be removed in v2.0.0)

### Removed
- UnsupportedFeature (deprecated in v1.5.0)

### Fixed
- Corrected domain/range for propertyABC
```

### 7.2 Migration Guides
For breaking changes, provide:
- What changed and why
- Migration steps for users
- Backward compatibility timeline
- Example transformations

## 8. Quality Assurance

### 8.1 Validation Checklist
- [ ] All new classes have proper documentation
- [ ] Properties have appropriate domains and ranges
- [ ] Examples demonstrate new features
- [ ] Tests pass for all changes
- [ ] Version updated appropriately
- [ ] CHANGELOG.md updated
- [ ] Breaking changes documented

### 8.2 Review Process
1. **Self-Review**: Implementer validates changes
2. **Peer Review**: Second team member reviews
3. **Testing**: Automated and manual testing
4. **Approval**: Final sign-off before deployment

## 9. Community Engagement

### 9.1 User Communication
- **GitHub Releases**: Detailed release notes
- **Issue Tracking**: Transparent change discussions
- **Documentation Updates**: Keep README current
- **Migration Assistance**: Help users adapt to changes

### 9.2 Feedback Collection
- **GitHub Issues**: Bug reports and feature requests
- **User Surveys**: Periodic feedback collection
- **Usage Analytics**: Understanding common use cases

## 10. Tool Integration

### 10.1 Development Tools
- **Pre-commit Hooks**: Automatic validation
- **CI Pipeline**: Automated testing
- **Version Control**: Feature branches merged to `main` by pull request
- **Issue Tracking**: GitHub issues for change management

### 10.2 Monitoring Integration
- **Alerts**: Notification for high-priority changes
- **Dashboards**: Visual tracking of update status
- **Metrics**: Update frequency, test coverage, user adoption

## 11. Success Metrics

### 11.1 Timeliness
- **Critical Updates**: Within 48 hours of AWS announcement
- **Major Updates**: Within 2 weeks of AWS announcement
- **Minor Updates**: Within 1 month of AWS announcement

### 11.2 Quality
- **Test Coverage**: >95% for all new additions
- **Documentation**: 100% of new elements documented
- **User Satisfaction**: Measured through feedback

### 11.3 Completeness
- **Service Coverage**: Track percentage of in-scope AWS services
- **Feature Coverage**: Monitor completeness within covered services
- **Example Currency**: Examples reflect current AWS best practices

## 12. Risk Management

### 12.1 Identified Risks
- **AWS Rapid Change**: Services evolve faster than ontology updates
- **Breaking Changes**: AWS deprecations affect ontology structure
- **Resource Constraints**: Limited time for maintenance
- **Dependency Changes**: Third-party tools become unavailable

### 12.2 Mitigation Strategies
- **Automated Monitoring**: Reduce manual effort
- **Modular Design**: Isolate changes to specific areas
- **Version Control**: Enable rollback of problematic changes
- **Community Involvement**: Distribute maintenance effort

## 13. Future Enhancements

### 13.1 Planned Improvements
- **Machine Learning**: Automated change classification
- **API Integration**: Direct monitoring of AWS APIs
- **Semantic Versioning**: Automated version management
- **User Notifications**: Subscription-based update alerts

### 13.2 Research Areas
- **Natural Language Processing**: Automated documentation analysis
- **Graph Analysis**: Relationship pattern detection
- **Predictive Modeling**: Anticipate AWS service evolution
- **Collaborative Filtering**: Community-driven updates
