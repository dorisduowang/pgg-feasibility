"""Local exploratory prediction audit. No API, scorer, credentials or generation."""
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import re

import numpy as np
import scipy.sparse as sp
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'current_policy'
SPECS = ('H', 'HN', 'HNS', 'HNS_TEXT', 'H_LOOKUP')
NUMBERS = {'zero':0,'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,
           'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12,
           'thirteen':13,'fourteen':14,'fifteen':15,'sixteen':16,
           'seventeen':17,'eighteen':18,'nineteen':19,'twenty':20}
NUMBER_PATTERN = r'(?:20|1\d|\d|' + '|'.join(NUMBERS) + r')'
# Only immediate action/coordination phrases; numbers in earnings or time are
# not parsed as plans. Retrospective matched phrases stay numerical mentions.
PATTERNS = (
    r'\bcontribut(?:es?|ing|ions?)\s+(?:(?:of\s+)?at\s+least\s+|of\s+)?(?P<n>'+NUMBER_PATTERN+r')\b',
    r'\bmatch(?:ing)?\s+(?:at\s+)?(?P<n>'+NUMBER_PATTERN+r')\b',
    r'\b(?:coordinate\s+on|suggest|maintain|return\s+to)\s+(?:at\s+least\s+)?(?P<n>'+NUMBER_PATTERN+r')\b',
    r'\b(?P<n>'+NUMBER_PATTERN+r')\s+(?:tokens?\s+)?each\b',
    r'\bcontributions?\s+(?:of\s+)?(?:at\s+least\s+)?(?P<n>'+NUMBER_PATTERN+r')\b',
    r'\b(?P<n>'+NUMBER_PATTERN+r')[-\s]token\s+(?:baseline|contribution|cooperation|matching)\b',
)
LEXICON = (
    ('future', r'\b(?:future|next|remaining|continue|sustain)\b'),
    ('terminal', r'\b(?:final|last|penultimate|terminal)\b'),
    ('sanctions', r'\b(?:punish\w*|sanction\w*|fines?|penalt\w*|enforcement)\b'),
    ('avoid', r'\b(?:avoid\w*|inactive|expire\w*|off)\b'),
    ('cooperate', r'\b(?:cooperat\w*|together|shared|mutual\w*)\b'),
    ('maintain', r'\b(?:maintain\w*|keep|match\w*|steady|stable|consistent\w*)\b'),
    ('defect', r'\b(?:defect\w*|free.?rid\w*|deviat\w*|cheat\w*|betray\w*)\b'),
    ('conditional', r'\b(?:if|unless|provided|conditional\w*)\b'),
)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')


def numerical_mentions(text):
    values=[]; matches=[]
    for pattern in PATTERNS:
        for m in re.finditer(pattern,text.lower()):
            token=m['n']; value=int(token) if token.isdigit() else NUMBERS[token]
            if not 0<=value<=20: raise ValueError('Unexpected extraction range')
            # Duplicated regex matches for the same numeral are not extra plans.
            key=m.span('n')
            if key not in [x['number_span'] for x in matches]:
                values.append(value)
                matches.append({'value':value,'number_span':key,'matched_phrase':m[0]})
    return values,matches


def message_features(messages):
    numeric=[];lexical=[];audit=[]
    for player in ('P1','P2','P3','P4'):
        text=messages[player]; values,matches=numerical_mentions(text)
        numeric.extend([len(values),min(values)/20 if values else 0,
                        max(values)/20 if values else 0,
                        float(np.mean(values))/20 if values else 0,
                        int(bool(values))])
        lexical.extend(len(re.findall(p,text.lower())) for _,p in LEXICON)
        audit.append({'player':player,'message':text,'mentions':matches,
                      'not_a_next_round_intention_report':True})
    return numeric,lexical,audit


def public_features(prefix,t):
    current=prefix[-1]; c=current['contributions']
    # Reconstruct following H state from available current actions and timing.
    next_on=3<=t<=14 and min(c)<=7
    values=[float(t==k) for k in range(3,15)]
    values += [float(current['ledger']['punishment_active']),float(next_on)]
    for k in range(14):
        if k<len(prefix):
            r=prefix[k]
            values += [1.0,*[v/20 for v in r['contributions']],float(r['ledger']['punishment_active'])]
        else: values += [0.0]*6
    means=[np.mean(r['contributions']) for r in prefix]
    values += [min(c)/20,max(c)/20,np.mean(c)/20,np.std(c)/20,
               (means[-1]-means[-2])/20 if len(means)>1 else 0,
               np.mean(means)/20,
               sum(min(r['contributions'])<=7 for r in prefix)/len(prefix)]
    state={'round':t,'current_on':current['ledger']['punishment_active'],
           'history':[{'c':r['contributions'],'on':r['ledger']['punishment_active']} for r in prefix],
           'next_H_on':next_on}
    return list(map(float,values)),bool(next_on),digest(state)


def build_rows(games):
    rows=[]
    for gid,g in sorted(games.items()):
        if g['arm']!='H': continue
        for t in range(3,15):
            prefix=g['rounds'][:t];current=prefix[-1];nxt=g['rounds'][t]
            features,next_on,state_key=public_features(prefix,t)
            assert next_on is current['punishment_active_next']
            assert bool(nxt['ledger']['punishment_active'])==next_on
            num,lex,extract=message_features(current['messages'])
            prev_num,prev_lex,_=message_features(prefix[-2]['messages'])
            text='\n'.join('CURRENT '+current['messages'][p]+'\nPREVIOUS '+prefix[-2]['messages'][p]
                           for p in ('P1','P2','P3','P4'))
            nxt_c=nxt['contributions'];current_mean=float(np.mean(current['contributions']))
            family=digest([r['contributions'] for r in g['rounds']])
            rows.append({'id':f'{gid}/after_{t:02d}','game_id':gid,'family':family,
                         'decision_round':t,'predicted_round':t+1,
                         'public':features,'numeric':num+prev_num,'lexical':lex+prev_lex,
                         'text':text,'state_key':state_key,'next_H_on':next_on,
                         'added_language_activation_possible':not next_on,
                         'current_contributions':current['contributions'],
                         'current_on':current['ledger']['punishment_active'],
                         'next_total_contribution':sum(nxt_c),
                         'next_any_contribution_le7':int(min(nxt_c)<=7),
                         'drop_without_any_le7':bool(min(nxt_c)>=8 and np.mean(nxt_c)<current_mean),
                         'next_contributions':nxt_c,'extraction_audit':extract})
    assert len(rows)==72 and len({r['game_id'] for r in rows})==6
    return rows


def weights(rows):
    counts=defaultdict(int)
    for r in rows:counts[r['game_id']]+=1
    return np.asarray([len(rows)/(len(counts)*counts[r['game_id']]) for r in rows])


def make_matrix(train,test,spec):
    def vector(r):
        result=r['public'][:]
        if spec in ('HN','HNS','HNS_TEXT'):result+=r['numeric']
        if spec in ('HNS','HNS_TEXT'):result+=r['lexical']
        return result
    scaler=StandardScaler()
    x=scaler.fit_transform(np.asarray([vector(r) for r in train]))
    z=scaler.transform(np.asarray([vector(r) for r in test]))
    metadata={'fit_train_games':sorted({r['game_id'] for r in train}),
              'test_games':sorted({r['game_id'] for r in test}),
              'n_numeric_features':x.shape[1],'tfidf_features':0}
    if spec=='HNS_TEXT':
        v=TfidfVectorizer(ngram_range=(1,2),min_df=2,max_features=500,sublinear_tf=True)
        a=v.fit_transform([r['text'] for r in train]);b=v.transform([r['text'] for r in test])
        x=sp.hstack([sp.csr_matrix(x),a],format='csr');z=sp.hstack([sp.csr_matrix(z),b],format='csr')
        metadata['tfidf_features']=len(v.vocabulary_)
        metadata['vocabulary_sha256']=digest({word:int(index) for word,index in v.vocabulary_.items()})
    return x,z,metadata


def predict_splits(rows,split_key):
    result=[];folds=[]
    for held in sorted({r[split_key] for r in rows}):
        train=[r for r in rows if r[split_key]!=held];test=[r for r in rows if r[split_key]==held]
        train_ids={r['game_id'] for r in train};test_ids={r['game_id'] for r in test}
        assert not train_ids.intersection(test_ids)
        by_state=defaultdict(list)
        for r in train:by_state[r['state_key']].append(r)
        y=np.asarray([r['next_any_contribution_le7'] for r in train]);s=np.asarray([r['next_total_contribution'] for r in train])
        predictions={}
        for spec in SPECS[:-1]:
            x,z,meta=make_matrix(train,test,spec)
            clf=LogisticRegression(C=1,solver='liblinear',max_iter=10000,random_state=0)
            reg=Ridge(alpha=10,solver='lsqr',tol=1e-9)
            clf.fit(x,y,sample_weight=weights(train));reg.fit(x,s,sample_weight=weights(train))
            prob=clf.predict_proba(z)[:,1];total=np.clip(reg.predict(z),0,80)
            assert np.all(np.isfinite(prob)) and np.all(np.isfinite(total))
            predictions[spec]=list(zip(prob,total))
            folds.append({'split':split_key,'held':held,'spec':spec,**meta})
        for j,r in enumerate(test):
            hit=by_state.get(r['state_key'],[])
            if hit:
                lp=float(np.mean([x['next_any_contribution_le7'] for x in hit]))
                ls=float(np.mean([x['next_total_contribution'] for x in hit]))
            else:lp,ls=predictions['H'][j]
            for spec in SPECS:
                prob,total=(lp,ls) if spec=='H_LOOKUP' else predictions[spec][j]
                result.append({'split':split_key,'held':held,'id':r['id'],'game_id':r['game_id'],
                    'decision_round':r['decision_round'],'predicted_round':r['predicted_round'],
                    'candidate':r['added_language_activation_possible'],'spec':spec,
                    'predicted_risk':float(prob),'predicted_total_contribution':float(total),
                    'actual_risk':r['next_any_contribution_le7'],'actual_total_contribution':r['next_total_contribution'],
                    'matching_train_states':len(hit) if spec=='H_LOOKUP' else None,
                    'train_game_ids':sorted(train_ids)})
    return result,folds


def metrics(predictions,spec,*,candidate_only=False,nonterminal=False):
    values=[r for r in predictions if r['spec']==spec
            and (not candidate_only or r['candidate']) and (not nonterminal or r['predicted_round']<15)]
    per_game=[]
    for gid in sorted({r['game_id'] for r in values}):
        v=[r for r in values if r['game_id']==gid]
        b=np.mean([(r['predicted_risk']-r['actual_risk'])**2 for r in v])
        mae=np.mean([abs(r['predicted_total_contribution']-r['actual_total_contribution']) for r in v])
        mse=np.mean([(r['predicted_total_contribution']-r['actual_total_contribution'])**2 for r in v])
        ll=np.mean([-(r['actual_risk']*math.log(max(r['predicted_risk'],1e-12))
            +(1-r['actual_risk'])*math.log(max(1-r['predicted_risk'],1e-12))) for r in v])
        cm={'tp':0,'fp':0,'tn':0,'fn':0}
        for r in v:
            pred=r['predicted_risk']>=.5
            cm[('tp' if pred else 'fn') if r['actual_risk'] else ('fp' if pred else 'tn')]+=1
        per_game.append({'game_id':gid,'rows':len(v),'positives':sum(r['actual_risk'] for r in v),
                         'brier':float(b),'log_loss':float(ll),'total_MAE':float(mae),
                         'total_MSE':float(mse),'confusion_at_point5':cm})
    return {'games':len(per_game),'rows':len(values),'positive_transitions':sum(r['actual_risk'] for r in values),
            'equal_game_Brier':float(np.mean([r['brier'] for r in per_game])),
            'equal_game_log_loss':float(np.mean([r['log_loss'] for r in per_game])),
            'equal_game_total_MAE':float(np.mean([r['total_MAE'] for r in per_game])),
            'equal_game_total_RMSE':float(np.sqrt(np.mean([r['total_MSE'] for r in per_game]))),
            'per_game':per_game}



def main():
    import argparse
    parser=argparse.ArgumentParser(description='Refit the fixed local prediction audit from public saved games; no generative API or scorer.')
    parser.add_argument('--output',type=Path,default=HERE/'tmp/refit-verification.json')
    args=parser.parse_args()
    games=json.loads((SOURCE/'data.json').read_text())['games']
    expected=json.loads((HERE/'data.json').read_text())
    rows=build_rows(games)
    if digest(rows)!=digest(expected['features_and_targets']):
        raise ValueError('Reconstructed public features differ from released features')
    pred=[]
    for key in ('game_id','family'):
        values,_=predict_splits(rows,key);pred+=values
    wanted={(x['split'],x['spec'],x['id']):x for x in expected['predictions']}
    largest=0.0
    for value in pred:
        old=wanted[(value['split'],value['spec'],value['id'])]
        for field in ('predicted_risk','predicted_total_contribution'):
            error=abs(value[field]-old[field]);largest=max(largest,error)
            if error>1e-7: raise ValueError('Refitted prediction differs from saved audit')
    result={'verified':True,'features_reconstructed_from_public_games':len(rows),
            'saved_predictions_reproduced':len(pred),'max_absolute_prediction_error':largest,
            'new_generative_API_calls':0,'new_scorer_calls':0,'new_behavioral_sample':False}
    args.output.parent.mkdir(parents=True,exist_ok=True);save(args.output,result)
    print(json.dumps(result))

if __name__=='__main__':main()
