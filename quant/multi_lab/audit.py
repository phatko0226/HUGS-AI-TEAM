"""Reconcile forward decisions with delayed replays, including rejected signals."""
import json,hashlib
from .study import OUT,ROOT,VALID,FINAL,END,H,dataset,candidates,month,wallet,pick,write
from .observe import MODES,settle

def audit():
    a=(OUT/'compare.json').read_bytes()
    assert a==(OUT/'repeat.json').read_bytes()
    output=json.loads(a)
    data=dataset()
    book=candidates(data)
    models={int(k):v for k,v in json.loads((ROOT/'v2.json').read_text())['experts'].items()}
    checked=0
    for period,start,end in [('early',VALID,FINAL),('recent',FINAL,END)]:
        for plan in MODES:
            ledger=dict(wallet=wallet(),opens=[],rows=[],pending=None)
            for t in range(start,end,4*H):
                w=ledger['wallet']
                if not w['locked'] and not w['pos']:
                    ledger['pending']=pick(t,book[t][1],models[month(t)],ledger['rows'],'' if plan=='base' else plan)
                settle(ledger,data,t,t+4*H,plan)
            expected=output['trades'][period+'/'+plan+'/delay']
            settled=[r for r in expected if r['exit']<end-H]
            assert settled==[r for r in ledger['rows'] if r['exit']<end-H]
            checked+=len(settled)
    print('forward reconciled',checked)
    write(OUT/'audit.json',dict(reconciled=checked,sha256=hashlib.sha256(a).hexdigest(),
          cases=len(output['summary'])))

if __name__=='__main__':audit()
