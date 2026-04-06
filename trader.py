import sys
from datetime import datetime

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm

import exchanges
import analyzer
from auth import BinanceClient, BybitClient
from p2p_orders import (
    binance_create_order, binance_get_order, binance_mark_paid,
    binance_release, binance_cancel, binance_poll, binance_payment_info,
    bybit_create_order, bybit_get_order, bybit_mark_paid,
    bybit_release, bybit_cancel, bybit_poll,
)
from crypto_transfer import transfer_binance_to_bybit, transfer_bybit_to_binance
from config import TRANSFER_FEE_USDT, TRANSFER_NETWORK, MIN_SPREAD_PCT, MAX_AUTO_TRADE_USDT

console = Console(width=200)
LOG_FILE = "trade_log.txt"


def _log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")
    console.print(f"[dim]{line}[/dim]")


def _on_transfer(event: str, msg: str):
    icons = {
        "address":            "📍",
        "withdraw_initiated": "📤",
        "deposit_confirmed":  "✅",
        "waiting":            "⏳",
    }
    console.print(f"  {icons.get(event, '·')} {msg}")
    _log(f"transfer/{event}: {msg}")


def _on_order_status(status, desc: str):
    console.print(f"  → [{status}] {desc}")
    _log(f"order status: {status} — {desc}")


def _show_plan(opp: analyzer.Opportunity, amount: float):
    buy    = opp.buy_ad
    sell   = opp.sell_ad
    profit = opp.profit_for(amount)
    c      = "green" if profit > 0 else "red"
    sell_a = amount - (TRANSFER_FEE_USDT if not opp.same_exchange else 0)

    console.print(Panel(
        f"[bold]Route      :[/bold]  {opp.route}\n"
        f"[bold]Buy        :[/bold]  [green]{buy['price']:.2f} UAH[/green]"
        f"  @  {buy['exchange']}  ({buy['trader']})\n"
        f"[bold]Sell       :[/bold]  [red]{sell['price']:.2f} UAH[/red]"
        f"  @  {sell['exchange']}  ({sell['trader']})\n"
        f"[bold]Spread     :[/bold]  [{c}]{opp.net_pct:+.2f}%[/{c}]\n"
        f"[bold]Amount     :[/bold]  {amount:,.0f} USDT\n"
        f"[bold]You pay    :[/bold]  {amount * buy['price']:,.0f} UAH\n"
        f"[bold]You receive:[/bold]  {sell_a * sell['price']:,.0f} UAH\n"
        f"[bold]Net profit :[/bold]  [{c}]{profit:+,.0f} UAH  "
        f"({profit / (amount * buy['price']) * 100:+.2f}%)[/{c}]",
        title="[bold yellow]TRADE PLAN[/bold yellow]",
        border_style="yellow",
    ))


def _show_binance_payment(info: dict, ad: dict):
    methods_str = ""
    for m in info["methods"]:
        methods_str += (
            f"\n    • [bold]{m['name']}[/bold]"
            + (f"  |  account: [bold yellow]{m['account']}[/bold yellow]" if m["account"] else "")
            + (f"  |  bank: {m['bank']}" if m["bank"] else "")
            + (f"  |  name: {m['holder']}" if m["holder"] else "")
        )
    if not methods_str:
        methods_str = "\n    " + ", ".join(ad["payments"][:3])

    console.print(Panel(
        f"[bold]Order #    :[/bold]  {info['order_no']}\n"
        f"[bold]You pay    :[/bold]  [bold yellow]{info['amount_uah']:,.2f} UAH[/bold yellow]\n"
        f"[bold]You receive:[/bold]  {info['amount_usdt']:,.4f} USDT\n"
        f"[bold]Counterparty:[/bold] {info['counterparty']}\n"
        f"[bold]Methods    :[/bold]{methods_str}\n"
        f"[bold]Chat       :[/bold]  {info['chat_url']}",
        title="[bold green]ACTION: SEND PAYMENT NOW[/bold green]",
        border_style="green",
        padding=(0, 2),
    ))


def _show_bybit_payment(order: dict, ad: dict):
    order_id = order.get("orderId") or order.get("id", "?")
    amount   = float(order.get("amount", 0)) or float(order.get("orderAmount", 0))
    qty      = float(order.get("quantity", 0)) or float(order.get("amount", 0))
    console.print(Panel(
        f"[bold]Order ID   :[/bold]  {order_id}\n"
        f"[bold]You pay    :[/bold]  [bold yellow]{amount:,.2f} UAH[/bold yellow]\n"
        f"[bold]You receive:[/bold]  {qty:,.4f} USDT\n"
        f"[bold]Counterparty:[/bold] {ad['trader']}\n"
        f"[bold]Methods    :[/bold]  {', '.join(ad['payments'][:3])}\n"
        f"[bold]Chat       :[/bold]  https://www.bybit.com/fiat/trade/otc/",
        title="[bold green]ACTION: SEND PAYMENT NOW[/bold green]",
        border_style="green",
        padding=(0, 2),
    ))


def _execute_buy(opp: analyzer.Opportunity, amount: float,
                 dry_run: bool) -> tuple[str, str]:
    ad   = opp.buy_ad
    exch = ad["exchange"]
    aid  = ad.get("ad_id", "")

    console.rule(f"[green]BUY — {amount:,.0f} USDT on {exch}[/green]")

    if not aid:
        raise RuntimeError(f"ad_id missing for {exch} ad — cannot place order automatically")

    if dry_run:
        console.print(f"  [dim][DRY RUN] Would place BUY order on {exch} ad {aid}[/dim]")
        return "DRY-RUN", exch

    if exch == "Binance":
        client   = BinanceClient()
        order    = binance_create_order(client, aid, "BUY", amount)
        order_no = order.get("orderNo", "")
        _log(f"Binance BUY order created: {order_no}  ad={aid}  amount={amount}")

        _show_binance_payment(binance_payment_info(order), ad)
        input("\n  Transfer the UAH above via your bank app, then press [Enter]…  ")

        console.print("  Marking order as paid…")
        binance_mark_paid(client, order_no)
        _log(f"Binance order {order_no} marked as paid")

        console.print("  Waiting for seller to release USDT…")
        binance_poll(client, order_no, "COMPLETED",
                     on_status=_on_order_status)
        _log(f"Binance BUY order {order_no} completed")
        console.print(f"  [green]BUY done — {amount} USDT received[/green]")
        return order_no, exch

    elif exch == "Bybit":
        client   = BybitClient()
        order    = bybit_create_order(client, aid, "0", amount)
        order_id = order.get("orderId") or order.get("id", "")
        _log(f"Bybit BUY order created: {order_id}  ad={aid}  amount={amount}")

        _show_bybit_payment(order, ad)
        input("\n  Transfer the UAH above via your bank app, then press [Enter]…  ")

        console.print("  Marking order as paid…")
        bybit_mark_paid(client, order_id)
        _log(f"Bybit order {order_id} marked as paid")

        console.print("  Waiting for seller to release USDT…")
        bybit_poll(client, order_id, target=50, on_status=_on_order_status)
        _log(f"Bybit BUY order {order_id} completed")
        console.print(f"  [green]BUY done — {amount} USDT received[/green]")
        return order_id, exch

    raise ValueError(f"Unsupported exchange: {exch}")


def _execute_transfer(opp: analyzer.Opportunity, amount: float,
                      dry_run: bool) -> float:
    if opp.same_exchange:
        return amount

    src = opp.buy_ad["exchange"]
    dst = opp.sell_ad["exchange"]
    net = amount - TRANSFER_FEE_USDT

    console.rule(f"[cyan]TRANSFER — {amount} USDT  {src} → {dst}[/cyan]")
    console.print(f"  Network: {TRANSFER_NETWORK} (BEP-20)  |  Fee: {TRANSFER_FEE_USDT} USDT  "
                  f"|  Arriving: ~{net} USDT")

    if dry_run:
        console.print(f"  [dim][DRY RUN] Would transfer {amount} USDT from {src} to {dst}[/dim]")
        return net

    if src == "Binance" and dst == "Bybit":
        transfer_binance_to_bybit(BinanceClient(), BybitClient(),
                                  amount, on_event=_on_transfer)
    elif src == "Bybit" and dst == "Binance":
        transfer_bybit_to_binance(BybitClient(), BinanceClient(),
                                  amount, on_event=_on_transfer)
    else:
        raise ValueError(f"Unsupported transfer route: {src} → {dst}")

    console.print(f"  [cyan]Transfer complete — ~{net:.4f} USDT on {dst}[/cyan]")
    return net


def _execute_sell(opp: analyzer.Opportunity, sell_amount: float,
                  step_num: int, dry_run: bool) -> str:
    ad   = opp.sell_ad
    exch = ad["exchange"]
    aid  = ad.get("ad_id", "")

    console.rule(f"[red]STEP {step_num} — SELL {sell_amount:,.4f} USDT on {exch}[/red]")

    if not aid:
        raise RuntimeError(f"ad_id missing for {exch} ad — cannot place order automatically")

    if dry_run:
        console.print(f"  [dim][DRY RUN] Would place SELL order on {exch} ad {aid}[/dim]")
        return "DRY-RUN"

    if exch == "Binance":
        client   = BinanceClient()
        order    = binance_create_order(client, aid, "SELL", sell_amount)
        order_no = order.get("orderNo", "")
        _log(f"Binance SELL order created: {order_no}  ad={aid}  amount={sell_amount}")
        console.print(
            f"  Order placed: [bold]{order_no}[/bold]  "
            f"Expecting [bold green]{sell_amount * ad['price']:,.0f} UAH[/bold green]"
        )

        console.print("  Waiting for buyer to send payment…")
        binance_poll(client, order_no, "BUYER_PAYED", on_status=_on_order_status)

        console.print("\n  [bold yellow]Check your bank account for incoming UAH.[/bold yellow]")
        input("  Press [Enter] once you have confirmed the UAH arrived…  ")

        console.print("  Releasing USDT to buyer…")
        binance_release(client, order_no)
        _log(f"Binance SELL order {order_no} — USDT released")
        console.print("  [green]USDT released — SELL complete[/green]")
        return order_no

    elif exch == "Bybit":
        client   = BybitClient()
        order    = bybit_create_order(client, aid, "1", sell_amount)
        order_id = order.get("orderId") or order.get("id", "")
        _log(f"Bybit SELL order created: {order_id}  ad={aid}  amount={sell_amount}")
        console.print(
            f"  Order placed: [bold]{order_id}[/bold]  "
            f"Expecting [bold green]{sell_amount * ad['price']:,.0f} UAH[/bold green]"
        )

        console.print("  Waiting for buyer to send payment…")
        bybit_poll(client, order_id, target=20, on_status=_on_order_status)

        console.print("\n  [bold yellow]Check your bank account for incoming UAH.[/bold yellow]")
        input("  Press [Enter] once you have confirmed the UAH arrived…  ")

        console.print("  Releasing USDT to buyer…")
        bybit_release(client, order_id)
        _log(f"Bybit SELL order {order_id} — USDT released")
        console.print("  [green]USDT released — SELL complete[/green]")
        return order_id

    raise ValueError(f"Unsupported exchange: {exch}")


def _show_summary(opp: analyzer.Opportunity, amount: float,
                  buy_order: str, sell_order: str):
    profit   = opp.profit_for(amount)
    cost_uah = amount * opp.buy_ad["price"]
    sell_a   = amount - (TRANSFER_FEE_USDT if not opp.same_exchange else 0)
    recv_uah = sell_a * opp.sell_ad["price"]
    roi      = profit / cost_uah * 100 if cost_uah else 0
    c        = "green" if profit > 0 else "red"

    console.print(Panel(
        f"[bold]Buy order  :[/bold]  {buy_order}\n"
        f"[bold]Sell order :[/bold]  {sell_order}\n"
        f"[bold]Route      :[/bold]  {opp.route}\n"
        f"[bold]Capital in :[/bold]  {cost_uah:,.0f} UAH\n"
        f"[bold]Capital out:[/bold]  {recv_uah:,.0f} UAH\n"
        f"[bold]NET PROFIT :[/bold]  [{c}]{profit:+,.0f} UAH  ({roi:+.2f}%)[/{c}]",
        title="[bold green]CYCLE COMPLETE ✓[/bold green]",
        border_style="green",
        padding=(0, 2),
    ))
    _log(
        f"CYCLE COMPLETE — route={opp.route}  profit={profit:+,.0f} UAH ({roi:+.2f}%)  "
        f"buy={buy_order}  sell={sell_order}"
    )


def run_trade(
    payment_filters: dict,
    amount_usdt: float   = 1000.0,
    min_spread: float    = None,
    dry_run: bool        = False,
):
    console.rule("[bold cyan]P2P Arbitrage Trader[/bold cyan]")
    if dry_run:
        console.print("[bold yellow]DRY RUN — no real orders or transfers[/bold yellow]")

    console.print("[bold]Scanning markets…[/bold]")
    with console.status("Fetching P2P data…"):
        data = exchanges.fetch_all(payment_filters)
    buy_ads, sell_ads = data["buy"], data["sell"]

    if not buy_ads or not sell_ads:
        console.print("[red]No ads fetched. Check network / filters.[/red]")
        return

    opp = analyzer.best_opportunity(buy_ads, sell_ads)
    if not opp:
        console.print("[yellow]No profitable opportunity found.[/yellow]")
        return

    threshold = min_spread if min_spread is not None else MIN_SPREAD_PCT
    if opp.net_pct < threshold:
        console.print(
            f"[yellow]Best spread {opp.net_pct:+.2f}% < minimum {threshold:+.2f}%. "
            f"Aborting.[/yellow]"
        )
        return

    amount_usdt = min(amount_usdt, opp.max_trade_usdt)
    _show_plan(opp, amount_usdt)

    if not dry_run:
        if not Confirm.ask("\n[bold]Execute this trade?[/bold]"):
            console.print("[yellow]Aborted.[/yellow]")
            return

        if amount_usdt > MAX_AUTO_TRADE_USDT:
            console.print(
                f"[yellow]Amount {amount_usdt:,.0f} USDT exceeds safety limit "
                f"({MAX_AUTO_TRADE_USDT:,.0f}). Second confirmation required.[/yellow]"
            )
            if not Confirm.ask(f"[bold red]Confirm {amount_usdt:,.0f} USDT trade?[/bold red]"):
                console.print("[yellow]Aborted.[/yellow]")
                return

    _log(
        f"Trade started — route={opp.route}  amount={amount_usdt}  "
        f"net={opp.net_pct:+.2f}%  dry_run={dry_run}"
    )

    buy_order  = None
    sell_order = None

    try:
        buy_order, _ = _execute_buy(opp, amount_usdt, dry_run)
        sell_amount  = _execute_transfer(opp, amount_usdt, dry_run)
        step         = 3 if not opp.same_exchange else 2
        sell_order   = _execute_sell(opp, sell_amount, step, dry_run)
        _show_summary(opp, amount_usdt, buy_order, sell_order)

    except KeyboardInterrupt:
        console.print("\n[red]Interrupted.[/red]")
        _log("Trade interrupted by user")
        if buy_order and buy_order != "DRY-RUN":
            console.print(
                f"[yellow]Buy order {buy_order} may still be open. "
                "Check your exchange account.[/yellow]"
            )
        sys.exit(1)

    except Exception as exc:
        console.print(f"\n[red]Error: {exc}[/red]")
        _log(f"Error: {exc}")
        raise
