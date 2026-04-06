from dataclasses import dataclass
from config import TRANSFER_FEE_USDT, TRANSFER_NETWORK, TRADE_SIZES


@dataclass
class Opportunity:
    buy_ad:       dict
    sell_ad:      dict
    spread_pct:   float
    net_pct:      float
    same_exchange: bool

    def profit_for(self, amount_usdt: float) -> float:
        fee_impact_uah = TRANSFER_FEE_USDT * self.buy_ad["price"] if not self.same_exchange else 0
        gross_uah = (self.sell_ad["price"] - self.buy_ad["price"]) * amount_usdt
        return gross_uah - fee_impact_uah

    def is_profitable(self, amount_usdt: float = 1000) -> bool:
        return self.profit_for(amount_usdt) > 0

    @property
    def route(self) -> str:
        b = self.buy_ad["exchange"]
        s = self.sell_ad["exchange"]
        return f"{b} → {s}" if b != s else f"{b} (intra)"

    @property
    def max_trade_usdt(self) -> float:
        return min(self.buy_ad["available"], self.sell_ad["available"])


def find_opportunities(buy_ads: list[dict], sell_ads: list[dict]) -> list[Opportunity]:
    results = []
    for buy in buy_ads:
        for sell in sell_ads:
            if sell["price"] <= buy["price"]:
                continue
            spread = (sell["price"] - buy["price"]) / buy["price"] * 100
            same = buy["exchange"] == sell["exchange"]
            fee_uah = TRANSFER_FEE_USDT * buy["price"] if not same else 0
            net = spread - (fee_uah / (buy["price"] * 1000) * 100)
            results.append(Opportunity(
                buy_ad=buy,
                sell_ad=sell,
                spread_pct=round(spread, 2),
                net_pct=round(net, 2),
                same_exchange=same,
            ))
    results.sort(key=lambda o: o.net_pct, reverse=True)
    return results


def best_opportunity(buy_ads: list[dict], sell_ads: list[dict]) -> Opportunity | None:
    ops = find_opportunities(buy_ads, sell_ads)
    return ops[0] if ops else None


def intra_exchange_spread(buy_ads: list[dict], sell_ads: list[dict], exchange: str) -> float | None:
    buys = [a for a in buy_ads if a["exchange"] == exchange]
    sells = [a for a in sell_ads if a["exchange"] == exchange]
    if not buys or not sells:
        return None
    best_buy = min(buys, key=lambda a: a["price"])
    best_sell = max(sells, key=lambda a: a["price"])
    if best_sell["price"] <= best_buy["price"]:
        return None
    return round((best_sell["price"] - best_buy["price"]) / best_buy["price"] * 100, 2)


def profit_table(opp: Opportunity) -> list[dict]:
    rows = []
    for size in TRADE_SIZES:
        profit_uah = opp.profit_for(size)
        profit_usdt = profit_uah / opp.sell_ad["price"]
        rows.append({
            "size_usdt": size,
            "cost_uah":  round(size * opp.buy_ad["price"], 2),
            "recv_uah":  round(size * opp.sell_ad["price"], 2),
            "profit_uah": round(profit_uah, 2),
            "profit_usdt": round(profit_usdt, 2),
            "roi_pct":   round(profit_uah / (size * opp.buy_ad["price"]) * 100, 3),
        })
    return rows


def cycle_steps(opp: Opportunity, amount_usdt: float = 1000) -> list[str]:
    b = opp.buy_ad
    s = opp.sell_ad
    cost_uah = amount_usdt * b["price"]
    fee_str = f"{TRANSFER_FEE_USDT} USDT" if not opp.same_exchange else "0 (same exchange)"
    profit = opp.profit_for(amount_usdt)

    steps = [
        f"STEP 1 — BUY on {b['exchange']} P2P",
        f"  Trader : {b['trader']}  ({b['orders']} orders, {b['completion']}% completion)",
        f"  Price  : {b['price']} UAH/USDT",
        f"  You pay: {cost_uah:,.0f} UAH  →  receive {amount_usdt:,.0f} USDT",
        f"  Limit  : {b['min_uah']:,.0f} – {b['max_uah']:,.0f} UAH",
        f"  Methods: {', '.join(b['payments'][:3])}",
        f"  Avg fill time: {b['avg_time']}",
        "",
    ]

    if not opp.same_exchange:
        steps += [
            f"STEP 2 — TRANSFER {amount_usdt:,.0f} USDT  ({b['exchange']} → {s['exchange']})",
            f"  Network: {TRANSFER_NETWORK} (BEP-20, fastest + lowest fee)",
            f"  Fee    : {fee_str}",
            f"  You receive on {s['exchange']}: {amount_usdt - TRANSFER_FEE_USDT:,.2f} USDT",
            "",
        ]
        sell_amount = amount_usdt - TRANSFER_FEE_USDT
        step_num = 3
    else:
        sell_amount = amount_usdt
        step_num = 2

    steps += [
        f"STEP {step_num} — SELL on {s['exchange']} P2P",
        f"  Trader : {s['trader']}  ({s['orders']} orders, {s['completion']}% completion)",
        f"  Price  : {s['price']} UAH/USDT",
        f"  You sell: {sell_amount:,.2f} USDT  →  receive {sell_amount * s['price']:,.0f} UAH",
        f"  Limit  : {s['min_uah']:,.0f} – {s['max_uah']:,.0f} UAH",
        f"  Methods: {', '.join(s['payments'][:3])}",
        "",
        "─" * 55,
        f"  Capital in  : {cost_uah:,.0f} UAH",
        f"  Capital out : {sell_amount * s['price']:,.0f} UAH",
        f"  NET PROFIT  : {profit:+,.0f} UAH  ({opp.net_pct:+.2f}%)",
        "─" * 55,
    ]
    return steps
