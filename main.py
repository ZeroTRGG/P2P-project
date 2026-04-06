#!/usr/bin/env python3
import argparse
import time
import sys
from datetime import datetime

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.columns import Columns
from rich.text import Text
from rich import box
from rich.live import Live
from rich.layout import Layout

import exchanges
import analyzer
from config import (
    PAYMENT_FILTERS, MIN_SPREAD_PCT, REFRESH_INTERVAL,
    TRADE_SIZES, TRANSFER_FEE_USDT, ASSET, FIAT,
)

console = Console(width=200)

PAYMENT_PRESETS = {
    "pravex":   {"binance": ["PravexBank"],      "bybit": ["64"]},
    "mono":     {"binance": ["Monobank"],         "bybit": ["75"]},
    "privat":   {"binance": ["PrivatBank"],       "bybit": ["28"]},
    "oschadbank":{"binance":["OschadBank"],       "bybit": ["185"]},
    "pumb":     {"binance": ["PUMB"],             "bybit": ["60"]},
    "all":      {"binance": [],                   "bybit": []},
}


def make_ads_table(ads: list[dict], title: str, side: str) -> Table:
    color = "green" if side == "BUY" else "red"
    t = Table(title=title, box=box.SIMPLE_HEAVY, border_style=color,
              title_style=f"bold {color}", show_lines=False, expand=True)
    t.add_column("#",           style="dim",            width=3,  no_wrap=True)
    t.add_column("Exchange",    style="cyan",            width=8,  no_wrap=True)
    t.add_column("Price UAH",   style=f"bold {color}",  width=10, justify="right", no_wrap=True)
    t.add_column("Available",   justify="right",         width=12, no_wrap=True)
    t.add_column("Min–Max UAH", justify="right",         width=22, no_wrap=True)
    t.add_column("Trader",      width=16,                no_wrap=True)
    t.add_column("Orders",      justify="right",         width=7,  no_wrap=True)
    t.add_column("Compl.",      justify="right",         width=7,  no_wrap=True)
    t.add_column("Fill",        width=8,                 no_wrap=True)
    t.add_column("Methods",     min_width=20)

    for i, ad in enumerate(ads[:10], 1):
        price_str = f"{ad['price']:.2f}"
        avail_str = f"{ad['available']:,.1f} U"
        limit_str = f"{ad['min_uah']:,.0f} – {ad['max_uah']:,.0f}"
        comp = ad["completion"]
        comp_style = "green" if comp >= 95 else ("yellow" if comp >= 85 else "red")
        methods = ", ".join(ad["payments"][:2])
        if len(ad["payments"]) > 2:
            methods += f" +{len(ad['payments'])-2}"
        t.add_row(
            str(i),
            ad["exchange"],
            price_str,
            avail_str,
            limit_str,
            ad["trader"][:16],
            str(ad["orders"]),
            Text(f"{comp:.1f}%", style=comp_style),
            ad["avg_time"],
            methods,
        )
    return t


def make_opportunity_panel(opp: analyzer.Opportunity, amount: float) -> Panel:
    profit = opp.profit_for(amount)
    color = "green" if profit > 0 else "red"

    lines = [
        f"[bold]Route:[/bold]  [cyan]{opp.route}[/cyan]",
        f"[bold]Buy  :[/bold]  [green]{opp.buy_ad['price']:.2f} UAH[/green]  "
        f"@ {opp.buy_ad['exchange']} — {opp.buy_ad['trader']}",
        f"[bold]Sell :[/bold]  [red]{opp.sell_ad['price']:.2f} UAH[/red]  "
        f"@ {opp.sell_ad['exchange']} — {opp.sell_ad['trader']}",
        f"[bold]Spread:[/bold] [bold {color}]{opp.spread_pct:+.2f}%[/bold {color}]  "
        f"(net after fees: [bold {color}]{opp.net_pct:+.2f}%[/bold {color}])",
        f"[bold]Max liquidity:[/bold] {opp.max_trade_usdt:,.1f} USDT",
        "",
    ]

    profit_rows = analyzer.profit_table(opp)
    lines.append("[bold]Profit simulation:[/bold]")
    lines.append(f"  {'Size':>7}  {'Cost (UAH)':>12}  {'Recv (UAH)':>12}  "
                 f"{'Profit UAH':>12}  {'ROI':>7}")
    lines.append("  " + "─" * 60)
    for row in profit_rows:
        p_color = "green" if row["profit_uah"] > 0 else "red"
        lines.append(
            f"  {row['size_usdt']:>6} U  "
            f"{row['cost_uah']:>12,.0f}  "
            f"{row['recv_uah']:>12,.0f}  "
            f"[{p_color}]{row['profit_uah']:>+12,.0f}[/{p_color}]  "
            f"[{p_color}]{row['roi_pct']:>+6.2f}%[/{p_color}]"
        )

    return Panel(
        "\n".join(lines),
        title=f"[bold yellow]BEST OPPORTUNITY[/bold yellow]",
        border_style="yellow",
        padding=(0, 2),
    )


def make_cycle_panel(opp: analyzer.Opportunity, amount: float) -> Panel:
    steps = analyzer.cycle_steps(opp, amount)
    return Panel(
        "\n".join(steps),
        title=f"[bold cyan]FULL CYCLE INSTRUCTIONS  ({amount:,.0f} USDT)[/bold cyan]",
        border_style="cyan",
        padding=(0, 2),
    )


def make_spreads_table(buy_ads: list[dict], sell_ads: list[dict]) -> Table:
    t = Table(title="Intra-Exchange Spreads", box=box.SIMPLE, title_style="bold magenta")
    t.add_column("Exchange", style="cyan")
    t.add_column("Best Buy", justify="right")
    t.add_column("Best Sell", justify="right")
    t.add_column("Spread %", justify="right")

    for exch in ("Binance", "Bybit"):
        buys  = [a for a in buy_ads  if a["exchange"] == exch]
        sells = [a for a in sell_ads if a["exchange"] == exch]
        if buys and sells:
            bb = min(buys,  key=lambda a: a["price"])
            bs = max(sells, key=lambda a: a["price"])
            sp = (bs["price"] - bb["price"]) / bb["price"] * 100
            col = "green" if sp > 0 else "red"
            t.add_row(
                exch,
                f"{bb['price']:.2f}",
                f"{bs['price']:.2f}",
                Text(f"{sp:+.2f}%", style=col),
            )
    return t


def run_scan(args):
    ts = datetime.now().strftime("%H:%M:%S")
    console.rule(f"[dim]P2P Arbitrage Scanner  ·  {ASSET}/{FIAT}  ·  {ts}[/dim]")

    pf = PAYMENT_FILTERS.copy()
    if args.payment:
        key = args.payment.lower()
        if key in PAYMENT_PRESETS:
            pf = PAYMENT_PRESETS[key]
        else:
            console.print(f"[yellow]Unknown payment preset '{args.payment}'. "
                          f"Options: {', '.join(PAYMENT_PRESETS)}[/yellow]")

    with console.status("[bold green]Fetching P2P data…"):
        data = exchanges.fetch_all(pf)

    buy_ads  = data["buy"]
    sell_ads = data["sell"]

    if not buy_ads and not sell_ads:
        console.print("[red]No data returned from any exchange.[/red]")
        return

    if buy_ads:
        console.print(make_ads_table(buy_ads, "BUY Ads (cheapest first — you buy USDT)", "BUY"))
    if sell_ads:
        console.print(make_ads_table(sell_ads, "SELL Ads (highest first — you sell USDT)", "SELL"))

    console.print(make_spreads_table(buy_ads, sell_ads))

    opp = analyzer.best_opportunity(buy_ads, sell_ads)
    if not opp:
        console.print("[yellow]No profitable spread found.[/yellow]")
        return

    min_sp = args.min_spread if args.min_spread is not None else MIN_SPREAD_PCT
    if opp.net_pct < min_sp:
        console.print(
            f"[yellow]Best spread {opp.net_pct:+.2f}% is below threshold {min_sp:+.2f}%.[/yellow]"
        )

    amount = args.amount or 1000.0
    console.print(make_opportunity_panel(opp, amount))
    console.print(make_cycle_panel(opp, amount))

    if args.all:
        all_opps = analyzer.find_opportunities(buy_ads, sell_ads)
        if len(all_opps) > 1:
            t = Table(title="All Opportunities", box=box.SIMPLE)
            t.add_column("#")
            t.add_column("Route", style="cyan")
            t.add_column("Buy @", justify="right")
            t.add_column("Sell @", justify="right")
            t.add_column("Spread", justify="right")
            t.add_column("Net %", justify="right")
            t.add_column("Max USDT", justify="right")
            for i, o in enumerate(all_opps[:20], 1):
                col = "green" if o.net_pct > 0 else "red"
                t.add_row(
                    str(i), o.route,
                    f"{o.buy_ad['price']:.2f}",
                    f"{o.sell_ad['price']:.2f}",
                    f"{o.spread_pct:+.2f}%",
                    Text(f"{o.net_pct:+.2f}%", style=col),
                    f"{o.max_trade_usdt:,.0f}",
                )
            console.print(t)


def main():
    parser = argparse.ArgumentParser(
        description="P2P Arbitrage Scanner — USDT/UAH"
    )
    parser.add_argument("--monitor",    action="store_true",
                        help="Continuously refresh (every 30 s)")
    parser.add_argument("--interval",   type=int, default=REFRESH_INTERVAL,
                        help=f"Refresh interval in seconds (default {REFRESH_INTERVAL})")
    parser.add_argument("--amount",     type=float, default=1000.0,
                        help="Trade size in USDT for cycle calculation (default 1000)")
    parser.add_argument("--min-spread", type=float, dest="min_spread",
                        help="Min net spread %% to highlight (default 0.5)")
    parser.add_argument("--payment",    type=str,
                        help=f"Payment method preset: {', '.join(PAYMENT_PRESETS)}")
    parser.add_argument("--all",        action="store_true",
                        help="Show all profitable opportunities, not just the best")
    parser.add_argument("--trade",      action="store_true",
                        help="Execute the full automated buy→transfer→sell cycle")
    parser.add_argument("--dry-run",    action="store_true", dest="dry_run",
                        help="Simulate --trade flow without placing real orders")
    args = parser.parse_args()

    if args.trade or args.dry_run:
        from trader import run_trade
        pf = PAYMENT_FILTERS.copy()
        if args.payment:
            key = args.payment.lower()
            if key in PAYMENT_PRESETS:
                pf = PAYMENT_PRESETS[key]
        run_trade(
            payment_filters=pf,
            amount_usdt=args.amount or 1000.0,
            min_spread=args.min_spread,
            dry_run=args.dry_run,
        )
        return

    if args.monitor:
        console.print(f"[bold green]Monitor mode — refresh every {args.interval}s. "
                      f"Press Ctrl+C to stop.[/bold green]")
        try:
            while True:
                run_scan(args)
                console.print(f"\n[dim]Next refresh in {args.interval}s…[/dim]\n")
                time.sleep(args.interval)
        except KeyboardInterrupt:
            console.print("\n[yellow]Stopped.[/yellow]")
    else:
        run_scan(args)


if __name__ == "__main__":
    main()
