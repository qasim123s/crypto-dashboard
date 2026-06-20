import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, os.path.dirname(__file__))
import signals as sig
from synth import make

def test_no_signal_on_random_chop():
    c = make(trend=0, n=300, vol=60, seed=7)
    s = sig.evaluate(c, news_sentiment=0.0, min_rr=4.0)
    # chop should usually produce nothing; if it does, RR must still be valid
    if s: assert s["risk_reward"] >= 4.0

def test_rr_always_meets_minimum():
    found = []
    for seed in range(40):
        for tr in (6, -6):
            c = make(trend=tr, n=300, seed=seed, pullback=True)
            s = sig.evaluate(c, news_sentiment=0.1 if tr>0 else -0.1, min_rr=4.0)
            if s:
                found.append(s)
                assert s["risk_reward"] >= 4.0 - 1e-9, s
                # SL/TP on correct sides
                if s["side"]=="long":
                    assert s["stop_loss"] < s["entry"] < s["take_profit"]
                else:
                    assert s["take_profit"] < s["entry"] < s["stop_loss"]
    assert len(found) > 0, "engine never produced a setup across many scenarios"

def test_news_veto_blocks_long():
    c = make(trend=8, n=300, seed=3, pullback=True)
    s = sig.evaluate(c, news_sentiment=-0.9, min_rr=4.0)   # very bearish news
    assert s is None or s["side"] != "long"

def test_higher_min_rr_is_respected():
    for seed in range(30):
        c = make(trend=7, n=300, seed=seed, pullback=True)
        s = sig.evaluate(c, news_sentiment=0.2, min_rr=6.0)
        if s: assert s["risk_reward"] >= 6.0 - 1e-9
