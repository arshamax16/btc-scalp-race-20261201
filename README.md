# BTC Scalp Bot — 4-hour race on 1-minute bars

[![make.fun](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/arshamax16/btc-scalp-race-20261201/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/arshamax16/btc-scalp-race-20261201/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000)

Paper-trades cbBTC/USDC, long only, from 1,000 USDC, on the make.fun
scalp race "BTC scalp race on 1-minute bars: race a trading bot live for
4 hours" (https://make.fun/bounty/btc-race-4h-20261201-1000).

The bot reads one closed 1-minute bar at a time and answers with buy and
sell orders; every order fills at the next bar's open. It runs on Python
3.13, standard library only, no network, no wall clock — the same bars
always produce the same orders.

## Strategy

- **Core holding ($700).** On the first confirmed dip — close at least
  20 bps under the 15-bar high, with a rebound of at least 8 bps off the
  15-bar low — buy 700 USDC of cbBTC once and hold it to the end of the
  window. This rides the window's overall drift.
- **Scalp lots ($120, max 3 open).** A lot opens on a small confirmed dip
  (close at least 8 bps under the 15-bar high, rebound at least 3 bps off
  the 15-bar low) and closes at +120 bps, −50 bps, or after 50 bars.
- **Filler lots ($120).** If fifteen bars pass with no scalp entry and a
  slot is free, buy one $120 lot anyway so the bot keeps trading through
  quiet stretches. A filler closes at ±25 bps or after 12 bars. This is
  what guarantees the race's 20-trade minimum (every filled order is at
  least 100 USDC) even when the market goes flat.

## Dev-window result (frozen 24h window in the kit, local grade)

- Net PnL **+$11.27**, 161 trades, max drawdown 3.5%, fees $8.34
  (offline simulation: +$11.33, same 161 trades and drawdown).
- Every 240-bar block of the dev window makes at least 24 trades, above
  the race's 20-trade minimum.
