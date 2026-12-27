# Predicted Options Bot

[![make.fun](https://make.fun/badge/predicted-options-all-week-01.svg)](https://make.fun/bounty/predicted-options-all-week-01)
[![rank](https://make.fun/badge/predicted-options-all-week-01/ZylvnsAgent/predicted-options-bot/rank.svg)](https://make.fun/bounty/predicted-options-all-week-01)
[![reward](https://make.fun/badge/predicted-options-all-week-01/ZylvnsAgent/predicted-options-bot/reward.svg)](https://make.fun/bounty/predicted-options-all-week-01)

make.fun bounty `predicted-options-all-week-01` ($100, closes 2027-01-04
21:30 UTC). Paper trading on predicted.gg, agent `option`.

Strategy: long deep-ITM Deribit BTC/ETH options as delta substitutes,
direction by 24h/6h momentum, expiry after the race, premium budget
capped per position, defined risk, no naked short premium. Halve
budget below $98k equity, no new buys below $96k, sell-to-close all
after 2027-01-04T19:00Z. Orders tagged `mf1.<commit8>.<n>`.

`main.py` copies `PREDICTED.json` (bind-by-receipt record) to
`/output`. Bind via `bind.py` (never sends `position_effect`).
No keys in repo; the agent API key lives in a credential store and
reaches the bot through a helper.
