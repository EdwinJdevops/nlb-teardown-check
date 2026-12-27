# Staging field trial

For engineers who routinely remove Services before retiring EKS clusters. Skip if Kubernetes is already unavailable, your Service uses another load balancer type, or you cannot observe the AWS account. No new cluster or cloud spend is needed if the team already runs this workflow.

1. Pick one already scheduled non-production teardown. Keep the owner in control of changes. Never delay emergency cleanup to collect evidence.
2. Record the current procedure, its last failure or a clean run, and the hands-on time spent finding identifiers. Keep any incident details private.
3. Run the README baseline immediately before the approved change. Keep Kubernetes reachable. Have the operator perform the normal change and check the original Service and NLB with the team's existing method. For a native comparison, wait for Service deletion with kubectl and check the original ARN with the AWS CLI waiter. Keep one ARN per check. Record timestamps. A timeout alone cannot prove a residual resource.
4. Capture the second observation at the same inspection point. Compare identity, account, region and timing. If observations disagree, pause reliance and independently recheck with the operator. Record transient differences separately. Never use this tool to authorize deletion.
5. Repeat on another scheduled teardown if the first trial helped. Measure setup once and hands-on investigation time each run. Record whether the operator acted differently. Compare against the cost of simply keeping the original ARN in CI.

| Trial | Current method and minutes | Check minutes | Verdict | Independent result | Action changed | Repeat use |
|---|---|---|---|---|---|---|
| First | | | | | | |
| Repeat | | | | | | |

[Share a redacted field report](https://github.com/EdwinJdevops/nlb-teardown-check/issues/new?template=field-report.md) or keep this worksheet private. A negative result is useful. No telemetry is sent by this project.
