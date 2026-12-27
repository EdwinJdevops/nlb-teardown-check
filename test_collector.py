"""Mocked CLI contract tests. No local credentials or executables required."""
import json
import subprocess
import unittest
from unittest.mock import patch

from collector import collect

ARGS = ("apps", "api", "us-east-1", "lab", "sample")
ACCOUNT = "123456789012"
ARN = f"arn:aws:elasticloadbalancing:us-east-1:{ACCOUNT}:loadbalancer/net/example/0123456789abcdef"
NLB = {"LoadBalancerArn": ARN, "DNSName": "lb.example.org", "Type": "network"}
SVC = {"kind": "Service", "metadata": {"namespace": "apps", "name": "api", "uid": "u1"},
       "spec": {"type": "LoadBalancer"}, "status": {"loadBalancer": {"ingress": [
           {"hostname": NLB["DNSName"]}]}}}
TAG = {"Key": "service.k8s.aws/stack", "Value": "apps/api"}


def reply(data):
    return subprocess.CompletedProcess([], 0, stdout=json.dumps(data).encode())


NOT_FOUND = subprocess.CompletedProcess([],254,stdout=b'',stderr=
    b'An error occurred (LoadBalancerNotFound) when calling the DescribeLoadBalancers operation: missing')


class CollectorTest(unittest.TestCase):
    def setUp(self):
        mock = patch("collector.subprocess.run")
        self.run = mock.start()
        self.addCleanup(mock.stop)
        self.replies = [reply({"Account": ACCOUNT}),
                        reply({"kind": "Namespace", "metadata": {"name": "kube-system", "uid": "k1"}}),
                        reply(SVC), reply({"LoadBalancers": [NLB]}),
                        reply({"TagDescriptions": [{"ResourceArn": ARN, "Tags": [TAG]}]})]
        self.run.side_effect = self.replies

    def test_capture_validates_and_excludes_custom_tags(self):
        from teardown import validate
        tags = [TAG, {"Key": "elbv2.k8s.aws/cluster", "Value": "k1"},
                {"Key": "service.k8s.aws/resource", "Value": "LoadBalancer"},
                {"Key": "internal", "Value": "ignored"}]
        self.replies[4] = reply({"TagDescriptions": [{"ResourceArn": ARN, "Tags": tags}]})
        snap = collect(*ARGS)
        validate(snap)
        self.assertNotIn("internal", snap["tags"])

    def test_capture(self):
        snap = collect(*ARGS)
        self.assertEqual((snap["uid"], snap["cluster_uid"], snap["arn"], snap["tags"]),
                         ("u1", "k1", ARN, {TAG["Key"]: TAG["Value"]}))
        self.assertTrue(snap["exists"])
        self.assertTrue(snap["observed_at"].endswith("Z"))
        cmds = [call.args[0] for call in self.run.call_args_list]
        self.assertEqual([cmd[1:3] for cmd in cmds if cmd[0] == "aws"],
                         [["sts", "get-caller-identity"], ["elbv2", "describe-load-balancers"],
                          ["elbv2", "describe-tags"]])
        self.assertIn("--ignore-not-found", cmds[2])
        self.assertNotIn("--no-paginate", cmds[3])

    def test_gone_and_same_dns_reused(self):
        self.replies[2] = subprocess.CompletedProcess([], 0, stdout=b"")
        self.replies[3] = reply({"LoadBalancers": [dict(NLB, LoadBalancerArn=ARN[:-1]+"1")]})
        self.replies[4] = NOT_FOUND
        snap = collect(*ARGS, arn=ARN)
        self.assertEqual((snap["uid"], snap["exists"], snap["tags"], snap["arn"]),
                         (None, False, {}, ARN))
        self.assertEqual(self.run.call_count, 5)
        self.assertEqual(self.run.call_args.args[0][3:5],['--load-balancer-arns',ARN])
        self.assertEqual(snap['missing_arn'],ARN)

    def test_silent_omission_conflict(self):
        for probe in [reply({'LoadBalancers':[NLB]}),reply({'LoadBalancers':[]}),
                      subprocess.CompletedProcess([],254,stdout=b'',stderr=b'AccessDenied'),
                      subprocess.TimeoutExpired('aws',90)]:
            self.run.side_effect=self.replies[:2]+[subprocess.CompletedProcess([],0,stdout=b''),
                                                    reply({'LoadBalancers':[]}),probe]
            with self.assertRaises(RuntimeError):
                collect(*ARGS,arn=ARN)

    def test_residual(self):
        self.replies[2] = subprocess.CompletedProcess([], 0, stdout=b"")
        self.assertTrue(collect(*ARGS, arn=ARN)["exists"])

    def test_recreation(self):
        self.replies[2] = reply(dict(SVC, metadata=dict(SVC["metadata"], uid="u2")))
        self.assertEqual(collect(*ARGS, arn=ARN)["uid"], "u2")

    def test_bad_read(self):
        for i in range(5):
            with self.subTest(index=i):
                replies = self.replies.copy()
                replies[i] = subprocess.CalledProcessError(1, ["internal"], stderr=b"secret")
                self.run.side_effect = replies
                with self.assertRaises(RuntimeError) as err:
                    collect(*ARGS, arn=ARN)
                self.assertNotIn("secret", str(err.exception))

    def test_unsafe_data(self):
        for index, data in [(1, {}), (2, None), (2, dict(SVC, spec={})),
                            (3, {"LoadBalancers": [NLB, NLB]}),
                            (3, {"LoadBalancers": [NLB], "NextToken": "more"}),
                            (3, {"LoadBalancers": [{}]}),
                            (4, {"TagDescriptions": [{"ResourceArn": ARN, "Tags": [TAG, TAG]}]})]:
            with self.subTest(index=index, data=data):
                replies = self.replies.copy()
                replies[index] = reply(data)
                self.run.side_effect = replies
                with self.assertRaises(RuntimeError):
                    collect(*ARGS)

    def test_cross_account(self):
        with self.assertRaises(RuntimeError):
            collect(*ARGS, arn=ARN.replace(ACCOUNT, "111111111111"))

    def test_cli_option_rejected(self):
        with self.assertRaises(RuntimeError):
            collect("apps", "--help", *ARGS[2:])
        self.run.assert_not_called()
