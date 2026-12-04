# BTC Ledger bot: trend-following with an equity drawdown guard, in Python 3.13 with the standard library only.
#
# The protocol (agent-fun/btc-ledger/v1), one JSON object per line each way, nothing else on either stream:
#   - In: one closed 15-minute candle per line, quoted in BTC:
#       {"asset":"ETH","t":<close, ms since the epoch>,"open":"...","high":"...","low":"...","close":"...","volume":"0"}
#     Prices are decimal integer strings in pBTC (10^-12 BTC) per whole unit; volume is always "0".
#   - Out: exactly one decision per input line, for that line's asset, written and flushed before the next line
#     is read: {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}  (N a whole number 20..100).
#     Any other answer counts as a hold.
#
# The bot keeps an exact integer ledger of its own account (BTC balance, per-asset quantities, pending orders),
# mirroring the replay's fill rules, so the sizes it asks for are the sizes it means, and so it can watch its own
# equity curve: the score is final BTC x (1 - worst drawdown), so the bot shrinks its position sizes as its
# equity slips from its peak and stops opening new positions in a deep drawdown.
#
# Laid out like an entrant's repository: the grader runs `python3 -P -s /bot/main.py` with this directory at /bot.

import json
import sys

STEP_MS = 15 * 60_000
START_PBTC = 1_000_000_000_000
FEE_NUM = 9970  # a fill keeps 9970/10000 of the moved value; 0.3% is the fee
FEE_DEN = 10_000
UNIT = 10 ** 12  # quantities are counted in 10^-12 units of the asset
HOLD = {"action": "hold"}

# Strategy parameters (see STRATEGY.md). Signals are computed on closes only.
EMA_FAST = 8            # fast EMA span, in candles
EMA_SLOW = 32           # slow EMA span, in candles
ENTRY_MARGIN = 0.004   # fast EMA must beat slow EMA by this fraction to open a position
EXIT_MARGIN = -0.0004   # fast EMA falling this far under slow EMA closes the position
STOP_LOSS = 0.035       # a position 3.5% under its fill price is closed whatever the EMAs say
COOLDOWN = 6            # candles to wait after closing a position before reopening that asset
SIZE_FULL = 35          # buy size, percent of total holdings, in a shallow drawdown
SIZE_MID = 25           # ... in a middling one
SIZE_LOW = 20           # ... in a deep one (still above the 20% minimum trade size)
DD_MID = 0.02           # drawdown where sizing steps down to SIZE_MID
DD_LOW = 0.05           # drawdown where sizing steps down to SIZE_LOW
DD_STOP = 0.08          # drawdown past which no new position is opened (exits still happen)
FORCE_STEP = 190        # if no trade has filled by this step, open one minimum position (prize eligibility)
HISTORY = 64            # closes kept per asset


def value(qty, price):
    """BTC value in pBTC of a quantity at a price, floored exactly as the replay floors it."""
    return qty * price // UNIT


class Asset:
    __slots__ = ("qty", "pending", "closes", "ema_f", "ema_s", "last_close", "entry_price",
                 "cooldown", "seen")

    def __init__(self):
        self.qty = 0            # quantity held, in 10^-12 units
        self.pending = None     # None or [side, t_decided, spend_or_amount]
        self.closes = []        # recent closes, oldest first, capped at HISTORY
        self.ema_f = None       # fast EMA of closes (float; signals only, never accounting)
        self.ema_s = None       # slow EMA of closes
        self.last_close = 0
        self.entry_price = 0    # fill price of the current position (for the stop loss)
        self.cooldown = 0
        self.seen = 0


class Bot:
    def __init__(self):
        self.balance = START_PBTC
        self.assets = {}
        self.equity = START_PBTC
        self.peak = START_PBTC
        self.trades = 0         # filled trades of our own
        self.step = 0           # lines answered so far, // 3 is a rough step count
        self.forced_done = False

    # -- account ------------------------------------------------------------
    def asset(self, name):
        a = self.assets.get(name)
        if a is None:
            a = self.assets[name] = Asset()
        return a

    def total_holdings(self):
        e = self.balance
        for a in self.assets.values():
            if a.qty and a.last_close:
                e += value(a.qty, a.last_close)
        return e

    def reserved(self):
        """BTC spoken for by buy orders still waiting to fill."""
        r = 0
        for a in self.assets.values():
            if a.pending is not None and a.pending[0] == "buy":
                r += a.pending[2]
        return r

    def drawdown(self):
        if self.peak <= 0:
            return 0.0
        return (self.peak - self.equity) / self.peak

    # -- fills ----------------------------------------------------------------
    def apply_fill(self, a, open_price):
        """Apply this asset's pending order at this candle's open, with the replay's exact integer math."""
        side, _t, amount = a.pending
        a.pending = None
        if side == "buy":
            spend = amount
            qty = (spend * FEE_NUM // FEE_DEN) * UNIT // open_price
            if qty > 0:
                self.balance -= spend
                a.qty += qty
                a.entry_price = open_price
                self.trades += 1
        else:
            qty = amount if amount < a.qty else a.qty
            if qty > 0:
                proceeds = value(qty, open_price) * FEE_NUM // FEE_DEN
                self.balance += proceeds
                a.qty -= qty
                self.trades += 1
                if a.qty == 0:
                    a.cooldown = COOLDOWN
                    a.entry_price = 0

    # -- decisions --------------------------------------------------------------
    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t = c.get("asset"), c.get("t")
        open_s, close_s = c.get("open"), c.get("close")
        if not isinstance(asset, str) or type(t) is not int:
            return HOLD
        if not (isinstance(open_s, str) and open_s.isascii() and open_s.isdigit()
                and isinstance(close_s, str) and close_s.isascii() and close_s.isdigit()):
            return HOLD
        if len(open_s) > 20 or len(close_s) > 20:
            return HOLD
        open_p, close_p = int(open_s), int(close_s)
        if open_p <= 0 or close_p <= 0:
            return HOLD
        a = self.asset(asset)
        self.step += 1

        # A pending order fills at this candle's open when this is the very next step; a later candle means the
        # order found no candle at the next step and was rejected.
        if a.pending is not None:
            if t == a.pending[1] + STEP_MS:
                self.apply_fill(a, open_p)
            else:
                a.pending = None

        # Book-keeping for signals and the equity curve.
        a.last_close = close_p
        a.seen += 1
        if a.cooldown > 0:
            a.cooldown -= 1
        a.closes.append(close_p)
        if len(a.closes) > HISTORY:
            del a.closes[0]
        kf = 2.0 / (EMA_FAST + 1)
        ks = 2.0 / (EMA_SLOW + 1)
        if a.ema_f is None:
            a.ema_f = a.ema_s = float(close_p)
        else:
            a.ema_f += (close_p - a.ema_f) * kf
            a.ema_s += (close_p - a.ema_s) * ks
        self.equity = self.total_holdings()
        if self.equity > self.peak:
            self.peak = self.equity

        # One unresolved order per asset at a time: while one is waiting to fill, hold.
        if a.pending is not None:
            return HOLD

        holding = a.qty > 0
        trend = (a.ema_f - a.ema_s) / a.ema_s if a.ema_s else 0.0

        # Exits first: a broken trend or a stop loss closes the whole position.
        if holding:
            stopped = a.entry_price > 0 and close_p * 1000 < a.entry_price * (1000 - int(STOP_LOSS * 1000))
            if trend < EXIT_MARGIN or stopped:
                e = self.equity
                amount = (e * 100 // 100) * UNIT // close_p  # a 100% sell, capped at the position by the replay
                a.pending = ["sell", t, amount]
                return {"action": "sell", "pct": 100}
            return HOLD

        # Entries: a clear uptrend, confirmed by this candle closing up, outside cooldown.
        dd = self.drawdown()
        if a.cooldown == 0 and dd < DD_STOP and trend > ENTRY_MARGIN and len(a.closes) >= 2 \
                and a.closes[-1] > a.closes[-2]:
            size = SIZE_FULL if dd < DD_MID else (SIZE_MID if dd < DD_LOW else SIZE_LOW)
            return self.buy(a, t, size)

        # Prize eligibility: never finish without a filled trade. Late in the window, if nothing has filled,
        # open one minimum position in whichever asset's trend is least weak.
        if not self.forced_done and self.trades == 0 and self.step >= FORCE_STEP * 3:
            self.forced_done = True
            return self.buy(a, t, 20)
        return HOLD

    def buy(self, a, t, size):
        e = self.equity
        if e <= 0:
            return HOLD
        # Clamp the size to what the unreserved BTC balance can actually fund, so the replay does not reject it.
        available = self.balance - self.reserved()
        max_pct = available * 100 // e
        if max_pct < 20:
            return HOLD
        pct = size if size < max_pct else max_pct
        spend = e * pct // 100
        if spend <= 0:
            return HOLD
        a.pending = ["buy", t, spend]
        return {"action": "buy", "pct": pct}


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
