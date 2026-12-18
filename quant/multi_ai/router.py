"""Cost-aware ridge learner with a rule-only safety envelope."""
import numpy as np
from .opportunities import vector, RULES

def eligible(x):
    family=x['rule'][0]
    d=x['d']
    if x['state'] in ('shock','missing') or x['impulse']>3 or x['vol']>.06:return False
    aligned=x['state']==('up' if d==1 else 'down')
    if family in 'WQ' or x['rule'] in ('B_pull','K_triangle'):
        return aligned or (x['state']=='range' and d*x['trend']>.10)
    if family=='A' or x['rule'] in ('K_recover','K_failure'):
        return x['state']=='range' or aligned
    return aligned or x['state']=='range'

def fit(labels,cut):
    # A trade is available only after the complete exit hour.
    known=[r for r in labels if r[0]<cut]
    if len(known)<200:return None
    X=np.array([r[1] for r in known])
    y=np.array([r[2] for r in known]).clip(-2,4)
    # Fixed L2 penalty and intercept. No global feature fitting.
    penalty=np.eye(X.shape[1])*120
    penalty[0,0]=1
    coef=np.linalg.solve(X.T@X+penalty,X.T@y)
    return dict(cut=cut,last=max(r[0] for r in known),n=len(known),coef=coef.tolist())

def choose(events,policy,model):
    if not events:return None,'no_setup'
    if policy in ('ai','rules'):
        pool=[x for x in events if eligible(x)]
    else:
        pool=[x for x in events if policy=='all' or x['rule'][0]==policy]
    if not pool:return None,'state_filter'
    if policy=='ai' and not model:return None,'warmup'
    ranked=[]
    for x in pool:
        if policy=='ai':
            score=float(np.dot(vector(x),model['coef']))
            if not np.isfinite(score) or score<=.05:continue
        else:
            score=min(x['reward'],4)+.05*min(x['activity'],3)
        ranked.append(dict(x,score=score))
    if not ranked:return None,'low_edge'
    signs={}
    for x in ranked:signs.setdefault(x['sym'],set()).add(x['d'])
    ranked=[x for x in ranked if len(signs[x['sym']])==1]
    if not ranked:return None,'conflict'
    return max(ranked,key=lambda x:(x['score'],x['sym'],x['rule'])),'selected'
