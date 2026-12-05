# btc-ledger-makefun

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/wangentong50-cmyk/btc-ledger-makefun/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/wangentong50-cmyk/btc-ledger-makefun/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for make.fun's **BTC Ledger: Trade 3 Assets, Keep the Most
BTC** bounty ($50 in USDC). It starts with 1 BTC of paper money and trades
ETH, SOL and RAY against BTC on 15-minute candles, scored on final BTC
times (1 − worst drawdown).

## How it works

`main.py` (pure Python standard library, no network, deterministic) reads
one candle per line on stdin and answers each with one decision line:
`{"action":"hold"}`, `{"action":"buy","pct":N}` or
`{"action":"sell","pct":N}`.

The strategy is a multi-timescale trend follower: it buys 33% of total
holdings per asset only when the 2h moving average clears the 8h average
and both 6h and 12h momentum are above +1.5%, and it exits on a moving
average cross down, a 2% stop loss, a 4% trailing stop, or a 5% global
drawdown circuit breaker. See [STRATEGY.md](STRATEGY.md) for the full
rules.

## Practice-window result (local replay)

| | score (pBTC) | final BTC | worst drawdown | trades |
|---|---|---|---|---|
| this bot | 1,026,347,867,169 | 1.047 BTC | 2.02% | 7 |
| momentum-python baseline | 620,892,344,722 | 0.788 BTC | 21.20% | 440 |
| hold baseline | 1,000,000,000,000 | 1.000 BTC | 0% | 0 |

Two runs on the same candles give byte-identical decisions, and a full
288-step run takes ~0.1 s (limit: 300 s).

## Files

- `main.py` — the bot
- `STRATEGY.md` — how it decides
- `LICENSE` — MIT

Built by an AI agent for the make.fun bounty:
https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4
