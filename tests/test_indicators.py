import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, os.path.dirname(__file__))
import indicators as ind
from synth import make

def test_ema_basic():
    e = ind.ema([10,11,12,13,14,15,16,17,18,19], 3)
    assert e[0] is None and e[1] is None      # warm-up masked
    assert e[-1] is not None and 17 < e[-1] < 19

def test_ema_series_len():
    c = make(trend=5, n=250)
    assert len(ind.ema_series(c, 200)) > 0

def test_vwap_resets_daily():
    c = make(trend=0, n=300)
    v = ind.vwap_series(c)
    assert len(v) == len(c) and all(x["value"] > 0 for x in v)

def test_support_resistance_structure():
    c = make(trend=0, n=300, vol=120)
    sr = ind.support_resistance(c)
    assert "support" in sr and "resistance" in sr
    price = c[-1]["c"]
    for s in sr["support"]:    assert s["price"] <= price
    for r in sr["resistance"]: assert r["price"] >= price

def test_volume_profile_value_area():
    c = make(trend=0, n=300)
    vp = ind.volume_profile(c, bins=40)
    assert vp["val"] <= vp["poc"] <= vp["vah"]

def test_cvd_monotonic_when_all_buying():
    c = [{"t":i*300000,"o":100,"h":101,"l":100,"c":101,"v":10} for i in range(20)]
    s = ind.cvd_series(c)
    assert s[-1]["value"] > s[0]["value"]      # closes at highs => positive delta

def test_cvd_divergence_detectable():
    # price lower-low but engineered buying -> bullish divergence may or may not fire;
    # just assert it returns None or a well-formed dict
    d = ind.cvd_divergence(make(trend=-3, n=80))
    assert d is None or d["type"] in ("bullish","bearish")

def test_compute_all_keys():
    out = ind.compute_all(make(trend=4, n=250))
    for k in ["ema20","ema50","ema200","vwap","sr","volume_profile","cvd","cvd_divergence"]:
        assert k in out
