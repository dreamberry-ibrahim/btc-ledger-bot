# btc-ledger-bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/dreamberry-ibrahim/btc-ledger-bot/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/dreamberry-ibrahim/btc-ledger-bot/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A deterministic, standard-library-only Python trading bot for the BTC Ledger replay. It trades ETH, SOL and RAY against BTC on 15-minute candles, following per-asset EMA trends with selective entries, and guards the equity curve: because the score is final BTC × (1 − worst drawdown), it shrinks position sizes as equity slips from its peak and stops opening new positions in a deep drawdown. It keeps an exact integer ledger of its own fills, so the sizes it asks for are the sizes it means. See STRATEGY.md for the full decision rules.

## Run it

```sh
python3 main.py < candles.ndjson
```

One JSON candle per line on stdin; the bot answers each line with exactly one decision line on stdout (`{"action":"hold"}`, `{"action":"buy","pct":N}` or `{"action":"sell","pct":N}`) and exits at end of input.

---

<sub>Entered on [make.fun](https://make.fun/?ref=rtdxy5yk&utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>
