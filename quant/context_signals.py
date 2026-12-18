"""Closed-bar multiframe research rules. No account access."""
from math import sqrt
from statistics import median
from setups import Signal, STEP, detect
MIN=60000
REFS={
 "reaction":("Y1pC1ft8uf4:1922","A7YcQvgkVZc:578","CJIHj9KGSSk:538"),
 "band":("k_eba9NUM4I:454","k_eba9NUM4I:540","k_eba9NUM4I:724","l5jhFQN0y7A:557"),
 "opening":("RdkmKqMpKuM:237","RdkmKqMpKuM:310","RdkmKqMpKuM:446"),
 "quarter":("dzF9cCAW1OE:244","dzF9cCAW1OE:294","dzF9cCAW1OE:344"),
}
PAIR={"reaction","scalp","wick","band","opening","quarter"}

def session(t):
    # Research windows only for Nov-Dec 2026 (standard time).
    minute=t//MIN%1440
    return any(start<=minute<start+120 for start in (0,480,870))

def bands(xs,k):
    m=sum(xs)/len(xs)
    sd=sqrt(sum((v-m)**2 for v in xs)/len(xs))
    return m-k*sd,m+k*sd

def regime(hours):
    # All inputs are closed. Trend requires slope and agreement with prior 20H mean.
    last=hours[-1].c
    ma=sum(b.c for b in hours[-21:-1])/20
    prior=sum(b.c for b in hours[-26:-6])/20
    avg=sum(b.h-b.l for b in hours[-21:-1])/20
    if avg<=0:return "unknown"
    if abs(last-ma)>3*avg:return "extended"
    if ma-prior>.25*avg and last>ma:return "up"
    if prior-ma>.25*avg and last<ma:return "down"
    return "range"

def eligible(name,d,state):
    if state=="unknown":return False
    trend=state==("up" if d>0 else "down")
    if name in ("flip","scalp","band"):return trend
    if name in ("abc","triangle","opening","reaction"):return state=="range" or trend
    return state in ("range","extended")

def minute_rules(m,f):
    # m=last 22 one-minute bars, f=last 50+ five-minute bars. Use no forming bars.
    x=m[-1]
    t=x.t+MIN
    if f[-1].t+5*MIN!=t//(5*MIN)*(5*MIN):return []
    if x.v<=0 or x.h<=x.l:return []
    vol=median(z.v for z in m[-21:-1])
    if not vol:return []
    spread=x.h-x.l
    body=abs(x.c-x.o)
    base=f[-13:-1] if t%(5*MIN)==0 else f[-12:]
    low=min(z.l for z in base)
    high=max(z.h for z in base)
    ma=sum(z.c for z in m[-21:-1])/20
    before=sum(z.c for z in m[-22:-2])/20
    out=[]
    for d in (1,-1):
        edge=x.l if d==1 else x.h
        level=low if d==1 else high
        tail=min(x.c,x.o)-x.l if d==1 else x.h-max(x.c,x.o)
        if d*(edge-level)<=0<d*(x.c-level) and x.v>=1.5*vol and (
                tail>=.45*spread or body<=.15*spread):
            out.append(Signal("reaction",d,t,edge,x.c+2*(x.c-edge),level))
        # Swing range proxy from previous 20 bars to new extreme; 25% of move, not equity.
        if d*(ma-before)>=0 or d*(x.c-x.o)<=0 or tail<.25*spread:continue
        if d*(edge-ma)>=0:continue
        prev=m[-21:-1]
        if (edge>=min(z.l for z in prev) if d==1 else edge<=max(z.h for z in prev)):continue
        origin=max(z.h for z in prev) if d==1 else min(z.l for z in prev)
        tp=edge+.25*(origin-edge)
        if d*(tp-x.c)>0 and abs(edge-ma)>sum(z.h-z.l for z in prev)/20*2:
            out.append(Signal("quarter",d,t,edge,tp,ma))
    return out

def kim_five(f):
    x=f[-1]
    if x.h<=x.l or x.v<=0:return []
    t=x.t+5*MIN
    b20=bands([z.c for z in f[-20:]],2)
    b4=bands([z.o for z in f[-4:]],4)
    out=[]
    for i,d in enumerate((1,-1)):
        edge=x.l if d==1 else x.h
        tail=min(x.c,x.o)-x.l if d==1 else x.h-max(x.c,x.o)
        if tail<.4*(x.h-x.l):continue
        if (d*(x.c-f[-21].c)>0 and d*(edge-b4[i])<=0 and
                d*(x.c-b4[i])>0 and d*(x.c-x.o)>0):
            out.append(Signal("band",d,t,edge,x.c+2*(x.c-edge),b4[i]))
        prev=f[-14:-3]
        level=min(z.l for z in prev) if d==1 else max(z.h for z in prev)
        if ((tail>=2*abs(x.c-x.o) or abs(x.c-x.o)<=.1*(x.h-x.l)) and session(t) and abs(edge-level)<=.0015*level and d*(x.c-level)>0
                and (d*(edge-b4[i])<=0 or d*(edge-b20[i])<=0)):
            stop=min(edge,level) if d==1 else max(edge,level)
            out.append(Signal("opening",d,t,stop,x.c+5*(x.c-stop),level))
    return out

def decide(m,f,q,h):
    t=m[-1].t+MIN
    if len(m)<22 or min(map(len,(f,q,h)))<80:return []
    for seq,step in ((m,MIN),(f,5*MIN),(q,15*MIN),(h,60*MIN)):
        if seq[-1].t+step!=t//step*step:return []
    out=minute_rules(m,f)
    if t%(5*MIN)==0:out.extend(detect(f,"5m")+kim_five(f))
    if t%(15*MIN)==0:out.extend(s for s in detect(q,"15m") if s.name!="flip")
    if t%(60*MIN)==0:out.extend(detect(h,"1H"))
    return out

def quality(s,m,f,state,entry):
    risk=abs(entry-s.stop)/entry
    reward=abs(s.target-entry)/entry
    guard=(eligible(s.name,s.side,state) and risk<=.02 and reward>=.0035 and reward>=.5*risk)
    # Selective variant: minute rejection requires a closed 5m setup nearby.
    # Signals on the same market and opposite direction are vetoed.
    body=m[-1].c-m[-1].o
    tail=(min(m[-1].o,m[-1].c)-m[-1].l if s.side==1 else m[-1].h-max(m[-1].o,m[-1].c))
    confirm=(s.side*body>0 or tail>.45*(m[-1].h-m[-1].l)) and m[-1].v>=median(b.v for b in m[:-1])
    aligned=(s.side*(f[-1].c-f[-4].c)>0)
    if s.name in ("quarter","reaction"):
        aligned=aligned and abs(f[-1].c-s.level)<.003*f[-1].c
    selective=guard and reward>=.007 and (
        (s.name in ("scalp","band","opening","flip") and confirm)
        or (s.name in ("abc","triangle") and confirm)
        or (s.name in ("quarter","reaction","wick") and aligned and confirm))
    return guard,selective

def joint(s,m,f,state,entry):
    """Kim on 5m, Bul volume and rejection on 1m. No unconditional averaging."""
    if s.name not in ("band","opening") or not eligible(s.name,s.side,state):return False
    if abs(s.target/entry-1)<.0035:return False
    v=median(b.v for b in m[-21:-1])
    for b in m[-5:]:
        wick=min(b.o,b.c)-b.l if s.side==1 else b.h-max(b.o,b.c)
        if (v>0 and b.v>=1.5*v and b.h>b.l and wick>=.4*(b.h-b.l)
                and (b.l==f[-1].l if s.side==1 else b.h==f[-1].h)
                and s.side*(m[-1].c-b.o)>0):
            return True
    return False
