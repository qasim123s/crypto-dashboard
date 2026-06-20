"""Synthetic candle generators for deterministic tests."""
import math, random

def make(trend=0.0, n=300, start=30000.0, vol=80.0, seed=1, pullback=False):
    random.seed(seed)
    candles, price, t0 = [], start, 1_700_000_000_000
    for i in range(n):
        drift = trend
        # engineer a pullback to support near the end for long setups
        if pullback and n-25 < i < n-5:
            drift = -abs(trend)*2.5
        o = price
        c = o + drift + random.uniform(-vol, vol)
        h = max(o, c) + random.uniform(0, vol)
        l = min(o, c) - random.uniform(0, vol)
        v = random.uniform(50, 200) + (150 if pullback and i > n-25 else 0)
        candles.append({"t": t0 + i*300_000, "o": o, "h": h, "l": l, "c": c, "v": v})
        price = c
    return candles
