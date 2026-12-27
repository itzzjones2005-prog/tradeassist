"""Hybrid confluence: HTF SMC bias + LTF SMC zones + indicator confirmation -> scored setup."""
import numpy as np
from . import indicators as ind
from . import smc


def analyze(feed, symbol, cfg):
    icfg = cfg["indicators"]
    L = cfg["swing_length"]
    htf = feed.candles(symbol, cfg["bias_timeframe"], cfg["bars"])
    ltf = feed.candles(symbol, cfg["entry_timeframe"], cfg["bars"])

    htf_st = smc.market_structure(htf, L)
    ltf_st = smc.market_structure(ltf, L)
    price = float(ltf["close"].iloc[-1])
    atr = float(ind.atr(ltf, icfg["atr_period"]).iloc[-1])
    ema_f = float(ind.ema(htf["close"], icfg["ema_fast"]).iloc[-1])
    ema_s = float(ind.ema(htf["close"], icfg["ema_slow"]).iloc[-1])
    rsi = float(ind.rsi(ltf["close"], icfg["rsi_period"]).iloc[-1])
    _, _, hist = ind.macd(ltf["close"])
    fvgs = smc.fair_value_gaps(ltf)
    obs = smc.order_blocks(ltf, ltf_st)
    liq = smc.liquidity(ltf, L, atr_val=atr)
    pd_pos = smc.premium_discount(price, htf_st)

    bias = htf_st.trend
    side = "buy" if bias == "bullish" else "sell" if bias == "bearish" else None
    score, reasons = 0, []

    if side:
        score += 25; reasons.append(f"HTF structure {bias} ({htf_st.last_event})")
        if (side == "buy" and ema_f > ema_s) or (side == "sell" and ema_f < ema_s):
            score += 15; reasons.append("HTF EMA trend agrees")
        if ltf_st.trend == bias:
            score += 15; reasons.append(f"LTF aligned ({ltf_st.last_event})")
        if pd_pos is not None and ((side == "buy" and pd_pos < 0.5) or (side == "sell" and pd_pos > 0.5)):
            score += 15; reasons.append(f"Price in {'discount' if side == 'buy' else 'premium'} ({pd_pos:.0%})")
        want = "bullish" if side == "buy" else "bearish"
        zones = [z for z in fvgs + obs if z["type"] == want]
        near = [z for z in zones if z["bottom"] - atr <= price <= z["top"] + atr]
        if near:
            score += 15; reasons.append(f"Price at {len(near)} {want} FVG/OB zone(s)")
        if (side == "buy" and 35 <= rsi <= 60) or (side == "sell" and 40 <= rsi <= 65):
            score += 8; reasons.append(f"RSI {rsi:.0f}: room to run, not stretched")
        if (side == "buy" and hist.iloc[-1] > hist.iloc[-2]) or (side == "sell" and hist.iloc[-1] < hist.iloc[-2]):
            score += 7; reasons.append("MACD momentum turning in direction")

    setup = None
    if side:
        buf = cfg["risk"]["sl_atr_buffer"] * atr
        if side == "buy":
            sl = min(ltf["low"].iloc[-20:].min(), price - atr) - buf
            targets = [x for x in liq["equal_highs"] + [htf_st.swing_high] if x > price]
            tp = min(targets) if targets else price + 2 * (price - sl)
        else:
            sl = max(ltf["high"].iloc[-20:].max(), price + atr) + buf
            targets = [x for x in liq["equal_lows"] + [htf_st.swing_low] if x < price]
            tp = max(targets) if targets else price - 2 * (sl - price)
        rr = abs(tp - price) / abs(price - sl) if price != sl else 0
        if rr < cfg["risk"]["min_rr"]:
            tp = price + np.sign(tp - price) * cfg["risk"]["min_rr"] * abs(price - sl)
            reasons.append(f"Liquidity target gave RR {rr:.1f}; TP extended to min RR")
            rr = cfg["risk"]["min_rr"]
        setup = {"side": side, "entry": price, "sl": float(sl), "tp": float(tp), "rr": round(rr, 2)}

    return {"symbol": symbol, "price": price, "score": min(score, 100), "bias": bias,
            "reasons": reasons, "setup": setup, "rsi": round(rsi, 1), "atr": atr,
            "fvgs": fvgs[-3:], "order_blocks": obs, "liquidity": liq}
