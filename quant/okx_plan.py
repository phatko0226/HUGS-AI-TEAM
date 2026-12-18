"""Fail-closed OKX order preview. No private HTTP, signing, API keys or live order submission."""
from decimal import Decimal as D, ROUND_FLOOR, ROUND_CEILING
from universe import instrument
from portfolio import day
from context_signals import MIN

def dec(x):
    n=D(str(x))
    if not n.is_finite() or n<=0:raise ValueError("invalid positive amount")
    return n

def multiple(x,step,mode=ROUND_FLOOR):
    return (x/step).to_integral_value(rounding=mode)*step

def preview(symbol,signal,market,account,now,price):
    inst=instrument(symbol)
    if (market["instId"]!=inst or market["settleCcy"]!="USDT" or market["ctType"]!="linear"
            or market["state"]!="live" or market["ctValCcy"]!=symbol or market["ctMult"]!="1"):
        raise ValueError("wrong contract")
    if (account["mode"]!="net_mode" or account["margin"]!="isolated"
            or account["positions"] or account["orders"] or account["locked"]
            or not 3<=dec(account["leverage"])<=5):
        raise ValueError("exposure, leverage or account mode")
    if not (day(now)==account["start_day"] and 0<=now-account["asof"]<=5000 and
            0<=now-signal.end<MIN and signal.side in (-1,1)):
        raise ValueError("stale state")
    opening=dec(account["opening_usdt"])
    equity=dec(account["equity_usdt"])
    cash=min(equity,dec(account["free_usdt"]))
    budget=min(equity*D(".0025"),equity-opening*D(".99"))
    if budget<=0:raise ValueError("daily loss limit")
    tick,lot,ct=map(dec,(market["tickSz"],market["lotSz"],market["ctVal"]))
    d=signal.side
    mode=ROUND_FLOOR if d==1 else ROUND_CEILING
    entry,stop,tp=[multiple(dec(x),tick,mode) for x in (price,signal.stop,signal.target)]
    if not (d*(entry-stop)>0 and d*(tp-entry)>0 and stop>0 and tp>0):
        raise ValueError("invalid bracket")
    # Allow a 30bp cost/gap reserve. No guarantee of execution or a capped loss.
    notional=min(cash*D(".95"),equity*D(".25"),budget/(abs(entry-stop)/entry+D(".003")))
    qty=multiple(min(notional/(ct*entry),dec(market["maxLmtSz"])),lot)
    if qty<dec(market["minSz"]):raise ValueError("below min size")
    return dict(instId=inst,tdMode="isolated",posSide="net",side="buy" if d==1 else "sell",
                ordType="fok",sz=str(qty),px=str(entry),attachAlgoOrds=[dict(
                    tpTriggerPx=str(tp),tpOrdPx="-1",slTriggerPx=str(stop),slOrdPx="-1",
                    slTriggerPxType="last",tpTriggerPxType="last")])
