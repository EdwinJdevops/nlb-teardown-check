"""Synthetic, offline contract tests for a single Service and its recorded NLB."""

import unittest
from copy import deepcopy

from teardown import decide


def snapshot():
    return {
        "account": "123456789012",
        "region": "us-east-1",
        "context": "sandbox",
        "cluster_uid": "8258d7a7-2866-4337-9481-14831615679a",
        "namespace": "dev",
        "service": "api",
        "uid": "024db60c-9966-4d76-8ab7-0f811343da13",
        "arn": (
            "arn:aws:elasticloadbalancing:us-east-1:123456789012:"
            "loadbalancer/net/k8s-dev-api-0123456789/0123456789abcdef"
        ),
        "exists": True,
        "tags": {
            "elbv2.k8s.aws/cluster": "sandbox-eks",
            "service.k8s.aws/stack": "dev/api",
            "service.k8s.aws/resource": "LoadBalancer",
        },
        "observed_at": "2026-12-27T08:00:00Z",
    }


class DecisionTest(unittest.TestCase):
    def setUp(self):
        self.before = snapshot()
        self.remaining = dict(snapshot(), uid=None, observed_at="2026-12-27T08:05:00Z")
        self.gone = dict(self.remaining, exists=False, tags={}, missing_arn=self.before['arn'])

    def test_absence_requires_both_observations(self):
        self.assertEqual(decide(self.before, self.gone, 300), "absent")
        self.assertEqual(decide(self.before, self.remaining, 300), "review")
        still_live = dict(self.remaining, uid=self.before["uid"])
        self.assertEqual(decide(self.before, still_live, 300), "retain")
        inconsistent = dict(self.gone, uid=self.before["uid"])
        self.assertEqual(decide(self.before, inconsistent, 300), "unknown")

    def test_unconfirmed_or_foreign_absence(self):
        for extra in [dict(complete=False),dict(fresh=False),dict(version=10),
                      dict(observed_at='2099-01-01T00:00:00Z'),dict(missing_arn='wrong')]:
            self.assertEqual(decide(self.before,{**self.gone,**extra},0),'unknown')
        self.gone.pop('missing_arn')
        self.assertEqual(decide(self.before,self.gone,0),'unknown')

    def test_invalid_grace(self):
        for bad in (-1, False, "300", float("nan"), float("inf"), None):
            with self.subTest(grace=bad):
                self.assertEqual(decide(self.before, self.remaining, bad), "unknown")

    def test_elapsed_time_boundary(self):
        for seconds, verdict in [(299, "review"), (300, "review"), (301, "pending")]:
            with self.subTest(grace=seconds):
                self.assertEqual(decide(self.before, self.remaining, seconds), verdict)

    def test_fractional_seconds_from_collector(self):
        before = dict(self.before, observed_at="2026-12-27T08:00:00.000001Z")
        self.assertEqual(decide(before, self.remaining, 300), "pending")

    def test_wrong_snapshot_type(self):
        for malformed in (None, [], "null", 42):
            with self.subTest(snapshot=malformed):
                self.assertEqual(decide(malformed, self.gone, 300), "unknown")
                self.assertEqual(decide(self.before, malformed, 300), "unknown")

    def test_invalid_time_does_not_certify_absence(self):
        for bad in (self.before["observed_at"], "2026-12-27T07:59:59Z",
                    "2026-12-27T08:01:00", "bad", None, 0):
            with self.subTest(timestamp=bad):
                after = dict(self.gone, observed_at=bad)
                self.assertEqual(decide(self.before, after, 300), "unknown")

    def test_recreated_service_even_when_original_nlb_gone(self):
        replacement = "2ce42701-6145-41e7-9410-51a7bdcbcf8d"
        for after in (self.gone, self.remaining):
            with self.subTest(exists=after["exists"]):
                self.assertEqual(decide(self.before, dict(after, uid=replacement), 300), "unknown")

    def test_scope_mismatch_never_certifies_absence(self):
        changes = {
            "account": "987654321098",
            "region": "us-west-2",
            "context": "staging",
            "cluster_uid": "977a59ce-1f88-4dc3-88d3-6a8c0c9b5373",
            "namespace": "prod",
            "service": "other",
            "arn": self.before["arn"][:-1] + "0",
        }
        for key, value in changes.items():
            with self.subTest(key=key):
                after = {**self.gone, key: value}
                self.assertEqual(decide(self.before, after, 300), "unknown")

    def test_consistent_but_invalid_arn(self):
        arn = self.before["arn"]
        for bad in (
            "",
            "not-an-arn",
            arn.replace("net/", "app/"),
            arn.replace("us-east-1", "us-west-2"),
            arn.replace("123456789012", "987654321098"),
        ):
            with self.subTest(arn=bad):
                before, after = dict(self.before, arn=bad), dict(self.gone, arn=bad)
                self.assertEqual(decide(before, after, 300), "unknown")

    def test_partial_export_is_not_evidence_of_absence(self):
        for side in ("before", "after"):
            for key in self.before:
                with self.subTest(side=side, key=key):
                    before, after = self.before.copy(), self.gone.copy()
                    del (before if side == "before" else after)[key]
                    self.assertEqual(decide(before, after, 300), "unknown")

    def test_invalid_baseline(self):
        for change in ({"exists": False}, {"uid": None}, {"uid": ""}, {"tags": None}):
            with self.subTest(change=change):
                self.assertEqual(decide({**self.before, **change}, self.gone, 300), "unknown")

    def test_invalid_after_values_do_not_count_as_absence(self):
        for change in (
            {"exists": 0}, {"exists": "false"}, {"exists": None},
            {"uid": ""}, {"uid": False}, {"tags": []}, {"tags": self.before["tags"]},
        ):
            with self.subTest(change=change):
                self.assertEqual(decide(self.before, {**self.gone, **change}, 300), "unknown")

    def test_missing_or_changed_tracking_tags(self):
        for key in self.before["tags"]:
            for side in ("before", "after"):
                for action in ("remove", "replace"):
                    with self.subTest(key=key, side=side, action=action):
                        before, after = deepcopy(self.before), deepcopy(self.remaining)
                        tags = (before if side == "before" else after)["tags"]
                        if action == "remove":
                            del tags[key]
                        else:
                            tags[key] = "somebody-else"
                        self.assertEqual(decide(before, after, 300), "unknown")

    def test_wrong_stack_in_both_snapshots(self):
        for record in (self.before, self.remaining):
            record["tags"]["service.k8s.aws/stack"] = "prod/api"
        self.assertEqual(decide(self.before, self.remaining, 300), "unknown")


if __name__ == "__main__":
    unittest.main()
