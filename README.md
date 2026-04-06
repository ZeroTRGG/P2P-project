<div align="center">

# P2P Arbitrage Bot

**Automated USDT/UAH arbitrage across Binance and Bybit P2P markets**

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![Binance](https://img.shields.io/badge/Binance-P2P-F0B90B?style=flat-square&logo=binance&logoColor=black)
![Bybit](https://img.shields.io/badge/Bybit-P2P-FF6B00?style=flat-square&logo=bybit&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

</div>

---

## Overview

Scans live P2P ads on Binance and Bybit, ranks every buy/sell pair by net profit, and executes the full arbitrage cycle automatically — buy cheap USDT on one exchange, transfer via BEP-20, sell high on the other.

The only manual steps are UAH bank transfers (fiat in/out), which the bot pauses for and prompts you to complete.

---

## How It Works

```
  Binance P2P          Your Wallet          Bybit P2P
  ──────────           ───────────          ─────────
  Buy USDT  ──────►   USDT arrives  ──────►  Sell USDT
  (cheap)    bank      transfer via           (high)
             pay       BEP-20/BSC            bank recv
```

**Full cycle:**

```
1.  Scan both exchanges for live P2P ads
2.  Rank all buy/sell pairs by net spread after fees
3.  Show trade plan + profit simulation
4.  Place BUY order → display payment details
5.  [ MANUAL ] Send UAH via bank app → press Enter
6.  Mark order paid → wait for USDT release
7.  Transfer USDT cross-exchange via BEP-20 (BSC)
8.  Place SELL order → wait for buyer payment
9.  [ MANUAL ] Confirm UAH received in bank → press Enter
10. Release USDT to buyer → show profit summary
```

---

## Features

- **Live scanning** — fetches top 10 ads per side from Binance and Bybit simultaneously
- **Smart ranking** — calculates net spread for every buy/sell pair, sorted by profitability
- **Profit table** — simulates exact UAH profit for 500 / 1000 / 3000 / 5000 USDT
- **Auto order execution** — places orders, polls status, marks paid, releases escrow
- **BEP-20 transfer** — moves USDT between exchanges (0.8 USDT fee, ~15 sec arrival)
- **Payment filters** — filter ads by specific Ukrainian bank (Monobank, PrivatBank, Pravex…)
- **Monitor mode** — continuously refreshes every 30 seconds
- **Dry run mode** — simulates the full cycle end-to-end without placing real orders
- **Trade log** — every action timestamped and saved to `trade_log.txt`
- **Safety gate** — trades above 500 USDT require a second confirmation

---

## Installation

> Requires Python 3.11+

```bash
git clone git@github.com:ZeroTRGG/p2p-arbitrage-bot.git
cd p2p-arbitrage-bot

python -m venv venv
source venv/bin/activate

pip install -r requirements.txt
```

---

## Configuration

```bash
cp .env.example .env
nano .env
```

```env
BINANCE_API_KEY=your_key
BINANCE_API_SECRET=your_secret
BYBIT_API_KEY=your_key
BYBIT_API_SECRET=your_secret
```

**Required API permissions:**

| Exchange | Permissions |
|----------|-------------|
| Binance  | Read · Spot Trading · Withdrawals |
| Bybit    | Read · Trade (P2P) · Assets (Withdraw) |

Load credentials before running:

```bash
source .env
```

**Optional — edit `config.py`:**

```python
TRANSFER_NETWORK   = "BSC"   # "BSC" = BEP-20  |  "TRX" = TRC-20
TRANSFER_FEE_USDT  = 0.8
MIN_SPREAD_PCT     = 0.5     # minimum net % to trigger a trade
MAX_AUTO_TRADE_USDT = 500    # double confirmation above this
TRADE_SIZES        = [500, 1000, 3000, 5000]
```

---

## Usage

```bash
# One-shot scan — show best opportunity
python main.py

# Continuously refresh every 30 s
python main.py --monitor

# Simulate profit for a specific amount
python main.py --amount 2000

# Filter by payment method
python main.py --payment mono
python main.py --payment pravex
python main.py --payment privat
python main.py --payment oschadbank
python main.py --payment pumb

# Show all pairs ranked by spread
python main.py --all

# Only show if spread is above threshold
python main.py --min-spread 1.5

# ── Trading ────────────────────────────────────────────────────────

# Dry run — full cycle simulation, no real orders
source .env && python main.py --trade --dry-run

# Execute real trade (1000 USDT default)
source .env && python main.py --trade

# Trade a specific amount
source .env && python main.py --trade --amount 500

# Trade with payment filter
source .env && python main.py --trade --payment mono
```

---

## Project Structure

```
p2p-arbitrage-bot/
│
├── main.py              CLI entry point, display tables and panels
├── trader.py            Full automated trade cycle orchestration
│
├── exchanges.py         Binance & Bybit public P2P API wrappers
├── analyzer.py          Spread analysis, opportunity ranking, profit math
│
├── auth.py              Signed HTTP clients — Binance (HMAC + params) and Bybit (X-BAPI headers)
├── p2p_orders.py        Order lifecycle — create, poll, mark paid, release, cancel
├── crypto_transfer.py   Cross-exchange USDT transfer with deposit polling
│
├── config.py            All settings, constants, payment method mappings
├── requirements.txt
├── .env.example
└── trade_log.txt        Auto-generated — timestamped log of every trade action
```

---

## Risk Warning

- Spreads can close between scan and execution — always use `--dry-run` first
- P2P appeals and slow sellers can delay cycles significantly
- Never trade more than you can afford to lose
- This bot does not manage open orders automatically if interrupted — check your exchange dashboard if Ctrl+C is pressed mid-cycle
