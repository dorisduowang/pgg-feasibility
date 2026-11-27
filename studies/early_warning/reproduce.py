#!/usr/bin/env python3
"""Recompute all saved out-of-fold metrics; does not refit prediction models."""
from code.ledger import *
from statistics import mean

def metrics(rows):
    per=[]
    for gid in sorted({r['game_id'] for r in rows}):
        v=[r for r in rows if r['game_id']==gid];cm=dict(tp=0,fp=0,tn=0,fn=0)
        for r in v:
            pred=r['predicted_risk']>=.5
            cm[('tp' if pred else 'fn') if r['actual_risk'] else ('fp' if pred else 'tn')]+=1
        per.append({'game_id':gid,'rows':len(v),'positives':sum(r['actual_risk'] for r in v),
          'brier':mean((r['predicted_risk']-r['actual_risk'])**2 for r in v),
          'log_loss':mean(-(r['actual_risk']*math.log(max(r['predicted_risk'],1e-12))+(1-r['actual_risk'])*math.log(max(1-r['predicted_risk'],1e-12))) for r in v),
          'total_MAE':mean(abs(r['predicted_total_contribution']-r['actual_total_contribution']) for r in v),
          'total_MSE':mean((r['predicted_total_contribution']-r['actual_total_contribution'])**2 for r in v),
          'confusion_at_point5':cm})
    return {'games':len(per),'rows':len(rows),'positive_transitions':sum(r['actual_risk'] for r in rows),
      'equal_game_Brier':mean(x['brier'] for x in per),'equal_game_log_loss':mean(x['log_loss'] for x in per),
      'equal_game_total_MAE':mean(x['total_MAE'] for x in per),'equal_game_total_RMSE':math.sqrt(mean(x['total_MSE'] for x in per)),'per_game':per}

def reproduce():
    d=load('data.json');pred=d['predictions'];features={r['id']:r for r in d['features_and_targets']}
    assert len(features)==72 and len(pred)==720
    specs={'H','HN','HNS','HNS_TEXT','H_LOOKUP'};splits={'game_id','family'}
    keys=set()
    for r in pred:
        key=(r['split'],r['spec'],r['id']);assert key not in keys;keys.add(key)
        f=features[r['id']];assert r['game_id'] not in r['train_game_ids']
        assert r['actual_risk']==f['next_any_contribution_le7']
        near(r['actual_total_contribution'],f['next_total_contribution'])
        assert r['candidate']==f['added_language_activation_possible']
        if r['split']=='family':
            trainfamilies={x['family'] for x in features.values() if x['game_id'] in r['train_game_ids']}
            assert f['family'] not in trainfamilies
    assert keys=={(sp,s,rid) for sp in splits for s in specs for rid in features}
    result={}
    for sp in sorted(splits):
        result[sp]={}
        for scope in ('all_eligible','candidate','candidate_nonterminal'):
            result[sp][scope]={}
            for s in sorted(specs):
                rows=[r for r in pred if r['split']==sp and r['spec']==s and (scope=='all_eligible' or r['candidate']) and (scope!='candidate_nonterminal' or r['predicted_round']<15)]
                result[sp][scope][s]=metrics(rows)
    check_equal(result,load('summary.json')['metrics'])
    return {'study':'early_warning','verified':True,'source_games':6,'transitions':72,
      'candidate_transitions':sum(x['added_language_activation_possible'] for x in features.values()),
      'risk_events':sum(x['next_any_contribution_le7'] for x in features.values()),
      'unpunished_drop_events':sum(x['drop_without_any_le7'] for x in features.values()),
      'metrics':result,'scope':'Saved-prediction reproduction only; exploratory after outcomes; no causal policy value identified.'}
if __name__=='__main__':print(json.dumps(reproduce(),indent=2))
