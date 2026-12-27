# Support and implementation

## Choose the smallest check that works

| Need | Starting point |
| --- | --- |
| Wait for a Kubernetes object to disappear | [kubectl wait --for=delete](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_wait/) |
| Confirm the disappearance of one known load balancer ARN | [AWS CLI deletion waiter](https://docs.aws.amazon.com/cli/latest/reference/elbv2/wait/load-balancers-deleted.html) in the correct account and region. A timeout needs investigation. |
| Inspect an AWS account for resources | [cloud-nuke inspect-aws](https://github.com/gruntwork-io/cloud-nuke). Use the inspection command only. |
| Compare one Service's identity and its associated AWS Network Load Balancer (NLB) before and after teardown | Use this project's free, read-only workflow. Keep both observations private. |

A team that already preserves this mapping in CI can use the native checks directly. The [controller's tracking tags](https://kubernetes-sigs.github.io/aws-load-balancer-controller/latest/guide/service/annotations/) help investigation. Tags alone cannot establish exclusive ownership or permission to delete. A missing NLB does not establish that all associated resources or charges are gone.

[Controller issue #4773](https://github.com/kubernetes-sigs/aws-load-balancer-controller/issues/4773) describes manual comparison after a reported failure. The report does not establish a defect in the current release or its frequency.

## Free help

For a reproducible defect, open a repository issue with tool versions, a minimal synthetic example, expected behavior and actual result. Never post credentials, kubeconfig, raw inventory, ARNs, tags, customer names or internal endpoints. Community responses are best effort.

## Optional paid implementation

A proposed pilot covers one non-production cluster, account, region and teardown workflow. The client runs collection with its own read-only identity. Deliverables include a reviewed CI change, redacted example evidence, a staging walkthrough and a runbook for missing or conflicting observations.

Accept the pilot when the client can repeat the check, recognize a retained NLB, and distinguish incomplete evidence from confirmed absence. Production changes, deletion, on-call response and uptime guarantees are outside scope. Agree scope, fee, access, evidence retention and acceptance criteria privately before work begins. This page offers no service-level agreement.

For a cost sanity check, [AWS's US East (N. Virginia) example](https://aws.amazon.com/elasticloadbalancing/pricing/) uses a base NLB rate of $0.0225/hour. At 730 hours that is $16.43 rounded, before usage and other charges. Use the actual region, bill and measured investigation time to decide if paid work makes sense. No savings are guaranteed.
