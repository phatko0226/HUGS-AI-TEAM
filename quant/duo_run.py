"""Reproduce the study in an isolated checkout with the prior price caches."""
import subprocess,sys,csv
from duo_data import OUT,COINS,window,utc,MIN,TEST
from duo_replay import RWA,EQUITY
from duo_final import evaluate_set,START,DEV,END,stats,load

def robustness():
    data=load(OUT.parent/'trend_full')
    with (OUT/'exclusions.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['sample','excluded','method','count','net_pct','exit_dd_pct','stress_pct'])
        for tag,start,end in [('back',utc('2021-06-01'),DEV),('dev',DEV,END)]:
            for s in COINS:
                models=evaluate_set({k:a for k,a in data.items() if k!=s},START,start,end)
                for key,r in models.items():
                    w.writerow([tag,s,key,len(r),*stats(r),stats(r,10,4)[0]])

def command(script,*args):
    subprocess.run([sys.executable,'-B',script+'.py',*args],check=True)

if __name__=='__main__':
    if '--fetch' in sys.argv:
        command('duo_data')
        command('duo_holdout')
        root=OUT/'equity'
        root.mkdir(exist_ok=True)
        for start,end in EQUITY:
            for sym in RWA:window(root,sym,'1m',start-1440*MIN,end,True)
    if '--replay' in sys.argv:
        for stage in ('dev','test','equity'):
            for suffix in ('','_repeat'):
                command('duo_replay',stage,stage+suffix+'.json')
                command('duo_select',stage,'select_'+stage+suffix+'.json')
        for label in ('_v1','_repeat'):
            command('duo_swing',label)
            command('duo_final',label)
    command('duo_audit')
    robustness()
