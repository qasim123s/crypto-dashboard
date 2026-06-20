"""
Phase 4: auto-execute flagged setups as DEMO trades on Bybit TESTNET only.

HARD SAFETY RAILS:
  * Refuses to run unless settings.bybit_env == 'testnet'.
  * Refuses unless AUTO_EXECUTE=true AND api key/secret present (settings.trading_enabled).
  * Never touches mainnet endpoints.
Uses the official pybit SDK. Imported lazily so Phases 1-3 run without pybit configured.
"""
from __future__ import annotations
from typing import Dict, Optional
from config import settings
import journal


class Executor:
    def __init__(self):
        self.session = None
        self.enabled = False

    def init(self) -> str:
        if settings.bybit_env != "testnet":
            return "executor disabled: not testnet (real-money trading is intentionally blocked)"
        if not settings.trading_enabled:
            return "executor idle: set AUTO_EXECUTE=true and provide testnet API key/secret to enable"
        from pybit.unified_trading import HTTP
        self.session = HTTP(testnet=True, api_key=settings.bybit_api_key,
                            api_secret=settings.bybit_api_secret)
        self.enabled = True
        return "executor enabled on Bybit TESTNET"

    def _equity(self) -> float:
        try:
            r = self.session.get_wallet_balance(accountType="UNIFIED")
            return float(r["result"]["list"][0]["totalEquity"])
        except Exception:
            return 10000.0  # testnet default fallback

    def _qty(self, symbol: str, entry: float, sl: float) -> float:
        equity = self._equity()
        risk_usd = equity * settings.risk_per_trade
        per_unit = abs(entry - sl)
        qty = risk_usd / per_unit if per_unit > 0 else 0
        return round(qty, 3)

    def place(self, setup: Dict, interval: str) -> Optional[Dict]:
        if not self.enabled:
            return None
        symbol = setup["symbol"]
        side = "Buy" if setup["side"] == "long" else "Sell"
        qty = self._qty(symbol, setup["entry"], setup["stop_loss"])
        if qty <= 0:
            return None
        trade_id = journal.log_setup(setup, interval, mode="testnet")
        try:
            resp = self.session.place_order(
                category="linear", symbol=symbol, side=side, orderType="Market",
                qty=str(qty), takeProfit=str(setup["take_profit"]),
                stopLoss=str(setup["stop_loss"]), timeInForce="IOC")
            order_id = resp["result"].get("orderId", "")
            journal.attach_order(trade_id, order_id)
            return {"trade_id": trade_id, "order_id": order_id, "qty": qty, "resp": resp["retMsg"]}
        except Exception as e:
            journal.close_trade(trade_id, setup["entry"], 0.0, "cancelled")
            return {"trade_id": trade_id, "error": str(e)}

    def reconcile(self):
        """Poll closed positions and settle journal entries (win/loss + pnl)."""
        if not self.enabled:
            return
        try:
            closed = self.session.get_closed_pnl(category="linear", limit=50)["result"]["list"]
        except Exception:
            return
        by_order = {c.get("orderId"): c for c in closed}
        for t in journal.open_trades():
            c = by_order.get(t.get("order_id"))
            if not c:
                continue
            pnl = float(c.get("closedPnl", 0))
            journal.close_trade(t["id"], float(c.get("avgExitPrice", t["entry"])),
                                pnl, "win" if pnl >= 0 else "loss")


executor = Executor()
