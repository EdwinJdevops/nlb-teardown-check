"""Read-only AWS CLI v2 and kubectl adapter for one Service and its NLB.

Trust the configured CLIs, profiles and kubeconfig. Reads are sequential, not
an atomic snapshot. No command output or resource credentials enter exceptions.
"""
from datetime import datetime, timezone
import json
import re
import subprocess


def _require(ok, why):
    if not ok:
        raise RuntimeError(why)


def _string(value):
    return isinstance(value, str) and bool(value.strip())


def _read(argv, *, allow_missing=False):
    try:
        reply = subprocess.run(argv, check=True, capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=90)
        if allow_missing and not reply.stdout.strip():
            return None
        data = json.loads(reply.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise RuntimeError(f"{argv[0]} read failed ({type(exc).__name__})") from None
    _require(isinstance(data, dict), "Expected a JSON object")
    return data


def _metadata(obj, kind, name):
    meta = obj.get("metadata")
    _require(obj.get("kind") == kind and isinstance(meta, dict)
             and meta.get("name") == name and _string(meta.get("uid")),
             f"Unexpected {kind} metadata")
    return meta


def _tags(reply, arn):
    rows = reply.get("TagDescriptions")
    _require(isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict)
             and rows[0].get("ResourceArn") == arn and isinstance(rows[0].get("Tags"), list),
             "Missing or mismatched NLB tag description")
    tags = {}
    for tag in rows[0]["Tags"]:
        _require(isinstance(tag, dict) and _string(tag.get("Key"))
                 and tag["Key"] not in tags and isinstance(tag.get("Value"), str),
                 "Invalid or duplicate tag")
        tags[tag["Key"]] = tag["Value"]
    # Keep unrelated operator tags out of persisted artifacts.
    allowed = ("elbv2.k8s.aws/cluster", "service.k8s.aws/stack", "service.k8s.aws/resource")
    return {key: tags[key] for key in allowed if key in tags}


def collect(namespace, service, region, context, profile, arn=None):
    """Capture a Service's NLB or recheck the exact ARN from an earlier capture."""
    for arg in (namespace, service, region, context, *(() if profile is None else (profile,))):
        _require(_string(arg) and not arg.startswith("-") and "\x00" not in arg,
                 "Invalid CLI argument")
    for name in (namespace, service):
        _require(re.fullmatch(r"[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?", name),
                 "Expected a DNS label")
    _require(re.fullmatch(r"[a-z0-9-]+", region), "Invalid AWS region")

    def command(*args):
        cmd = ["aws", *args, "--region", region, "--output", "json", "--no-cli-pager"]
        if profile is not None:
            cmd.extend(["--profile", profile])
        return cmd

    def aws(*args):
        return _read(command(*args))

    account = aws("sts", "get-caller-identity").get("Account")
    _require(isinstance(account, str) and re.fullmatch("[0-9]{12}", account),
             "Missing AWS account number")
    prefix = rf"arn:aws[a-z0-9-]*:elasticloadbalancing:{re.escape(region)}:{account}:loadbalancer/"
    if arn is not None:
        _require(_string(arn) and re.fullmatch(prefix + r"net/[A-Za-z0-9-]+/[a-f0-9]{16}", arn),
                 "Expected a network load balancer ARN in this account and region")

    kube = ["kubectl", "--context", context, "get"]
    cluster = _read([*kube, "namespace", "kube-system", "-o", "json"])
    cluster_uid = _metadata(cluster, "Namespace", "kube-system")["uid"]
    svc = _read([*kube, "service", service, "--namespace", namespace,
                 "--ignore-not-found", "-o", "json"], allow_missing=True)
    uid = None
    if svc is not None:
        meta = _metadata(svc, "Service", service)
        _require(meta.get("namespace") == namespace, "Unexpected Service namespace")
        uid = meta["uid"]

    hostname = None
    if arn is None:
        _require(svc is not None, "Service absent before capture")
        try:
            ingress = svc["status"]["loadBalancer"]["ingress"]
            _require(svc["spec"]["type"] == "LoadBalancer" and not meta.get("deletionTimestamp")
                     and isinstance(ingress, list) and len(ingress) == 1,
                     "Expected a live LoadBalancer Service with one ingress")
            hostname = ingress[0]["hostname"]
            _require(_string(hostname), "Missing NLB hostname")
        except (KeyError, TypeError):
            raise RuntimeError("Service not ready for NLB capture") from None

    # AWS CLI auto-paginates. Never infer absence from a failed or truncated read.
    result = aws("elbv2", "describe-load-balancers")
    rows = result.get("LoadBalancers")
    _require(isinstance(rows, list) and not result.get("NextMarker") and not result.get("NextToken"),
             "Incomplete load balancer inventory")
    matches = []
    for row in rows:
        _require(isinstance(row, dict) and _string(row.get("LoadBalancerArn"))
                 and re.fullmatch(prefix + r"(app|net|gwy)/[A-Za-z0-9-]+/[a-f0-9]{16}", row["LoadBalancerArn"])
                 and _string(row.get("DNSName")), "Invalid load balancer inventory row")
        if (row["LoadBalancerArn"] == arn if arn is not None else row["DNSName"] == hostname):
            matches.append(row)
    _require(len(matches) <= 1 and (arn is not None or matches), "Ambiguous or missing NLB match")
    tags = {}
    if matches:
        arn = matches[0]["LoadBalancerArn"]
        _require(matches[0].get("Type") == "network" and "/net/" in arn, "Expected an NLB")
        tags = _tags(aws("elbv2", "describe-tags", "--resource-arns", arn), arn)
    confirmation = {}
    if not matches:
        # A regional list alone cannot prove the saved ARN disappeared.
        try:
            probe = subprocess.run(command("elbv2", "describe-load-balancers",
                                           "--load-balancer-arns", arn),
                                   capture_output=True, stdin=subprocess.DEVNULL, timeout=90)
        except (OSError, subprocess.SubprocessError):
            raise RuntimeError("Exact ARN lookup failed") from None
        expected = b"An error occurred (LoadBalancerNotFound) when calling the DescribeLoadBalancers operation:"
        _require(probe.returncode == 254 and not probe.stdout.strip()
                 and probe.stderr.strip().startswith(expected),
                 "Exact ARN lookup did not confirm absence")
        confirmation["missing_arn"] = arn
    return dict(**confirmation, account=account, region=region, context=context, namespace=namespace,
                service=service, uid=uid, arn=arn, exists=bool(matches), tags=tags,
                cluster_uid=cluster_uid,
                observed_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
