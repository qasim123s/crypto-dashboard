"""
Bybit v5 access. PUBLIC market data needs no key (Phases 1-3).
Runs on the USER'S machine where api(.testnet).bybit.com is reachable.
"""
from __future__ import annotations
from typing import List, Dict
import httpx
from config import settings


async def get_klines(symbol: str, interval: str, limit: int = 500) -> List[Dict]:
    """Return candles oldest->newest. interval in {1,3,5,15,60,240,D...}."""
    url = f"{settings.rest_base}/v5/market/kline"
    params = {"category": "linear", "symbol": symbol, "interval": interval,
              "limit": min(limit, 1000)}
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(url, params=params)
        r.raise_for_status()
        j = r.json()
    if j.get("retCode") != 0:
        raise RuntimeError(f"Bybit kline error: {j.get('retMsg')}")
    rows = j["result"]["list"]            # newest-first per Bybit
    out = []
    for k in reversed(rows):
        out.append({"t": int(k[0]), "o": float(k[1]), "h": float(k[2]),
                    "l": float(k[3]), "c": float(k[4]), "v": float(k[5])})
    return out


async def get_tickers(symbol: str) -> Dict:
    url = f"{settings.rest_base}/v5/market/tickers"
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(url, params={"category": "linear", "symbol": symbol})
        r.raise_for_status()
        return r.json()["result"]["list"][0]
