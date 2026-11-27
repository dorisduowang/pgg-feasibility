"""Independent exact-tenths payoff audit; no model/scorer/network dependencies."""
from fractions import Fraction
import json, math
from pathlib import Path

def load(name):
    return json.loads((Path(__file__).resolve().parents[1]/name).read_text())

def exact(x): return Fraction(str(x))
def near(a,b,tol=1e-8):
    if abs(float(a)-float(b))>tol: raise AssertionError((a,b))
def check_equal(a,b):
    if isinstance(a,dict):
        assert set(a)==set(b),(set(a),set(b))
        for k in a:check_equal(a[k],b[k])
    elif isinstance(a,list):
        assert len(a)==len(b)
        for x,y in zip(a,b):check_equal(x,y)
    elif isinstance(a,(int,float)) and not isinstance(a,bool):near(a,b)
    else:assert a==b,(a,b)

def settle(c,on):
    assert isinstance(c,list) and len(c)==4
    assert all(type(x) is int and 0<=x<=20 for x in c)
    assert type(on) is bool
    q=[max(0,10-x)//3 if on else 0 for x in c]
    sender=[sum(q)-x for x in q];fines=[9*x for x in q]
    base10=[200-10*x+4*sum(c) for x in c]
    net10=[b-10*s-10*f for b,s,f in zip(base10,sender,fines)]
    return {'contributions':c,'punishment_active':on,'total_contribution':sum(c),
      'sanction_levels':q,'sender_costs':sender,'recipient_fines':fines,
      'base_payoffs':[x/10 for x in base10],'net_payoffs':[x/10 for x in net10],
      'group_enforcement_cost':sum(sender)+sum(fines),'group_net_payoff':sum(net10)/10}

def audit_round(r):
    c=r['contributions'];on=r['ledger']['punishment_active']
    expected=settle(c,on)
    check_equal(expected,r['ledger'])
    if 'punishment_active' in r:assert r['punishment_active']==on
    assert set(r['messages'])=={'P1','P2','P3','P4'}
    assert all(isinstance(s,str) for s in r['messages'].values())
    return exact(expected['group_net_payoff'])
