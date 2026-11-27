#!/usr/bin/env python3
"""Reproduce the completed randomized full-policy pilot from public data only."""
from code.ledger import *
from itertools import product
from statistics import mean,stdev

def reproduce():
    d=load('data.json');games=d['games'];assert len(games)==12
    results=[];byblock={}
    for gid,g in sorted(games.items()):
        assert g['game_id']==gid and len(g['rounds'])==15
        checks={x['round']:x for x in g['policy_checks']};assert len(checks)==15
        cum=[Fraction(0)]*4;total=Fraction(0);cost=0;active=0;contrib=0;prev=False;extras=[]
        for t,r in enumerate(g['rounds'],1):
            assert r['round']==t and r['ledger']['punishment_active']==prev
            total+=audit_round(r);cost+=r['ledger']['group_enforcement_cost']
            active+=int(prev);contrib+=sum(r['contributions'])
            cum=[a+exact(b) for a,b in zip(cum,r['ledger']['net_payoffs'])]
            check_equal([float(x) for x in cum],r['cumulative_net_earnings'])
            e=checks[t];eligible=3<=t<=14;hw=min(r['contributions'])<=7
            assert e['eligible']==eligible and e['history_warning']==hw
            scores=e.get('message_scores')
            if scores is not None:
                near(max(scores),e['language_score'])
                assert e['language_warning']==(max(scores)>d['threshold'])
            nxt=eligible and (hw or (g['arm']=='HL' and e['language_warning'] is True))
            assert e['next_active']==nxt and r['punishment_active_next']==nxt
            if eligible and not hw and g['arm']=='HL' and e['language_warning'] is True:extras.append(t)
            prev=nxt
        near(total,g['group_cumulative_net_payoff']);check_equal([float(x) for x in cum],g['individual_cumulative_net_payoffs'])
        row={'game_id':gid,'block_id':g['block_id'],'arm':g['arm'],'group_net_15':float(total),
             'total_contribution':contrib,'mean_contribution_per_player_round':contrib/60,
             'actual_total_deduction':cost,'active_count':active,'extra_language_activation_origins':extras}
        results.append(row);byblock.setdefault(g['block_id'],{})[g['arm']]=row
    assert len(byblock)==6 and all(set(v)=={'H','HL'} for v in byblock.values())
    diffs=[byblock[b]['HL']['group_net_15']-byblock[b]['H']['group_net_15'] for b in sorted(byblock)]
    mu=mean(diffs);se=stdev(diffs)/math.sqrt(6);critical=2.570581835636314
    vals={a:mean([g['group_net_15'] for g in results if g['arm']==a]) for a in ('H','HL')}
    p=sum(abs(sum(s*x for s,x in zip(sign,diffs))/6)>=abs(mu)-1e-10 for sign in product((-1,1),repeat=6))/64
    out={'study':'current_policy','verified':True,'independent_units':6,'fresh_games':12,
         'mean_net_H':vals['H'],'mean_net_HL':vals['HL'],'mean_HL_minus_H':mu,
         'percent_difference_relative_to_H':100*mu/vals['H'],
         'block_differences':[{'block_id':b,'HL_minus_H':byblock[b]['HL']['group_net_15']-byblock[b]['H']['group_net_15']} for b in sorted(byblock)],
         'exploratory_t95':[mu-critical*se,mu+critical*se],
         'appendix_sharp_null_sign_randomization_p':p,
         'contribution_mean':{a:sum(g['total_contribution'] for g in results if g['arm']==a)/360 for a in ('H','HL')},
         'active_rounds_total':{a:sum(g['active_count'] for g in results if g['arm']==a) for a in ('H','HL')},
         'total_actual_deductions':sum(g['actual_total_deduction'] for g in results),'groups':results}
    near(out['mean_HL_minus_H'],load('summary.json')['mean_difference_HL_minus_H'])
    return out
if __name__=='__main__':print(json.dumps(reproduce(),indent=2))
