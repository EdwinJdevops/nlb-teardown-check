import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_collector import ACCOUNT, NLB, SVC, ARN, TAG, reply, NOT_FOUND
import teardown


class CliTest(unittest.TestCase):
    def call(self, *args):
        with patch.object(sys,'argv',['teardown.py',*map(str,args)]), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return teardown.main()

    def test_round_trip(self):
        head = [reply({'Account':ACCOUNT}),reply({'kind':'Namespace','metadata':{'uid':'k1','name':'kube-system'}})]
        tags = [TAG,{'Key':'elbv2.k8s.aws/cluster','Value':'lab'},
                {'Key':'service.k8s.aws/resource','Value':'LoadBalancer'}]
        responses = head+[reply(SVC),reply({'LoadBalancers':[NLB]}),
                         reply({'TagDescriptions':[{'ResourceArn':ARN,'Tags':tags}]})]
        post = head+[subprocess.CompletedProcess([],0,stdout=b''),reply({'LoadBalancers':[]}),NOT_FOUND]
        with tempfile.TemporaryDirectory() as d, patch('collector.subprocess.run', side_effect=responses+post+post):
            b,a=Path(d)/'b.json',Path(d)/'a.json'
            self.assertEqual(self.call('before','--context','lab','--region','us-east-1','--namespace','apps','--service','api','--output',b),0)
            self.assertEqual(self.call('after',b,'--output',a),0)
            self.assertEqual(self.call('compare',b,a),0)
            self.assertEqual(self.call('after',b,'--output',a),3)
            self.assertEqual(json.loads(a.read_text())['arn'],ARN)

    def test_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'bad'
            path.write_text('{"uid":"one","uid":null}')
            with self.assertRaises(ValueError):
                teardown.read(path)

    def test_examples(self):
        e=Path(__file__).parent/'examples'
        self.assertEqual(self.call('compare',e/'before.json',e/'remaining.json'),2)
        self.assertEqual(self.call('compare',e/'before.json',e/'remaining.json','--grace','600'),5)
        self.assertEqual(self.call('compare',e/'before.json',e/'before.json'),3)
