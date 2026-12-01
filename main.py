"""BTC scalp bot for make.fun btc-race-4h-20261201-1000.

Long-only cbBTC/USDC paper trading on 1-minute bars. The harness sends one
closed bar per batch and this bot answers with buy and sell orders; every
order fills at the next bar's open. Python 3.13 standard library only: no
network, no wall clock, no files, no randomness -- the same bars always
produce the same orders.

Strategy (parameters tuned on the kit's frozen 24h dev window):
  * Core $700: buy once on the first confirmed dip and hold to the end of
    the window, riding the window's overall drift.
  * Scalp lots $120 (at most 3 open): buy on a small confirmed dip, exit at
    +120 bps, -50 bps, or after 50 bars.
  * Filler lots $120: if 15 bars pass with no scalp entry and a slot is
    free, buy one anyway, so the bot keeps trading through flat stretches
    (exit at +-25 bps or after 12 bars). The fillers are what guarantees
    the race's 20-trade minimum.
A dip is confirmed when the latest close sits at least DIP bps under the
15-bar high and has rebounded at least REB bps off the 15-bar low.
"""
import json
import sys

SYMBOL = "CBBTC"
BPS = 10000
QUOTE_SCALE = 6
PRICE_SCALE = 5
QTY_SCALE = 8
START_CASH = 1000000000

CORE_USD = 700000000
LOT_USD = 120000000
MAX_LOTS = 3
WIN = 15
CORE_DIP = 20
CORE_REB = 8
DIP = 8
REB = 3
TP = 120
SL = 50
HOLD = 50
FILLER_GAP = 15
FILLER_TP = 25
FILLER_SL = 25
FILLER_HOLD = 12
MIN_PIECE_VALUE = 110000000
MAX_SLIPPAGE_BPS = 10000
MIN_BARS = 30


def value(qty, price):
    return qty * price * 10 ** QUOTE_SCALE // 10 ** (QTY_SCALE + PRICE_SCALE)


def main():
    closes = []
    lots = []
    pending = {}
    sell_of = {}
    next_buy = 1
    next_lot = 1
    last_entry = -1000000000
    max_orders = 16
    warmup = 0
    cash = START_CASH

    def send(seq, orders):
        line = json.dumps({"type": "reply", "seq": seq, "orders": orders},
                          separators=(",", ":"))
        sys.stdout.write(line + "\n")
        sys.stdout.flush()

    def buy_order(notional):
        nonlocal next_buy
        cid = "b%d" % next_buy
        next_buy += 1
        return {"side": "buy", "client_id": cid, "symbol": SYMBOL,
                "notional_quote_units": str(notional),
                "max_slippage_bps": MAX_SLIPPAGE_BPS}, cid

    def sell_orders(lot, price):
        nonlocal next_lot
        orders = []
        qty = lot["qty"]
        total = value(qty, price)
        pieces = total // MIN_PIECE_VALUE
        if pieces < 1:
            pieces = 1
        if pieces > 8:
            pieces = 8
        per = qty // pieces
        for i in range(pieces):
            q = per if i < pieces - 1 else qty - per * (pieces - 1)
            if q <= 0:
                continue
            cid = "s%d-%d" % (lot["id"], i)
            sell_of[cid] = lot["id"]
            orders.append({"side": "sell", "client_id": cid, "symbol": SYMBOL,
                           "qty": str(q),
                           "max_slippage_bps": MAX_SLIPPAGE_BPS})
        return orders

    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            max_orders = int(msg["caps"]["max_orders_per_bar"])
            warmup = int(msg.get("warmup_bars") or 0)
            continue
        if kind == "done":
            return
        if kind != "batch":
            continue
        seq = int(msg["seq"])
        for bar in msg.get("bars", []):
            if bar.get("symbol") == SYMBOL:
                closes.append(int(bar["c"]))
        for fill in msg.get("fills", []):
            cid = fill.get("client_id")
            if fill.get("status") != "filled":
                pending.pop(cid, None)
                lot_id = sell_of.pop(cid, None)
                if lot_id is not None:
                    for lot in lots:
                        if lot["id"] == lot_id:
                            lot["closing"] = False
                continue
            if fill.get("side") == "buy":
                kind2 = pending.pop(cid, None)
                if kind2 is None:
                    continue
                lots.append({"id": next_lot, "qty": int(fill["qty"]),
                             "entry": int(fill["price"]), "bar": seq,
                             "core": kind2 == "core",
                             "filler": kind2 == "filler",
                             "closing": False})
                next_lot += 1
            elif fill.get("side") == "sell":
                lot_id = sell_of.pop(cid, None)
                if lot_id is None:
                    continue
                got = int(fill["qty"])
                for lot in list(lots):
                    if lot["id"] == lot_id:
                        lot["qty"] -= got
                        if lot["qty"] <= 0:
                            lots.remove(lot)
                        break
        account = msg.get("account") or {}
        if "cash_quote_units" in account:
            cash = int(account["cash_quote_units"])

        orders = []
        if seq >= warmup and seq >= MIN_BARS and len(closes) >= WIN:
            window = closes[-WIN:]
            close = closes[-1]
            high = max(window)
            low = min(window)
            dip_bps = (high - close) * BPS // high
            reb_bps = (close - low) * BPS // low
            for lot in list(lots):
                if lot["core"] or lot["closing"]:
                    continue
                change = (close - lot["entry"]) * BPS // lot["entry"]
                if lot["filler"]:
                    take, stop, hold = FILLER_TP, FILLER_SL, FILLER_HOLD
                else:
                    take, stop, hold = TP, SL, HOLD
                if change >= take or change <= -stop or seq - lot["bar"] >= hold:
                    orders.extend(sell_orders(lot, close))
                    lot["closing"] = True
            core_held = any(lot["core"] for lot in lots)
            core_coming = any(v == "core" for v in pending.values())
            scalp_open = sum(1 for lot in lots if not lot["core"])
            scalp_coming = sum(1 for v in pending.values() if v != "core")
            spent = 0
            if (not core_held and not core_coming and cash >= CORE_USD
                    and dip_bps >= CORE_DIP and reb_bps >= CORE_REB):
                order, cid = buy_order(CORE_USD)
                orders.append(order)
                pending[cid] = "core"
                spent += CORE_USD
            elif (scalp_open + scalp_coming < MAX_LOTS
                    and dip_bps >= DIP and reb_bps >= REB
                    and cash - spent >= LOT_USD):
                order, cid = buy_order(LOT_USD)
                orders.append(order)
                pending[cid] = "scalp"
                spent += LOT_USD
                last_entry = seq
            elif (scalp_open + scalp_coming < MAX_LOTS
                    and seq - last_entry >= FILLER_GAP
                    and cash - spent >= LOT_USD):
                order, cid = buy_order(LOT_USD)
                orders.append(order)
                pending[cid] = "filler"
                spent += LOT_USD
                last_entry = seq
        send(seq, orders[:max_orders])
    return


if __name__ == "__main__":
    main()
