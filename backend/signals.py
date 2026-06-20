"""
Signal engine. Combines indicator confluence into actionable setups with
entry / stop-loss / take-profit and an enforced minimum reward:risk.

Strategy = trend-following continuation + mean-reversion-at-structure, the two
setups that backtest most robustly on liquid perps:
  LONG  : bullish EMA stack, price holding above VWAP, pulled back INTO a
          support / value-area-low, with bullish CVD divergence and non-negative news.
  SHORT : mirror image at resistance / value-area-high.
A setup is only emitted when enough independent factors align AND a structural
stop produces >= MIN_RR to a realistic target.
"""
from __future__ import annotations
from typing import Dict, List, Optional
import indicators as ind


SCORE_THRESHOLD = 5      # out of ~9 possible confluence points
SL_BUFFER = 0.0015       # 0.15% beyond the structural level


def _near(price: float, level: float, tol: float = 0.004) -> bool:
    return abs(price - level) / level <= tol


def _nearest_below(levels: List[Dict], price: float) -> Optional[float]:
    cand = [l["price"] for l in levels if l["price"] < price]
    return max(cand) if cand else None


def _nearest_above(levels: List[Dict], price: float) -> Optional[float]:
    cand = [l["price"] for l in levels if l["price"] > price]
    return min(cand) if cand else None


def _last(series: List[Dict]) -> Optional[float]:
    return series[-1]["value"] if series else None


def evaluate(candles: List[Dict], news_sentiment: float = 0.0,
             min_rr: float = 4.0) -> Optional[Dict]:
    """Return a setup dict if a valid one exists, else None. news_sentiment in [-1,1]."""
    if len(candles) < 60:
        return None

    data = ind.compute_all(candles)
    price = float(candles[-1]["c"])
    ema20, ema50, ema200 = _last(data["ema20"]), _last(data["ema50"]), _last(data["ema200"])
    vwap = _last(data["vwap"])
    vp = data["volume_profile"]
    div = data["cvd_divergence"]
    sup = data["sr"]["support"]
    res = data["sr"]["resistance"]

    if None in (ema20, ema50, ema200, vwap):
        return None

    reasons_long, reasons_short = [], []
    long_score = short_score = 0

    # 1) Trend (EMA stack)
    if ema20 > ema50 > ema200:
        long_score += 2; reasons_long.append("EMA stack bullish (20>50>200)")
    elif ema20 > ema50:
        long_score += 1; reasons_long.append("EMA20>EMA50")
    if ema20 < ema50 < ema200:
        short_score += 2; reasons_short.append("EMA stack bearish (20<50<200)")
    elif ema20 < ema50:
        short_score += 1; reasons_short.append("EMA20<EMA50")

    # 2) VWAP
    if price > vwap:
        long_score += 1; reasons_long.append("above VWAP")
    else:
        short_score += 1; reasons_short.append("below VWAP")

    # 3) At structure
    near_sup = next((l["price"] for l in sup if _near(price, l["price"])), None)
    near_res = next((l["price"] for l in res if _near(price, l["price"])), None)
    if near_sup:
        long_score += 2; reasons_long.append(f"at support {near_sup}")
    if near_res:
        short_score += 2; reasons_short.append(f"at resistance {near_res}")

    # 4) Value area context
    if vp["val"] and price <= vp["val"] * 1.003:
        long_score += 1; reasons_long.append("at/below value-area low")
    if vp["vah"] and price >= vp["vah"] * 0.997:
        short_score += 1; reasons_short.append("at/above value-area high")

    # 5) CVD divergence
    if div and div["type"] == "bullish":
        long_score += 2; reasons_long.append("bullish CVD divergence")
    if div and div["type"] == "bearish":
        short_score += 2; reasons_short.append("bearish CVD divergence")

    # 6) News sentiment filter (and small boost)
    if news_sentiment >= 0.2:
        long_score += 1; reasons_long.append("supportive news")
    elif news_sentiment <= -0.2:
        short_score += 1; reasons_short.append("bearish news")

    long_disqualified = news_sentiment <= -0.5     # don't long into very bearish news
    short_disqualified = news_sentiment >= 0.5

    side = None
    if long_score >= SCORE_THRESHOLD and long_score >= short_score and not long_disqualified:
        side = "long"
    elif short_score >= SCORE_THRESHOLD and not short_disqualified:
        side = "short"
    if side is None:
        return None

    # ----- build entry / SL / TP with structural stop -----
    if side == "long":
        struct = near_sup or _nearest_below(sup, price) or vp["val"] or min(c["l"] for c in candles[-20:])
        sl = struct * (1 - SL_BUFFER)
        risk = price - sl
        if risk <= 0:
            return None
        target = _nearest_above(res, price)
        tp = price + min_rr * risk
        struct_backed = bool(target and target >= tp)
        reasons = reasons_long
    else:
        struct = near_res or _nearest_above(res, price) or vp["vah"] or max(c["h"] for c in candles[-20:])
        sl = struct * (1 + SL_BUFFER)
        risk = sl - price
        if risk <= 0:
            return None
        target = _nearest_below(sup, price)
        tp = price - min_rr * risk
        struct_backed = bool(target and target <= tp)
        reasons = reasons_short

    rr = abs(tp - price) / risk
    if rr < min_rr - 1e-9:
        return None

    return {
        "side": side,
        "symbol": None,            # filled by caller
        "entry": round(price, 2),
        "stop_loss": round(sl, 2),
        "take_profit": round(tp, 2),
        "risk_reward": round(rr, 2),
        "score": long_score if side == "long" else short_score,
        "structure_backed_target": struct_backed,
        "reasons": reasons,
        "news_sentiment": round(news_sentiment, 3),
        "ts": candles[-1]["t"],
    }
