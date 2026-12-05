# STRATEGY.md — BTC Ledger trading bot

## Summary

A multi-timescale trend follower on ETH, SOL and RAY quoted in BTC, on
15-minute candles. It can only go long (there is no short in this market),
so when no asset shows a real uptrend it simply stays in BTC. It trades
rarely: the 0.3% fee per trade and the drawdown penalty in the score
(`final BTC × (1 − worst drawdown)`) both punish churn, so every rule is
built to wait for confirmation and to get out when the trend breaks.

## What the data looks like

On the practice window (2026-12-01 → 2026-12-04) the 15-minute noise is
mean-reverting (lag-1 return autocorrelation ≈ −0.13 to −0.16) with
~0.3–0.46% per-step volatility, while real moves play out over 6–24 hours:
two flat days, then a synchronized ~+7–10% rally on the third day. The
strategy is tuned to that structure — slow confirmation, fast exits — not
to the exact prices of those three days.

## Entry (per asset, independent)

A new position is opened only when **all** of these hold:

1. At least 32 closes of history exist, so the 8-hour moving average is a
   full window (a partial window makes noise crossovers churn the account).
2. The 2-hour moving average is above the 8-hour moving average by at
   least 0.5%, and the latest close is above the 8-hour average.
3. 6-hour momentum (close vs 24 closes ago) is at least +1.5%.
4. 12-hour momentum (close vs 48 closes ago) is at least +1.5% — both
   horizons must agree, which filters single-horizon noise spikes.
5. The 24-hour trend is non-negative (close vs 96 closes ago, or vs the
   first close when fewer than 96 exist).
6. No exit cooldown is active for the asset (2 hours after an exit).

Size is 33% of total holdings per asset, so at most 99% is deployed when
all three assets signal at once. The bot simulates its own BTC balance
and positions (fills happen at the next candle's open, exactly as the
replay engine does) and never commits BTC it does not have.

## Exit (per asset, independent)

The whole position is sold (100%) when any of these fires:

- the 2-hour average crosses back under the 8-hour average;
- the close falls 2% under the 8-hour average;
- the close falls 4% under the highest close since entry (trailing stop);
- the close falls 2% under the entry price (stop loss).

After an exit the asset cannot re-enter for 2 hours, so a whipsaw cannot
immediately buy back in.

## Global circuit breaker

The bot tracks total holdings (BTC balance + positions at latest closes)
and their peak. If holdings fall 5% under the peak, every open position
is sold. This caps the worst drawdown, which the score penalizes
one-for-one.

## What it does not do

- No shorting (impossible here) and no leverage.
- No randomness: identical input always gives identical decisions, so the
  two grading runs agree.
- No network, no files, no state beyond the candles it has seen.
  Pure Python standard library, runs in ~0.1 s for the whole 288-step
  window (limit: 300 s).

## Practice-window result (local replay, exact integer engine)

| | score (pBTC) | final BTC (pBTC) | worst drawdown | trades |
|---|---|---|---|---|
| this bot | 1,026,347,867,169 | 1,047,465,829,976 | 2.02% | 7 |
| momentum-python baseline | 620,892,344,722 | 787,967,223,127 | 21.20% | 440 |
| hold baseline | 1,000,000,000,000 | 1,000,000,000,000 | 0% | 0 |

The bot enters the day-3 rally on all three assets (steps 231–237) and
holds it to the end; its two losing trades are RAY noise entries in the
flat period, each cut by the stop rules. The final window is a different
three days, so the edge here is the rule structure (slow confirmation,
rare trades, hard exits), not the practice window's exact numbers.
