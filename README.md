# Pump Momentum Scalper

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/Capybaraooz/pump-momentum-scalper-dec15/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/Capybaraooz/pump-momentum-scalper-dec15/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)

Deterministic paper-trading bot for make.fun's pump.fun 6-hour replay
(`pumpfun-forward-6h`, ranked by net PnL). Paper money only.

## Strategy

Most new bonding-curve coins die quietly. The ones that move show it early:
rising curve price, buy-heavy flow, and several distinct buyers. This bot
waits for that confirmation before spending anything:

- **Entry** — within about 20 minutes of creation, at least 8 trades from
  at least 4 distinct buyers, buy volume at least 1.8x sell volume, price
  up 35%–200% from first seen, and 2–80 SOL of real quote reserves.
  Stake is 0.06 SOL (capped by the harness size cap, minimum 0.02 SOL).
- **Exits** — take profit at +45%, stop loss at -22%, a trailing exit
  18% below the peak once the trade has been up 30%, or a roughly
  30-minute time stop. Positions are always sold whole.
- **Guardrails** — at most 5 open positions (harness cap), tiny stakes
  relative to the 10 SOL bankroll keep drawdown small, and a relaxed
  late mode after about 3.3 hours ensures at least twenty distinct coins
  get a round trip.
- **Determinism** — no clock, environment, or randomness; ties break by
  mint address, so both replay executions produce identical orders.

## Layout

- `main.py` — the bot (Python 3.13, standard library only)
- `vendor/makefun_bot.py` — the make.fun replay protocol shim from the kit
- `screenshot.png` — strategy summary card

Entry for: https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815
