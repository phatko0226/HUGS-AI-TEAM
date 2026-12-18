"""Contextual return estimates from five independent virtual books.

Each family competes for at most one position. At month boundaries only
completed trades update the shrunk family, setup and regime expectations.
"""
from .router import choose
from .opportunities import FAMILIES,RULES,STATES
from collections import defaultdict

def learn(trades,cut):
    by=defaultdict(list)
    for r in trades:
        if r['exit']>=cut:continue
        rule=r['rule']
        bp=max(-50.,min(200.,r['net']*10000))
        for key in (rule[0],rule,rule+'/'+r['state']):
            by[key].append(bp)
    table={}
    for rule in RULES:
        fam=by[rule[0]]
        prior=sum(fam)/(len(fam)+50)
        own=by[rule]
        base=(sum(own)+40*prior)/(len(own)+40)
        for state in STATES:
            key=rule+'/'+state
            local=by[key]
            pred=(sum(local)+60*base)/(len(local)+60)
            table[key]=dict(bp=pred,n=len(own),local=len(local),family=len(fam))
    return dict(cut=cut,last=max((r['exit'] for r in trades if r['exit']<cut),default=-1),
                table=table)

def route(events,model):
    if not events:return None,'no_setup'
    if not model:return None,'warmup'
    if model['last']>=model['cut'] or model['cut']>min(x['t'] for x in events):
        raise ValueError('future fit')
    if events[0]['state'] in ('shock','missing'):return None,'shock'
    eligible=[]
    for family in FAMILIES:
        x,_=choose(events,family,None)
        if not x or x['impulse']>3 or x['vol']>.06:continue
        estimate=model['table'][x['rule']+'/'+x['state']]
        if estimate['n']<15 or estimate['bp']<=.5:continue
        eligible.append(dict(x,score=estimate['bp']))
    if not eligible:return None,'no_positive_expert'
    ranked=[x for x in eligible if not any(y['sym']==x['sym'] and y['d']!=x['d'] for y in eligible)]
    if not ranked:return None,'conflict'
    return max(ranked,key=lambda x:(x['score'],x['sym'])),'selected'
