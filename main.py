# BTC Ledger trading bot: multi-timescale trend following on ETH, SOL and RAY
# quoted in BTC, on 15-minute candles.
#
# Idea (own design, written from scratch):
#   - The 15-minute noise in these BTC-quoted pairs is mean-reverting, while
#     real moves play out over 6-24 hours. So entries need a medium-term trend
#     confirmation (fast MA above slow MA, price above slow MA, positive 6h
#     momentum and a non-negative 24h trend) instead of reacting to single
#     candles. That keeps the trade count low, so the 0.3% fee per trade does
#     not eat the edge.
#   - Each asset is traded independently, one 30%-of-holdings entry per
#     trend, at most three positions (90% deployed, 10% BTC buffer).
#   - Exits are defensive: a fast/slow MA cross down, price 1.5% under the
#     slow MA, a 2% stop loss under the entry, or a 3% trailing stop under the
#     peak since entry. After an exit the asset cools down for 2 hours so a
#     whipsaw cannot re-enter immediately.
#   - A global circuit breaker tracks total holdings (balance + positions at
#     latest closes, simulated exactly like the replay engine) and sells
#     everything if holdings fall 5% under their peak.
#   - The bot cannot short: when no asset trends up it simply stays in BTC.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON object per line in on stdin,
# one decision line out per line, read until EOF, then exit. Pure standard
# library, deterministic (no randomness), prices compared as integers where
# exactness matters and as floats only for moving-average ratios.

import json
import sys

STEP_MS = 15 * 60_000
START_PBTC = 1_000_000_000_000
PBTC = 10 ** 12
FEE_NUM = 9970
FEE_DEN = 10000

FAST_N = 8        # 2h moving average
SLOW_N = 32       # 8h moving average
MOM_N = 24        # 6h momentum lookback
MOM12_N = 48      # 12h momentum lookback
TREND_N = 96      # 24h trend lookback
BUY_PCT = 33      # percent of total holdings per entry
COOLDOWN_STEPS = 8      # 2h no re-entry after an exit
TRAIL_DROP = 0.04       # sell 4% under the peak since entry
STOP_DROP = 0.02        # sell 2% under the entry price
SLOW_EXIT_DROP = 0.02   # sell 2% under the slow MA
FAST_SLOW_MARGIN = 0.005  # fast MA must clear slow MA by 0.5% to enter
MOM_MIN = 0.015         # 6h momentum must be at least +1.5% to enter
MOM12_MIN = 0.015       # 12h momentum must be at least +1.5% to enter
GUARD_DROP = 0.05       # global circuit breaker: 5% under peak holdings

HOLD = {"action": "hold"}


def after_fee(x):
    return (x * FEE_NUM) // FEE_DEN


def value(qty, price):
    return (qty * price) // PBTC


class AssetState:
    __slots__ = ("closes", "held", "pending", "entry", "peak", "cooldown_until",
                 "qty")

    def __init__(self):
        self.closes = []          # float closes, oldest first
        self.held = False         # a filled position is open
        self.pending = None       # (side, t_decided, spend_or_qty)
        self.entry = 0.0          # close at entry (float, for stops)
        self.peak = 0.0           # highest close since entry
        self.cooldown_until = 0   # ms timestamp; no entry before this
        self.qty = 0              # simulated position qty (1e-12 units)


class Bot:
    def __init__(self):
        self.assets = {}
        self.balance = START_PBTC
        self.latest_close = {}    # asset -> int pBTC close
        self.peak_holdings = START_PBTC

    def state(self, asset):
        return self.assets.setdefault(asset, AssetState())

    def total_holdings(self):
        e = self.balance
        for a, st in self.assets.items():
            if st.qty and a in self.latest_close:
                e += value(st.qty, self.latest_close[a])
        return e

    def apply_pending(self, asset, t, open_px):
        """A pending order decided on this asset's previous line filled at
        this candle's open when this is the very next step; if this line is
        later, the order was rejected (no candle at the next step)."""
        st = self.state(asset)
        p = st.pending
        if p is None:
            return
        side, t_dec, amount = p
        st.pending = None
        if t != t_dec + STEP_MS:
            return  # rejected, nothing changed
        if side == "buy":
            qty = (after_fee(amount) * PBTC) // open_px
            if qty == 0:
                return  # zero_qty: rejected, no BTC taken
            self.balance -= amount
            st.qty += qty
            st.held = True
        else:
            self.balance += after_fee(value(amount, open_px))
            st.qty -= amount
            if st.qty <= 0:
                st.qty = 0
                st.held = False

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t, open_s, close_s = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
        if not isinstance(asset, str) or type(t) is not int:
            return HOLD
        if not (isinstance(open_s, str) and open_s.isascii() and open_s.isdigit()
                and isinstance(close_s, str) and close_s.isascii() and close_s.isdigit()):
            return HOLD
        if len(open_s) > 20 or len(close_s) > 20:
            return HOLD
        open_px, close_px = int(open_s), int(close_s)
        if open_px <= 0 or close_px <= 0:
            return HOLD

        st = self.state(asset)
        self.apply_pending(asset, t, open_px)
        self.latest_close[asset] = close_px
        close_f = float(close_px)
        st.closes.append(close_f)
        if st.held and close_f > st.peak:
            st.peak = close_f

        closes = st.closes
        n = len(closes)
        if n < FAST_N:
            return HOLD

        fast = sum(closes[-FAST_N:]) / FAST_N
        # No trading until the slow MA is a full window: with a partial
        # window the averages are too short and noise crossovers churn the
        # account in a flat market.
        if n < SLOW_N:
            return HOLD
        slow = sum(closes[-SLOW_N:]) / SLOW_N

        # --- global circuit breaker: holdings 5% under their peak -> exit all
        holdings = self.total_holdings()
        if holdings > self.peak_holdings:
            self.peak_holdings = holdings
        if st.held and holdings < self.peak_holdings * (1.0 - GUARD_DROP):
            return self._sell(st, asset, t, holdings)

        if st.held:
            # --- exits
            if fast < slow:
                return self._sell(st, asset, t, holdings)
            if close_f < slow * (1.0 - SLOW_EXIT_DROP):
                return self._sell(st, asset, t, holdings)
            if close_f < st.peak * (1.0 - TRAIL_DROP):
                return self._sell(st, asset, t, holdings)
            if close_f < st.entry * (1.0 - STOP_DROP):
                return self._sell(st, asset, t, holdings)
            return HOLD

        # --- entries (not holding)
        if st.pending is not None:
            return HOLD  # an order is already waiting to fill
        if t < st.cooldown_until:
            return HOLD
        if not (fast > slow * (1.0 + FAST_SLOW_MARGIN) and close_f > slow):
            return HOLD
        if n >= MOM_N:
            mom = close_f / closes[-MOM_N] - 1.0
            if mom < MOM_MIN:
                return HOLD
        if n >= MOM12_N:
            # Both horizons must agree: a 6h pop that the 12h trend does
            # not confirm is usually noise (RAY's flat-period excursions).
            mom12 = close_f / closes[-MOM12_N] - 1.0
            if mom12 < MOM12_MIN:
                return HOLD
        if n >= TREND_N:
            if close_f < closes[-TREND_N]:
                return HOLD
        elif n >= MOM_N:
            if close_f < closes[0]:
                return HOLD
        # Size check against the simulated balance: never commit BTC we do
        # not have (pending buys reserve their spend).
        spend = (holdings * BUY_PCT) // 100
        reserved = 0
        for other in self.assets.values():
            if other.pending is not None and other.pending[0] == "buy":
                reserved += other.pending[2]
        if spend > self.balance - reserved:
            return HOLD
        st.pending = ("buy", t, spend)
        st.entry = close_f
        st.peak = close_f
        return {"action": "buy", "pct": BUY_PCT}

    def _sell(self, st, asset, t, holdings):
        """Sell the whole position. The engine caps the sale at what is held,
        so pct 100 always closes it."""
        if st.qty <= 0 and st.pending is None:
            return HOLD
        pending_sell = 0
        if st.pending is not None and st.pending[0] == "sell":
            return HOLD  # a sell is already waiting to fill
        # Quantity the engine would sell for pct 100, capped at what is held
        # (minus nothing pending, checked above).
        qty = st.qty
        if qty <= 0:
            return HOLD
        st.pending = ("sell", t, qty)
        st.cooldown_until = t + COOLDOWN_STEPS * STEP_MS
        return {"action": "sell", "pct": 100}


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
