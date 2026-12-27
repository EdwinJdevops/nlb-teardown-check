# NLB Teardown Check · 0.1.1 preview

For platform teams retiring a Kubernetes LoadBalancer Service managed by the AWS Load Balancer Controller. Record the Service UID and the AWS Network Load Balancer ARN before teardown. After your existing workflow runs, check those same identities. The tool has no delete operation.

**Validation status** · Offline fixtures and mocked CLI calls only. Live EKS validation remains open. Intended for non-production trials.

**Upgrade from 0.1.0** · Discard old absence results. A synthetic test showed that an unmarked incomplete AWS list could yield false absence. Recollect with 0.1.1. When the list omits the recorded ARN, a separate exact-ARN query must return the AWS CLI v2 standard English LoadBalancerNotFound diagnostic with status 254. Success, timeouts, permissions errors and unfamiliar error formats yield unknown. Old negative snapshots lack the required missing_arn field. No check can establish the authenticity of edited JSON.

**Run before cluster removal.** Both observations require Kubernetes API access. [Try a staging comparison and report what changed](PILOT.md).

## Try in under a minute

From the extracted directory, use Python 3.10+ with no pip dependencies.

```sh
python3 -m unittest discover -v
python3 teardown.py compare examples/before.json examples/after.json
python3 teardown.py compare examples/before.json examples/remaining.json
```

The first comparison exits 0. The last deliberately exits 2 for human review. Run each separately in a shell that stops on errors.

## Capture in staging

Use a trusted AWS CLI v2 profile, kubectl configuration and Python environment. Set KUBE_CONTEXT, NAMESPACE, SERVICE and AWS_REGION to the staging values you have approved. Both capture commands accept --profile, otherwise the AWS CLI selects its default credentials. Use fresh filenames on every run.

```sh
mkdir -p .evidence
python3 teardown.py before --context "${KUBE_CONTEXT:?}" --namespace "${NAMESPACE:?}" --service "${SERVICE:?}" --region "${AWS_REGION:?}" --output .evidence/before.json
```

Only after capture succeeds, let the owner run their existing approved teardown. Use a separate read-only step even when the deployment job fails.

```sh
python3 teardown.py after .evidence/before.json --output .evidence/after.json
python3 teardown.py compare .evidence/before.json .evidence/after.json --grace 300
```

Check each command's exit status. A successful capture only means the snapshot was written. Never compare a stale file after a capture error. The supplied GitHub workflow runs only the offline tests, with read-only repository access and no cloud credentials. Never run a PR's code with privileged credentials.

| Compare result | Exit | Meaning and action |
|---|---:|---|
| absent | 0 | No Service at the recorded name and the exact ARN lookup confirmed the regional absence. Retain the evidence. |
| review | 2 | Service missing, original ARN still present after the interval. Check bindings, replacement workloads, other consumers and controller events manually. |
| unknown | 3 | Incomplete, changed or inconsistent evidence. Collect again and check identity and permissions. |
| retain | 4 | Original Service UID and ARN observed. Check the teardown job and finalizers. |
| pending | 5 | Service missing but ARN present before the interval expires. Recollect into a fresh file. |

Grace is seconds **between observations**, not time since deletion. The 300-second default is an adjustable example. An argument parsing error also exits 2 with usage text. Only interpret a valid JSON verdict on stdout as a comparison result.

## Evidence and access

1. AWS STS GetCallerIdentity identifies the account. Kubernetes needs get on namespace kube-system (its UID is a cluster proxy) and get on the specific Service. Only use a stable, trusted context.
2. The baseline requires a live LoadBalancer Service with a single status hostname matching one regional NLB. AWS CLI [DescribeLoadBalancers](https://docs.aws.amazon.com/cli/latest/reference/elbv2/describe-load-balancers.html) lists the region with automatic pagination. Allow elasticloadbalancing:DescribeLoadBalancers and elasticloadbalancing:DescribeTags. Inventory cost scales with regional fleet size. Each subprocess times out after 90 seconds.
3. Recheck the recorded ARN even if the Service has vanished. Compare account, region, context, kube-system UID, namespace, name, ARN and the original Service UID. Require elbv2.k8s.aws/cluster, service.k8s.aws/stack matching namespace/name, and service.k8s.aws/resource equal to LoadBalancer when present. Other tagging schemes are outside this preview.
4. JSON contains internal identifiers. Restrict files to the incident team, keep unedited originals and delete according to your retention policy. Snapshots are unsigned, sequential reads. Trust the collector, clock, API visibility and files. A successful empty Service read with --ignore-not-found is interpreted as absence. A silent partial response or stale observation can mislead. Repeat independently before operational decisions.

This check cannot prove exclusive ownership, teardown intent, the absence of replacement resources, final billing or cleanup of associated target groups. Never automate deletion from the result. If you already retain the UID and ARN, compare the [native alternatives and pilot scope](SUPPORT.md).

## Release gate

Before production use, validate in an authorized disposable staging workflow. Compare the same ARN against the native AWS waiter and the same Service against kubectl. Record tool and controller versions, timestamps, manual investigation time and every disagreement. Rehearse permission denial and name reuse. Stop on any false absence. Retire this tool if native checks plus captured identifiers are just as useful.
