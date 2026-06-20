"""
News + market-sentiment feed. Tries CryptoPanic (if token set), falls back to a
public crypto RSS feed. Returns a sentiment score in [-1, 1] plus headlines.
Pure keyword sentiment (no paid NLP) — transparent and good enough as a filter.
"""
from __future__ import annotations
from typing import Dict, List
import httpx, time, re, xml.etree.ElementTree as ET
from config import settings

_POS = ["surge","rally","soar","bullish","gains","record","approval","adopt","upgrade",
        "inflow","institutional","breakout","partnership","etf approval","all-time high"]
_NEG = ["crash","plunge","dump","bearish","hack","exploit","lawsuit","ban","sec sues",
        "outflow","liquidation","selloff","fraud","collapse","downgrade","fud","exploit"]

_cache = {"ts": 0, "data": None}


def _score_text(text: str) -> int:
    t = text.lower()
    return sum(w in t for w in _POS) - sum(w in t for w in _NEG)


def _from_cryptopanic() -> List[Dict]:
    url = "https://cryptopanic.com/api/v1/posts/"
    params = {"auth_token": settings.cryptopanic_token, "currencies": "BTC,ETH", "public": "true"}
    r = httpx.get(url, params=params, timeout=10)
    r.raise_for_status()
    items = []
    for p in r.json().get("results", [])[:20]:
        items.append({"title": p["title"], "url": p.get("url", ""),
                      "source": p.get("source", {}).get("title", "CryptoPanic")})
    return items


def _from_rss() -> List[Dict]:
    # CoinDesk public RSS as keyless fallback
    r = httpx.get("https://www.coindesk.com/arc/outboundfeeds/rss/", timeout=10)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        if title:
            items.append({"title": title, "url": link, "source": "CoinDesk"})
        if len(items) >= 20:
            break
    return items


def get_news(force: bool = False) -> Dict:
    if not force and _cache["data"] and time.time() - _cache["ts"] < 120:
        return _cache["data"]
    items, err = [], None
    try:
        items = _from_cryptopanic() if settings.cryptopanic_token else _from_rss()
    except Exception as e:
        err = str(e)
        try:
            items = _from_rss()
        except Exception as e2:
            err = f"{err} | rss: {e2}"
    scores = [_score_text(i["title"]) for i in items]
    for i, s in zip(items, scores):
        i["sentiment"] = s
    raw = sum(scores)
    norm = max(-1.0, min(1.0, raw / 8.0)) if scores else 0.0
    data = {"sentiment": round(norm, 3), "headlines": items[:15],
            "updated": int(time.time()*1000), "error": err}
    _cache.update(ts=time.time(), data=data)
    return data
