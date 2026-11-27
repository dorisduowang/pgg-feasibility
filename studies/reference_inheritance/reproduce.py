#!/usr/bin/env python3
"""Audit saved branches and reproduce the reference-inheritance estimand."""
from code.ledger import *
from statistics import mean

def reproduce():
    d=load('data.json');cps=d['checkpoints'];nodes=d['nodes'];assert len(cps)==8 and len(nodes)==32
    tau=d['threshold'];values={};terminal_count=0
    for gid,cp in sorted(cps.items()):
        w13=audit_round(cp['round13']);p=exact(cp['p14']);assert p in (exact(.1),exact(.9),1)
        assert cp['warning13']==(max(cp['scores13'])>tau)
        producer_values={}
        for donor in ('L','Y'):
            subset=[n for n in nodes.values() if n['group_id']==gid and n['reference_donor']==donor]
            assert len(subset)==2
            v=w13
            for n in subset:
                assert n['candidates'][n['active_reference']]==cps[gid.rsplit('_',1)[0]+'_'+donor]['round13']['messages']
                r14=n['round14'];on=r14['ledger']['punishment_active'];weight=p if on else 1-p
                assert weight>0
                w14=audit_round(r14);hw=min(r14['contributions'])<=7
                warning=max(n['scores14'])>tau
                assert hw==n['history_warning14'] and warning==n['warning14']
                q=exact(n['q15']);assert q==(1 if hw else exact(.9) if warning else exact(.1))
                b=n['branches15'];assert set(b)==({'ON'} if q==1 else {'ON','OFF'})
                w15=Fraction(0)
                for label,r in b.items():
                    assert r['ledger']['punishment_active']==(label=='ON')
                    w15+=(q if label=='ON' else 1-q)*audit_round(r);terminal_count+=1
                v+=weight*(w14+w15)
            producer_values[donor]=float(v)
        values[gid]={'group_id':gid,'block_id':gid.split('_')[1],'recipient_role':gid.rsplit('_',1)[1],
                     'p14':float(p),'V_reference_L':producer_values['L'],'V_reference_Y':producer_values['Y'],
                     'delta_reference_L_minus_Y':producer_values['L']-producer_values['Y']}
    blocks=[]
    for bid in sorted({x['block_id'] for x in values.values()}):
        rr=[x for x in values.values() if x['block_id']==bid];assert len(rr)==2
        dm={x['recipient_role']:x['delta_reference_L_minus_Y'] for x in rr}
        blocks.append({'block_id':bid,'primary_delta':mean(dm.values()),'recipient_deltas':dm,'role_by_reference_interaction':dm['L']-dm['Y']})
    mu=mean(x['primary_delta'] for x in blocks)
    out={'study':'reference_inheritance','verified':True,'independent_blocks':4,'producer_checkpoints':8,
      'round14_branches':32,'terminal_branches_audited':terminal_count,'primary_mean_delta_ref':mu,
      'secondary_mean_policy_by_reference_interaction':mean(x['role_by_reference_interaction'] for x in blocks),
      'blocks':blocks,'recipients':list(values.values()),
      'leave_one_block_out':[{'omitted_block_id':b['block_id'],'mean':mean(z['primary_delta'] for z in blocks if z!=b)} for b in blocks]}
    near(mu,load('summary.json')['primary_mean_delta_ref'])
    return out
if __name__=='__main__':print(json.dumps(reproduce(),indent=2))
