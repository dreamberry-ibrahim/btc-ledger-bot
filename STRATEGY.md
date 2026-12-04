# Strategy

The score is **final BTC × (1 − worst drawdown)**, and every fill pays a 0.3% fee. Two
consequences drive the whole design:

1. **Trading is expensive.** A bot that reacts to every candle (the kit's momentum
   baseline: buy any up candle, sell any down candle) fills hundreds of orders and
   gives back more in fees and whipsaw losses than it makes. This bot trades rarely:
   on the practice window it fills 7 trades where the baseline fills 440.
2. **Drawdown is a multiplier, not a footnote.** Losing 20% on the way to a 20% gain
   scores worse than never trading at all. Position sizes therefore shrink as the
   bot's own equity slips from its peak, and new entries stop entirely in a deep
   drawdown.

## Signals

Per asset (ETH, SOL, RAY), the bot keeps the recent closes and two exponential moving
averages of them: a fast EMA (span 8 candles) and a slow EMA (span 32 candles). The
trend is `(ema_fast − ema_slow) / ema_slow`. EMAs are floats used only for signals;
all accounting is exact integer arithmetic in pBTC, mirroring the replay's fill
formulas, so the bot always knows its real balance, quantities and pending orders.

## Entries

A position is opened only when all of these hold:

- the trend is clearly positive: fast EMA beats slow EMA by more than **0.4%**;
- the current candle closed up (momentum confirmation);
- the asset is not in cooldown (6 candles after a position in it was closed);
- the equity drawdown is under **8%**;
- no earlier order for the asset is still waiting to fill.

The buy size, as a percent of total holdings, steps down with drawdown:

| Drawdown | Size |
|---|---|
| under 2% | 35% |
| 2–5% | 25% |
| 5–8% | 20% (the minimum trade size) |
| over 8% | no new entries |

The size is also clamped to what the unreserved BTC balance can fund, so orders are
not rejected for insufficient funds.

## Exits

A position is closed in full (sell 100%) when either:

- the trend breaks: fast EMA falls more than 0.04% under slow EMA, or
- the stop loss bites: the current close is more than 3.5% under the position's
  fill price.

## Eligibility guard

A prize requires at least one filled trade. If nothing has filled by step ~190 of
the window, the bot opens one minimum-size (20%) position so it can never finish as
a hold-only entry.

## Practice-window results (kit `grade-local`, dev dataset)

| Bot | Score (BTC) | Final BTC | Worst drawdown | Trades | Fees (BTC) |
|---|---|---|---|---|---|
| Momentum baseline (kit) | 0.6209 | 0.7880 | 21.20% | 440 | 0.2324 |
| This bot | 1.0424 | 1.0628 | 1.92% | 7 | 0.0103 |

The parameters (EMA spans 8/32, entry margin 0.4%, sizes 35/25/20) were chosen from
a coarse sweep on the practice window; neighbouring settings score in the same
range, so the entry does not depend on one razor-edge parameter set.
