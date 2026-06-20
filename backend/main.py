"""
FastAPI server tying together live data, indicators, signals, journal, news,
and (optional) testnet execution. Serves the frontend at /.
Run:  uvicorn backend.main:app --host 0.0.0.0 --port 8000   (from project root)
"""
from __future__ import annotations
import asyncio, json, os
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bybit_client as bb
import indicators as ind
import signals as sig
import journal
import news
from config import settings
from executor import executor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND = os.path.join(ROOT, "frontend")

SCAN_INTERVAL_SEC = 30
_state = {"executor_msg": "", "last_setup": None}


async def scan_loop():
    """Background: every cycle, fetch candles, evaluate a setup, log + maybe execute."""
    await asyncio.sleep(3)
    while True:
        try:
            symbol, interval = settings.default_symbol, settings.default_interval
            candles = await bb.get_klines(symbol, interval, 500)
            senti = news.get_news().get("sentiment", 0.0)
            setup = sig.evaluate(candles, news_sentiment=senti, min_rr=settings.min_rr)
            if setup:
                setup["symbol"] = symbol
                _state["last_setup"] = setup
                if not journal.already_open(symbol, setup["side"]):
                    if executor.enabled:
                        executor.place(setup, interval)
                    else:
                        journal.log_setup(setup, interval, mode="signal")
            if executor.enabled:
                executor.reconcile()
        except Exception as e:
            _state["executor_msg"] = f"scan error: {e}"
        await asyncio.sleep(SCAN_INTERVAL_SEC)


@asynccontextmanager
async def lifespan(app: FastAPI):
    journal.init()
    _state["executor_msg"] = executor.init()
    task = asyncio.create_task(scan_loop())
    yield
    task.cancel()


app = FastAPI(title="Crypto Trading Dashboard", lifespan=lifespan)


@app.get("/api/health")
async def health():
    return {"env": settings.bybit_env, "trading_enabled": settings.trading_enabled,
            "executor": _state["executor_msg"], "min_rr": settings.min_rr}


@app.get("/api/candles")
async def candles(symbol: str = Query(None), interval: str = Query(None), limit: int = 500):
    symbol = symbol or settings.default_symbol
    interval = interval or settings.default_interval
    data = await bb.get_klines(symbol, interval, limit)
    return {"symbol": symbol, "interval": interval, "candles": data}


@app.get("/api/indicators")
async def indicators_api(symbol: str = Query(None), interval: str = Query(None), limit: int = 500):
    symbol = symbol or settings.default_symbol
    interval = interval or settings.default_interval
    data = await bb.get_klines(symbol, interval, limit)
    return {"symbol": symbol, "interval": interval, **ind.compute_all(data)}


@app.get("/api/signal")
async def signal_api(symbol: str = Query(None), interval: str = Query(None)):
    symbol = symbol or settings.default_symbol
    interval = interval or settings.default_interval
    data = await bb.get_klines(symbol, interval, 500)
    senti = news.get_news().get("sentiment", 0.0)
    setup = sig.evaluate(data, news_sentiment=senti, min_rr=settings.min_rr)
    if setup:
        setup["symbol"] = symbol
    return {"setup": setup}


@app.get("/api/news")
async def news_api():
    return news.get_news()


@app.get("/api/journal")
async def journal_api():
    return {"trades": journal.recent(100), "stats": journal.stats()}


@app.websocket("/ws/candles")
async def ws_candles(ws: WebSocket):
    """Stream fresh candles + indicators + current setup by polling Bybit."""
    await ws.accept()
    params = ws.query_params
    symbol = params.get("symbol", settings.default_symbol)
    interval = params.get("interval", settings.default_interval)
    try:
        while True:
            data = await bb.get_klines(symbol, interval, 500)
            senti = news.get_news().get("sentiment", 0.0)
            setup = sig.evaluate(data, news_sentiment=senti, min_rr=settings.min_rr)
            if setup:
                setup["symbol"] = symbol
            await ws.send_text(json.dumps({
                "type": "update", "symbol": symbol, "interval": interval,
                "candles": data[-300:], "indicators": ind.compute_all(data),
                "setup": setup, "news_sentiment": senti,
            }))
            await asyncio.sleep(5)
    except WebSocketDisconnect:
        return
    except Exception as e:
        try:
            await ws.send_text(json.dumps({"type": "error", "message": str(e)}))
        except Exception:
            pass


# serve frontend (mounted last so /api/* wins)
app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
