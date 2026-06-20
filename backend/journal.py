"""SQLite-backed trade journal. Logs flagged setups and (Phase 4) real outcomes."""
from __future__ import annotations
import sqlite3, json, time, os
from typing import Dict, List, Optional

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "journal.db")


def _conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init():
    with _conn() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_ms INTEGER, symbol TEXT, interval TEXT, side TEXT,
            entry REAL, stop_loss REAL, take_profit REAL, risk_reward REAL,
            score INTEGER, reasons TEXT, news_sentiment REAL,
            status TEXT,            -- flagged | executed | win | loss | cancelled
            mode TEXT,              -- signal | testnet
            order_id TEXT, exit_price REAL, pnl REAL, closed_ms INTEGER
        )""")
        # de-dupe guard: one open setup per symbol+side+entry bucket
        c.execute("CREATE INDEX IF NOT EXISTS idx_open ON trades(symbol, side, status)")


def already_open(symbol: str, side: str) -> bool:
    with _conn() as c:
        row = c.execute(
            "SELECT 1 FROM trades WHERE symbol=? AND side=? AND status IN ('flagged','executed') LIMIT 1",
            (symbol, side)).fetchone()
        return row is not None


def log_setup(setup: Dict, interval: str, mode: str = "signal") -> int:
    with _conn() as c:
        cur = c.execute("""
            INSERT INTO trades (created_ms,symbol,interval,side,entry,stop_loss,take_profit,
                risk_reward,score,reasons,news_sentiment,status,mode)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (int(time.time()*1000), setup["symbol"], interval, setup["side"], setup["entry"],
             setup["stop_loss"], setup["take_profit"], setup["risk_reward"], setup["score"],
             json.dumps(setup["reasons"]), setup["news_sentiment"],
             "executed" if mode == "testnet" else "flagged", mode))
        return cur.lastrowid


def attach_order(trade_id: int, order_id: str):
    with _conn() as c:
        c.execute("UPDATE trades SET order_id=?, status='executed', mode='testnet' WHERE id=?",
                  (order_id, trade_id))


def close_trade(trade_id: int, exit_price: float, pnl: float, status: str):
    with _conn() as c:
        c.execute("UPDATE trades SET exit_price=?, pnl=?, status=?, closed_ms=? WHERE id=?",
                  (exit_price, pnl, status, int(time.time()*1000), trade_id))


def open_trades() -> List[Dict]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM trades WHERE status IN ('flagged','executed')").fetchall()
        return [dict(r) for r in rows]


def recent(limit: int = 100) -> List[Dict]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM trades ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try: d["reasons"] = json.loads(d.get("reasons") or "[]")
            except Exception: d["reasons"] = []
            out.append(d)
        return out


def stats() -> Dict:
    with _conn() as c:
        rows = c.execute("SELECT status, pnl FROM trades").fetchall()
    wins = sum(1 for r in rows if r["status"] == "win")
    losses = sum(1 for r in rows if r["status"] == "loss")
    closed = wins + losses
    pnl = sum((r["pnl"] or 0) for r in rows)
    return {
        "total": len(rows), "wins": wins, "losses": losses,
        "win_rate": round(wins / closed, 3) if closed else None,
        "total_pnl": round(pnl, 4),
    }
