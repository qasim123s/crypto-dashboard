# ⚡ Crypto Trading Dashboard

A self-hosted crypto trading dashboard for **Bybit** with a live candlestick chart,
a full indicator stack, an automated signal engine, a trade journal, market-news
sentiment, and **optional** auto-execution of demo trades on **Bybit Testnet**.

> **Safety:** This build is **testnet/demo only**. It will refuse to trade real money.
> Auto-execution stays **off** until you explicitly enable it *and* provide a testnet key.

---

## What it does (by phase)

- **Phase 1 — Live chart.** Real-time candlesticks from Bybit's public market data. No API key needed.
- **Phase 2 — Indicators.** EMA 20/50/200, session-anchored VWAP, auto-drawn support/resistance,
  volume profile (POC / VAH / VAL), and CVD with bullish/bearish divergence detection. *(No RSI.)*
- **Phase 3 — Signals + journal + news.** A confluence engine flags long/short setups with
  entry, stop-loss, and take-profit at a **minimum 1:4 reward:risk**, auto-logs them to a SQLite
  journal, and folds in market-news sentiment as a filter.
- **Phase 4 — Testnet auto-execution.** When enabled, flagged setups are placed as demo orders on
  Bybit Testnet and their real outcomes (win/loss/PnL) are reconciled back into the journal.
- **Phase 5 — Cloud deploy.** Ship it to run 24/7 and check it from your phone (see below).

---

## Quick start (local)

You need Python 3.10+.

**macOS / Linux**
```bash
cd crypto-dashboard
./run.sh
```

**Windows**
```bat
cd crypto-dashboard
run.bat
```

Then open **http://localhost:8000**. The chart, indicators, signal panel, news, and journal
all populate automatically — **no API key required for Phases 1–3.**

> First run creates a `.env` from `.env.example`. Edit `.env` to change the default symbol,
> timeframe, risk %, or minimum R:R.

---

## Enabling Phase 4 (testnet auto-trading) — the only step that needs *you*

Trading on Bybit Testnet requires a key tied to your own account; that part can't be automated.
It takes ~2 minutes:

1. Go to **https://testnet.bybit.com** and sign up / log in (testnet is free play money).
2. **API → Create New Key** → *System-generated* → enable **Read** and **Contract (Trade)** permissions.
3. Copy the key + secret into your `.env`:
   ```
   BYBIT_API_KEY=your_testnet_key
   BYBIT_API_SECRET=your_testnet_secret
   AUTO_EXECUTE=true
   ```
4. Restart the app. The header pill will switch to **`testnet · auto-exec ON`**.

The engine scans every 30s; when a setup clears all gates it places a market order with a
stop-loss and take-profit, sized to risk `RISK_PER_TRADE` (default 1%) of your testnet equity.
Outcomes are written back to the journal automatically.

**To go back to signals-only:** set `AUTO_EXECUTE=false` (or remove the keys) and restart.

---

## Phase 5 — Deploy 24/7

The app is a standard Docker web service. Two easy paths:

### Option A — Render (simplest, ~$7/mo for always-on)
1. Push this folder to a GitHub repo.
2. On **render.com** → *New → Blueprint* → point at the repo (`render.yaml` is included).
3. Add `BYBIT_API_KEY` / `BYBIT_API_SECRET` as **secret env vars** in the Render dashboard.
4. Deploy. You get an `https://your-app.onrender.com` URL that works on your phone.

> Render's **free** web service also works but **sleeps after 15 min idle** — fine for checking
> on demand, but it won't run the background trade scanner continuously. For true 24/7 automated
> trading, use the **Starter** plan (~$7/mo) so the process never sleeps.

### Option B — Any Docker host (Railway, Fly.io, a VPS)
```bash
docker build -t crypto-dashboard .
docker run -p 8000:8000 --env-file .env crypto-dashboard
```

**Unavoidable cost:** the only real cost is the always-on host (~$5–7/mo on Render/Railway/a small
VPS). Everything else — Bybit testnet, market data, the news feed — is free. There is **no cost**
if you only run it locally on your own computer.

---

## Configuration (`.env`)

| Var | Default | Meaning |
|---|---|---|
| `BYBIT_ENV` | `testnet` | `testnet` only. Mainnet trading is intentionally blocked in code. |
| `BYBIT_API_KEY/SECRET` | empty | Needed only for Phase 4. |
| `AUTO_EXECUTE` | `false` | Master switch for placing testnet orders. |
| `RISK_PER_TRADE` | `0.01` | Fraction of equity risked per trade. |
| `MIN_RR` | `4.0` | Minimum reward:risk to accept a setup. |
| `DEFAULT_SYMBOL` | `BTCUSDT` | Startup market. |
| `DEFAULT_INTERVAL` | `5` | Startup timeframe (minutes). |
| `CRYPTOPANIC_TOKEN` | empty | Optional; richer news. Falls back to CoinDesk RSS if unset. |

---

## How the signal engine decides

A setup is emitted only when enough **independent** factors agree (score ≥ 5):

- **Trend** — EMA 20/50/200 stack alignment.
- **VWAP** — price holding the right side of session VWAP.
- **Structure** — price reacting at an auto-detected support (longs) / resistance (shorts).
- **Value** — price at the value-area low (longs) / high (shorts) of the volume profile.
- **Order flow** — CVD divergence confirming the turn.
- **News** — sentiment as a booster, and a **veto**: it won't long into strongly bearish news.

The stop-loss is placed beyond the structural level; the target is set so **R:R ≥ MIN_RR**.
Setups are flagged whether or not the structural target fully backs the R:R (shown as
`structure-backed` vs `extrapolated` so you can judge quality).

> ⚠️ **Not financial advice.** Backtested confluence logic can and does lose. Keep it on testnet
> until *you* are satisfied with the live results.

---

## Tests

```bash
python3 -m pytest tests/ -q
```
Covers indicator math, the R:R-minimum guarantee, the news veto, and journal persistence.

## Project layout
```
crypto-dashboard/
├─ backend/
│  ├─ main.py          FastAPI app, REST + WebSocket, background scanner
│  ├─ bybit_client.py  Bybit v5 public market data
│  ├─ indicators.py    EMA, VWAP, S/R, volume profile, CVD + divergence
│  ├─ signals.py       confluence engine, entry/SL/TP, R:R enforcement
│  ├─ executor.py      Phase 4 testnet order placement (pybit)
│  ├─ journal.py       SQLite trade journal
│  ├─ news.py          CryptoPanic / RSS sentiment
│  └─ config.py        env-based settings
├─ frontend/index.html live chart UI (lightweight-charts)
├─ tests/              pytest suite
├─ Dockerfile, render.yaml, run.sh, run.bat
└─ .env.example
```
