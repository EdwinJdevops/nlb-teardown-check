"""Read-only Service/NLB evidence comparison. Python 3.10+, standard library."""
import argparse
import json
import math
import os
import re
import sys
from datetime import datetime, timezone

SCOPE = ('account','region','context','cluster_uid','namespace','service','arn')
CODES = {'absent':0,'review':2,'unknown':3,'retain':4,'pending':5}
TAGS = ('elbv2.k8s.aws/cluster','service.k8s.aws/stack','service.k8s.aws/resource')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def validate(s):
    require(isinstance(s, dict), 'invalid snapshot')
    for k in SCOPE + ('observed_at',):
        require(isinstance(s.get(k), str) and s[k].strip() == s[k] and s[k], 'missing or invalid ' + k)
    require(re.fullmatch(r'[0-9]{12}', s['account']), 'invalid account')
    require(re.fullmatch(r'[a-z]{2}(-[a-z]+)+-[0-9]+', s['region']), 'invalid region')
    for k in ('namespace','service'):
        require(re.fullmatch('[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?', s[k]), 'invalid name')
    arn = s['arn'].split(':')
    require(len(arn)==6 and arn[0]=='arn' and arn[1] in ('aws','aws-cn','aws-us-gov')
            and arn[2:5]==['elasticloadbalancing',s['region'],s['account']]
            and re.fullmatch(r'loadbalancer/net/[a-zA-Z0-9-]{1,32}/[0-9a-f]{16}',arn[5]), 'invalid NLB ARN or scope')
    uid = s['uid']
    require(uid is None or isinstance(uid,str) and uid.strip()==uid and uid,'invalid UID')
    require(type(s['exists']) is bool and isinstance(s['tags'],dict),'invalid presence or tags')
    keys = set(SCOPE) | {'observed_at','uid','exists','tags'}
    if not s['exists']:
        keys.add('missing_arn')
        require(s.get('missing_arn') == s['arn'], 'missing exact ARN confirmation')
    require(set(s) == keys, 'unrecognized snapshot fields')
    tags = s['tags']
    if s['exists']:
        require(all(isinstance(tags.get(k),str) and tags[k].strip() for k in TAGS)
                and tags[TAGS[1]]==s['namespace']+'/'+s['service']
                and tags[TAGS[2]]=='LoadBalancer','incomplete or conflicting ownership tags')
    else:
        require(not tags, 'unexpected tags on absent NLB')
    ts = s['observed_at']
    require(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?Z',ts),'expected UTC timestamp')
    observed = datetime.fromisoformat(ts[:-1]+'+00:00')
    require(observed <= datetime.now(timezone.utc), 'future observation')
    return observed


def compare(b,a,grace):
    try:
        start,end = validate(b),validate(a)
        require(type(grace) in (int,float) and math.isfinite(grace) and grace>=0,'invalid grace')
        require(b['uid'] and b['exists'],'missing baseline')
        require(all(b[k]==a[k] for k in SCOPE),'scope mismatch')
        require(end>start,'non-increasing capture time')
        if a['exists']:
            require(b['tags'][TAGS[0]]==a['tags'][TAGS[0]],'cluster tag changed')
        if a['uid'] is not None:
            require(a['uid']==b['uid'] and a['exists'],'replacement or inconsistent Service')
            return 'retain','original Service and NLB still observed'
        if not a['exists']:
            return 'absent','both recorded objects absent at observation'
        if (end-start).total_seconds()<grace:
            return 'pending','observation interval shorter than grace'
        return 'review','original NLB persists after Service disappeared; check other owners'
    except (KeyError,TypeError,ValueError,OverflowError) as error:
        return 'unknown',str(error)


def decide(before,after,grace):
    return compare(before,after,grace)[0]


def read(path):
    def unique(items):
        require(len(dict(items))==len(items),'duplicate JSON key')
        return dict(items)
    with open(path,encoding='utf8') as f:
        return json.load(f,object_pairs_hook=unique)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    for cmd in ('before','after','compare'):
        p=sub.add_parser(cmd)
        if cmd!='before':
            p.add_argument('baseline')
        if cmd=='compare':
            p.add_argument('observation')
            p.add_argument('--grace',type=int,default=300)
        else:
            p.add_argument('--output',required=True)
            p.add_argument('--profile')
            if cmd=='before':
                for name in ('namespace','service','region','context'):
                    p.add_argument('--'+name,required=True)
    args=parser.parse_args()
    try:
        if args.action!='before':
            b=read(args.baseline)
            validate(b)
            require(b['uid'] and b['exists'],'invalid baseline')
        if args.action=='compare':
            result,reason=compare(b,read(args.observation),args.grace)
            print(json.dumps(dict(result=result,reason=reason)))
            return CODES[result]
        from collector import collect
        src=vars(args) if args.action=='before' else b
        for k in ('namespace','service','region','context'):
            require(src[k].strip() and not src[k].startswith('-'),'invalid CLI argument')
        data=collect(src['namespace'],src['service'],src['region'],src['context'],args.profile,src.get('arn'))
        if isinstance(data.get('tags'),dict):
            data['tags']={k:data['tags'][k] for k in TAGS if k in data['tags']}
        validate(data)
        if args.action=='before':
            require(data['uid'] and data['exists'],'missing baseline')
        else:
            require(all(b[k]==data[k] for k in SCOPE),'scope changed')
        payload=json.dumps(data,indent=2,sort_keys=True)
        with open(args.output,'x',opener=lambda path,flags:os.open(path,flags,0o600)) as f:
            f.write(payload+'\n')
        return 0
    except (OSError,RuntimeError,ValueError,TypeError,KeyError,RecursionError) as e:
        print(json.dumps(dict(result='unknown',reason=str(e))),file=sys.stderr)
        return 3


if __name__=='__main__':
    sys.exit(main())
