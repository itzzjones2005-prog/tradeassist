"""Scan watchlist and print scored setups. Usage: python scan.py [--demo] [SYMBOL ...]"""
import sys
import yaml
from core.analyzer import analyze


def main():
    cfg = yaml.safe_load(open("config.yaml"))
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    symbols = args or cfg["symbols"]
    if "--demo" in sys.argv:
        from core.data import SyntheticData
        feed = SyntheticData()
        print("[demo mode: synthetic data, not real prices]\n")
    else:
        from core.data import MT5Data
        feed = MT5Data()
    try:
        for sym in symbols:
            try:
                r = analyze(feed, sym, cfg)
            except Exception as e:
                print(f"{sym}: error - {e}\n"); continue
            flag = "ALERT" if r["score"] >= cfg["min_score_to_alert"] else "watch"
            print(f"=== {sym}  price {r['price']:.5g}  bias {r['bias']}  score {r['score']}/100  [{flag}]")
            for why in r["reasons"]:
                print(f"   + {why}")
            s = r["setup"]
            if s:
                print(f"   -> {s['side'].upper()}  entry {s['entry']:.5g}  SL {s['sl']:.5g}  TP {s['tp']:.5g}  RR {s['rr']}")
            print()
    finally:
        feed.shutdown()


if __name__ == "__main__":
    main()
