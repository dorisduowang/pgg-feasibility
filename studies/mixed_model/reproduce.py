#!/usr/bin/env python3
"""Reproduce conditional current-round ON/OFF mixed-model screening."""
from code.ledger import *

def reproduce():
    d=load('data.json');arms=d['arms'];assert len(arms)==12;paired={}
    prefix_cum=[Fraction(0)]*4
    assert len(d['source_prefix'])==3
    for t,r in enumerate(d['source_prefix'],1):
        assert r['round']==t;audit_round(r)
        prefix_cum=[a+exact(b) for a,b in zip(prefix_cum,r['ledger']['net_payoffs'])]
        check_equal([float(x) for x in prefix_cum],r['cumulative_net_earnings'])
    for gid,a in sorted(arms.items()):
        assert a['group_id']==gid and a['round']==4 and a['future_rounds_not_generated'] is True
        assert a['source_prefix_sha256']==d['source_prefix_sha256']
        w=audit_round(a)
        check_equal([float(x+exact(y)) for x,y in zip(prefix_cum,a['ledger']['net_payoffs'])],a['cumulative_net_earnings'])
        paired.setdefault(a['pair_id'],{})['ON' if a['punishment_active'] else 'OFF']=(a,w)
    out=[]
    for pid,ab in sorted(paired.items()):
        assert set(ab)=={'ON','OFF'};on,w1=ab['ON'];off,w0=ab['OFF']
        assert on['current_model_assignment']==off['current_model_assignment']
        assert on['composition']==off['composition'] and on['replicate']==off['replicate']
        out.append({'pair_id':pid,'delta_W4_ON_minus_OFF':float(w1-w0),'ON_group_net':float(w1),'OFF_group_net':float(w0)})
    assert len(out)==6
    pos=sum(x['delta_W4_ON_minus_OFF']>=4.8-1e-10 for x in out);neg=sum(x['delta_W4_ON_minus_OFF']<=-4.8+1e-10 for x in out)
    expected=load('summary.json');assert pos==expected['positive_pairs'] and neg==expected['negative_pairs']
    return {'study':'mixed_model','verified':True,'paired_states':6,'arms':12,'pairs':out,'positive_pairs':pos,
      'negative_pairs':neg,'behavioral_gate_pass':pos>=2 and neg>=2,
      'scope':'Conditional W4 only, one archived prefix; not full-policy welfare, language information, or model-population replication.'}
if __name__=='__main__':print(json.dumps(reproduce(),indent=2))
