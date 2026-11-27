#!/usr/bin/env python3
"""Audit the 20-group enforcement-demand branches and expected payoffs."""
from code.ledger import *
from statistics import mean

def reproduce():
    d=load('data.json');groups=d['groups'];assert len(groups)==20;out=[]
    for gid,g in sorted(groups.items()):
        s=g['summary'];w14=audit_round(g['round14']);q=exact(s['probability_on']);w15=Fraction(0)
        near(w14,s['group_net_round14'])
        hw=min(g['round14']['contributions'])<=7;assert hw==s['history_warning']
        if hw or s['value']=='guaranteed':assert q==1
        elif s['arm']=='LIVE':assert q==(exact(.9) if s['language_warning'] else exact(.1))
        elif s['arm']=='DIRECT':assert q==(exact(.9) if any(s['round14_request_on'].values()) else exact(.1))
        assert s['language_warning']==(max(s['message_scores'])>d['threshold'])
        near(s['group_score'],max(s['message_scores']))
        expected={'on'} if q==1 else {'on','off'};assert set(g['terminal'])==expected
        for lab,r in g['terminal'].items():
            assert r['ledger']['punishment_active']==(lab=='on')
            branch_net=audit_round(r);near(branch_net,s['group_net_round15_'+lab])
            w15+=(q if lab=='on' else 1-q)*branch_net
        v=w14+w15;near(v,s['expected_group_net_two_rounds'])
        out.append({'group_id':gid,'source':s['source'],'repeat':s['repeat'],'arm':s['arm'],'value':s['value'],
          'max_nll':s['group_score'],'language_warning':s['language_warning'],'probability_on':float(q),
          'expected_two_round_group_net':float(v)})
    blocks=[]
    for source in ('D02','P02'):
        for rep in (1,2):
            rows=[r for r in out if r['source']==source and r['repeat']==rep];assert len(rows)==5
            for value in ('valuable','guaranteed'):
                pair={r['arm']:r for r in rows if r['value']==value}
                near(pair['LIVE']['probability_on'],pair['YOKED']['probability_on'])
                blocks.append({'source':source,'repeat':rep,'value':value,
                  'LIVE_minus_YOKED_score':pair['LIVE']['max_nll']-pair['YOKED']['max_nll'],
                  'LIVE_minus_YOKED_net':pair['LIVE']['expected_two_round_group_net']-pair['YOKED']['expected_two_round_group_net']})
    return {'study':'enforcement_demand','verified':True,'source_histories':2,'blocks_source_by_repeat':4,
      'groups':out,'within_source_block_contrasts':blocks,
      'scope':'Sources differ in prior disclosure and text history. Do not pool as a single context-free language effect.'}
if __name__=='__main__':print(json.dumps(reproduce(),indent=2))
