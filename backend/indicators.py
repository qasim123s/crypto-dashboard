"""
Indicator engine. Pure functions over a list of candles.

Candle dict shape: {"t": <ms epoch>, "o","h","l","c","v": float}
All functions tolerate short/empty input and never raise on normal data.
No RSI by design.
"""
from __future__ import annotations
from typing import List, Dict, Optional
import numpy as np


# ---------- helpers ----------
def _col(candles: List[Dict], key: str) -> np.ndarray:
    return np.array([float(c[key]) for c in candles], dtype=float)


# ---------- EMA ----------
def ema(values, period: int) -> List[Optional[float]]:
    v = np.asarray(values, dtype=float)
    out: List[Optional[float]] = [None] * len(v)
    if len(v) == 0:
        return out
    k = 2.0 / (period + 1.0)
    prev = v[0]
    out[0] = prev
    for i in range(1, len(v)):
        prev = v[i] * k + prev * (1 - k)
        out[i] = prev
    # mask the warm-up region so the line doesn't lie about early values
    for i in range(min(period - 1, len(v))):
        out[i] = None
    return out


def ema_series(candles: List[Dict], period: int) -> List[Dict]:
    closes = _col(candles, "c")
    e = ema(closes, period)
    return [{"t": candles[i]["t"], "value": e[i]}
            for i in range(len(candles)) if e[i] is not None]


# ---------- VWAP (session-anchored, resets each UTC day) ----------
def vwap_series(candles: List[Dict]) -> List[Dict]:
    out = []
    cum_pv = 0.0
    cum_v = 0.0
    cur_day = None
    for c in candles:
        day = int(c["t"] // 86_400_000)  # UTC day bucket
        if day != cur_day:
            cur_day, cum_pv, cum_v = day, 0.0, 0.0
        typical = (float(c["h"]) + float(c["l"]) + float(c["c"])) / 3.0
        cum_pv += typical * float(c["v"])
        cum_v += float(c["v"])
        if cum_v > 0:
            out.append({"t": c["t"], "value": cum_pv / cum_v})
    return out


# ---------- Auto support / resistance via swing pivots + clustering ----------
def _pivots(candles: List[Dict], left: int = 3, right: int = 3):
    highs = _col(candles, "h")
    lows = _col(candles, "l")
    piv_hi, piv_lo = [], []
    n = len(candles)
    for i in range(left, n - right):
        win_h = highs[i - left:i + right + 1]
        win_l = lows[i - left:i + right + 1]
        if highs[i] == win_h.max() and (win_h == highs[i]).sum() == 1:
            piv_hi.append(highs[i])
        if lows[i] == win_l.min() and (win_l == lows[i]).sum() == 1:
            piv_lo.append(lows[i])
    return piv_hi, piv_lo


def support_resistance(candles: List[Dict], left: int = 3, right: int = 3,
                       tol: float = 0.0025, max_levels: int = 6) -> Dict:
    """Cluster swing pivots into horizontal levels. tol = % band to merge."""
    if len(candles) < left + right + 1:
        return {"support": [], "resistance": []}
    piv_hi, piv_lo = _pivots(candles, left, right)
    price = float(candles[-1]["c"])

    def cluster(levels):
        levels = sorted(levels)
        clusters = []
        for lv in levels:
            if clusters and abs(lv - clusters[-1]["mean"]) / clusters[-1]["mean"] <= tol:
                cl = clusters[-1]
                cl["vals"].append(lv)
                cl["mean"] = sum(cl["vals"]) / len(cl["vals"])
            else:
                clusters.append({"vals": [lv], "mean": lv})
        # strength = how many pivots formed the level
        return [{"price": round(c["mean"], 2), "strength": len(c["vals"])} for c in clusters]

    res = [l for l in cluster(piv_hi) if l["price"] >= price]
    sup = [l for l in cluster(piv_lo) if l["price"] <= price]
    res.sort(key=lambda x: (-x["strength"], x["price"]))
    sup.sort(key=lambda x: (-x["strength"], -x["price"]))
    return {"support": sup[:max_levels], "resistance": res[:max_levels]}


# ---------- Volume Profile: POC / VAH / VAL ----------
def volume_profile(candles: List[Dict], bins: int = 50, value_area: float = 0.70) -> Dict:
    if not candles:
        return {"poc": None, "vah": None, "val": None, "bins": []}
    highs = _col(candles, "h")
    lows = _col(candles, "l")
    vols = _col(candles, "v")
    lo, hi = lows.min(), highs.max()
    if hi <= lo:
        return {"poc": float(lo), "vah": float(hi), "val": float(lo), "bins": []}
    edges = np.linspace(lo, hi, bins + 1)
    hist = np.zeros(bins)
    # distribute each candle's volume across the price bins it spans
    for h, l, v in zip(highs, lows, vols):
        lo_i = np.searchsorted(edges, l, side="right") - 1
        hi_i = np.searchsorted(edges, h, side="right") - 1
        lo_i = max(0, min(bins - 1, lo_i))
        hi_i = max(0, min(bins - 1, hi_i))
        span = hi_i - lo_i + 1
        hist[lo_i:hi_i + 1] += v / span
    centers = (edges[:-1] + edges[1:]) / 2.0
    poc_i = int(hist.argmax())
    total = hist.sum()
    # expand around POC until value_area of volume captured
    lo_i = hi_i = poc_i
    captured = hist[poc_i]
    while captured < value_area * total and (lo_i > 0 or hi_i < bins - 1):
        below = hist[lo_i - 1] if lo_i > 0 else -1
        above = hist[hi_i + 1] if hi_i < bins - 1 else -1
        if above >= below:
            hi_i += 1; captured += hist[hi_i]
        else:
            lo_i -= 1; captured += hist[lo_i]
    return {
        "poc": round(float(centers[poc_i]), 2),
        "vah": round(float(centers[hi_i]), 2),
        "val": round(float(centers[lo_i]), 2),
        "bins": [{"price": round(float(centers[i]), 2), "vol": float(hist[i])} for i in range(bins)],
    }


# ---------- CVD (Cumulative Volume Delta) + divergence ----------
def cvd_series(candles: List[Dict]) -> List[Dict]:
    """
    Approximate aggressor delta from OHLC (no per-trade data available on klines):
    classify each candle's volume as buy/sell by close-vs-open, weighted by where
    the close sits in the bar's range (a standard kline-CVD proxy).
    """
    out = []
    cum = 0.0
    for c in candles:
        o, h, l, cl, v = (float(c["o"]), float(c["h"]), float(c["l"]),
                          float(c["c"]), float(c["v"]))
        rng = h - l
        if rng <= 0:
            frac = 0.5
        else:
            frac = (cl - l) / rng          # 1 = closed at high (buyers), 0 = at low (sellers)
        delta = v * (2 * frac - 1)         # -v .. +v
        cum += delta
        out.append({"t": c["t"], "value": cum})
    return out


def cvd_divergence(candles: List[Dict], lookback: int = 30) -> Optional[Dict]:
    """
    Detect regular divergence between price and CVD over the last `lookback` bars.
    Bullish: price makes lower low, CVD makes higher low.
    Bearish: price makes higher high, CVD makes lower high.
    """
    if len(candles) < lookback + 2:
        return None
    seg = candles[-lookback:]
    cvd = cvd_series(seg)
    closes = _col(seg, "c")
    cvd_vals = np.array([p["value"] for p in cvd])
    half = lookback // 2
    p1_low_i, p2_low_i = int(closes[:half].argmin()), int(half + closes[half:].argmin())
    p1_hi_i, p2_hi_i = int(closes[:half].argmax()), int(half + closes[half:].argmax())

    # bullish
    if closes[p2_low_i] < closes[p1_low_i] and cvd_vals[p2_low_i] > cvd_vals[p1_low_i]:
        return {"type": "bullish", "strength": float(cvd_vals[p2_low_i] - cvd_vals[p1_low_i])}
    # bearish
    if closes[p2_hi_i] > closes[p1_hi_i] and cvd_vals[p2_hi_i] < cvd_vals[p1_hi_i]:
        return {"type": "bearish", "strength": float(cvd_vals[p1_hi_i] - cvd_vals[p2_hi_i])}
    return None


def compute_all(candles: List[Dict]) -> Dict:
    """Bundle every overlay the frontend needs in one payload."""
    return {
        "ema20": ema_series(candles, 20),
        "ema50": ema_series(candles, 50),
        "ema200": ema_series(candles, 200),
        "vwap": vwap_series(candles),
        "sr": support_resistance(candles),
        "volume_profile": volume_profile(candles),
        "cvd": cvd_series(candles),
        "cvd_divergence": cvd_divergence(candles),
    }
