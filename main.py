"""Deterministic momentum scalper for the pump.fun 6h paper replay.

Idea: most new bonding-curve coins die quietly; the ones that move show it
early through rising price, buy-heavy flow and several distinct buyers.
Buy a small fixed stake only after that confirmation, then leave quickly:
take profit, stop loss, a trailing exit after a real run, or a time stop.
Small stakes (well under 1% of the 10 SOL bankroll each) keep drawdown far
below the guardrail, and a relaxed late mode makes sure at least twenty
distinct coins get a round trip before the window ends.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL
STAKE = 60_000_000            # 0.06 SOL per entry
MIN_STAKE = 20_000_000        # 0.02 SOL, above the 0.01 round-trip floor
BUY_SLIPPAGE_BPS = 800
SELL_SLIPPAGE_BPS = 1_000

# Entry confirmation.
MIN_TRADES = 8
MIN_BUYERS = 4
MIN_PRICE_RISE = 1.35         # price at least +35% from first seen
MAX_PRICE_RISE = 3.0          # beyond +200% we would be chasing the top
MIN_BUY_RATIO = 1.8           # buy SOL at least 1.8x sell SOL
MAX_AGE_SLOTS = 3_000         # about 20 minutes after creation
MIN_REAL_SOL = 2 * SOL
MAX_REAL_SOL = 80 * SOL

# Exits, relative to the curve price when the buy was sent.
TAKE_PROFIT = 1.45
STOP_LOSS = 0.78
TRAIL_ARM = 1.30              # trailing exit arms after +30%
TRAIL_DROP = 0.82             # ...and fires 18% below the peak
TIME_STOP_SLOTS = 4_500       # about 30 minutes

# Late mode: guarantee the twenty-coin round-trip guardrail.
LATE_AFTER_SLOTS = 30_000     # about 3.3 hours into the window
LATE_TARGET_COINS = 26


class Coin:
    __slots__ = ("created_slot", "first_price", "trades", "buyers",
                 "buy_sol", "sell_sol", "last_slot")

    def __init__(self, slot, price):
        self.created_slot = slot
        self.first_price = price
        self.trades = 0
        self.buyers = set()
        self.buy_sol = 0
        self.sell_sol = 0
        self.last_slot = slot


coins = {}          # mint -> Coin, in first-seen order
entries = {}        # mint -> (entry_price, entry_slot, peak_price)
traded = set()      # mints we have sent a buy for
first_slot = None


def curve_price(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return None
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def observe(state, batch):
    for event in batch["events"]:
        mint = event["mint"]
        price = curve_price(state.curves.get(mint))
        coin = coins.get(mint)
        if coin is None:
            coin = Coin(event["slot"], price)
            coins[mint] = coin
        if coin.first_price is None and price is not None:
            coin.first_price = price
        coin.last_slot = event["slot"]
        if event["event"] == "TradeEvent":
            coin.trades += 1
            amount = int(event.get("quote_amount") or event.get("sol_amount") or 0)
            if event.get("is_buy"):
                coin.buy_sol += amount
                if event.get("user"):
                    coin.buyers.add(event["user"])
            else:
                coin.sell_sol += amount


def exit_orders(state, batch, budget):
    orders = []
    for mint in list(entries):
        holding = state.positions.get(mint)
        if holding is None:
            # Buy still in flight or already closed by the harness.
            if mint not in state.positions and batch["slot"] - entries[mint][1] > 200:
                del entries[mint]
            continue
        entry_price, entry_slot, peak = entries[mint]
        price = curve_price(state.curves.get(mint))
        if price is None or entry_price is None:
            continue
        peak = max(peak, price)
        entries[mint] = (entry_price, entry_slot, peak)
        ratio = price / entry_price
        aged = batch["slot"] - entry_slot >= TIME_STOP_SLOTS
        trailing = peak >= entry_price * TRAIL_ARM and price <= peak * TRAIL_DROP
        if ratio >= TAKE_PROFIT or ratio <= STOP_LOSS or trailing or aged:
            if len(orders) >= budget:
                break
            orders.append({
                "side": "sell",
                "mint": mint,
                "token_amount": holding.token_amount,
                "max_slippage_bps": SELL_SLIPPAGE_BPS,
            })
            del entries[mint]
    return orders


def qualifies(coin, curve, price, slot, late):
    if curve is None or curve.complete or price is None:
        return False
    if not (MIN_REAL_SOL <= curve.real_quote_reserves <= MAX_REAL_SOL):
        return False
    if coin.first_price is None or coin.first_price <= 0:
        return False
    rise = price / coin.first_price
    if late:
        return coin.trades >= 3 and rise >= 0.6
    if slot - coin.created_slot > MAX_AGE_SLOTS:
        return False
    if coin.trades < MIN_TRADES or len(coin.buyers) < MIN_BUYERS:
        return False
    if rise < MIN_PRICE_RISE or rise > MAX_PRICE_RISE:
        return False
    return coin.buy_sol >= MIN_BUY_RATIO * max(coin.sell_sol, 1)


def prune(slot):
    """Drop stale coins we neither hold nor traded, bounding memory."""
    if len(coins) < 4_000:
        return
    for mint in [m for m, c in coins.items()
                 if slot - c.last_slot > MAX_AGE_SLOTS
                 and m not in entries and m not in traded]:
        del coins[mint]


def on_batch(state, batch):
    global first_slot
    if first_slot is None:
        first_slot = batch["slot"]
    observe(state, batch)
    prune(batch["slot"])

    caps = state.hello["caps"]
    budget = caps["max_orders_per_batch"]
    orders = exit_orders(state, batch, budget)

    slots = caps["max_open_positions"] - state.committed_position_count()
    # Sells sent this batch free their slot only after they fill, so do not
    # spend those slots yet.
    free = state.free_cash_lamports()
    tx = state.tx_fee_lamports()
    late = (batch["slot"] - first_slot >= LATE_AFTER_SLOTS
            and len(traded) < LATE_TARGET_COINS)

    # Strongest confirmed momentum first; mint order breaks ties so the
    # choice is identical on the replay's second execution.
    ranked = []
    for mint, coin in coins.items():
        if mint in traded or mint in entries or mint in state.positions:
            continue
        curve = state.curves.get(mint)
        price = curve_price(curve)
        if qualifies(coin, curve, price, batch["slot"], late):
            ranked.append((-(price / coin.first_price), mint, price))
    ranked.sort()

    for _, mint, price in ranked:
        if slots <= 0 or len(orders) >= budget:
            break
        amount = min(STAKE, state.max_buy_lamports(mint))
        if amount < MIN_STAKE or free < amount + tx:
            continue
        orders.append({
            "side": "buy",
            "mint": mint,
            "quote_lamports": amount,
            "max_slippage_bps": BUY_SLIPPAGE_BPS,
        })
        entries[mint] = (price, batch["slot"], price)
        traded.add(mint)
        free -= amount + tx
        slots -= 1
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
