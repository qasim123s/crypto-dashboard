import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
import journal

def test_journal_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(journal, "DB_PATH", str(tmp_path/"j.db"))
    journal.init()
    setup = {"symbol":"BTCUSDT","side":"long","entry":30000,"stop_loss":29850,
             "take_profit":30600,"risk_reward":4.0,"score":6,"reasons":["a","b"],
             "news_sentiment":0.1}
    tid = journal.log_setup(setup, "5", mode="signal")
    assert tid > 0
    assert journal.already_open("BTCUSDT","long") is True
    assert journal.already_open("BTCUSDT","short") is False
    journal.attach_order(tid, "ORD123")
    journal.close_trade(tid, 30600, 24.0, "win")
    st = journal.stats()
    assert st["wins"] == 1 and st["total_pnl"] == 24.0
    assert any(t["order_id"]=="ORD123" for t in journal.recent())
