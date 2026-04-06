import time

from auth import BinanceClient, BybitClient
from config import TRANSFER_NETWORK

POLL_INTERVAL   = 20
DEPOSIT_TIMEOUT = 1800
TOLERANCE       = 0.95


def transfer_binance_to_bybit(
    binance: BinanceClient,
    bybit: BybitClient,
    amount_usdt: float,
    on_event=None,
) -> float:
    addr = bybit.get_deposit_address("USDT", TRANSFER_NETWORK)
    _notify(on_event, "address",
            f"Bybit {TRANSFER_NETWORK} deposit address: {addr}")

    before = bybit.get_balance("USDT")
    wid    = binance.withdraw(addr, amount_usdt, "USDT", TRANSFER_NETWORK)
    _notify(on_event, "withdraw_initiated",
            f"Binance withdrawal submitted — ID: {wid}")

    return _wait_bybit_deposit(bybit, before, amount_usdt, on_event)


def transfer_bybit_to_binance(
    bybit: BybitClient,
    binance: BinanceClient,
    amount_usdt: float,
    on_event=None,
) -> float:
    addr = binance.get_deposit_address("USDT", TRANSFER_NETWORK)
    _notify(on_event, "address",
            f"Binance {TRANSFER_NETWORK} deposit address: {addr}")

    before = binance.get_balance("USDT")
    wid    = bybit.withdraw(addr, amount_usdt, "USDT", TRANSFER_NETWORK)
    _notify(on_event, "withdraw_initiated",
            f"Bybit withdrawal submitted — ID: {wid}")

    return _wait_binance_deposit(binance, before, amount_usdt, on_event)


def _wait_bybit_deposit(bybit: BybitClient, balance_before: float,
                        expected: float, on_event) -> float:
    deadline  = time.time() + DEPOSIT_TIMEOUT
    seen_txids = set()

    while time.time() < deadline:
        time.sleep(POLL_INTERVAL)

        bal = bybit.get_balance("USDT")
        if bal >= balance_before + expected * TOLERANCE:
            credited = bal - balance_before
            _notify(on_event, "deposit_confirmed",
                    f"Deposit confirmed — {credited:.4f} USDT credited on Bybit")
            return credited

        for rec in bybit.get_deposit_history("USDT", 5):
            txid = rec.get("txID") or rec.get("txId", "")
            amt  = float(rec.get("amount", 0))
            if txid and txid not in seen_txids and amt >= expected * TOLERANCE:
                seen_txids.add(txid)
                _notify(on_event, "deposit_confirmed",
                        f"Deposit confirmed — txID: {txid}  amount: {amt:.4f} USDT")
                return amt

        _notify(on_event, "waiting",
                f"Waiting for {TRANSFER_NETWORK} arrival… Bybit balance: {bal:.4f} USDT")

    raise TimeoutError("Bybit deposit not confirmed within 30 minutes")


def _wait_binance_deposit(binance: BinanceClient, balance_before: float,
                          expected: float, on_event) -> float:
    deadline  = time.time() + DEPOSIT_TIMEOUT
    seen_txids = set()

    while time.time() < deadline:
        time.sleep(POLL_INTERVAL)

        bal = binance.get_balance("USDT")
        if bal >= balance_before + expected * TOLERANCE:
            credited = bal - balance_before
            _notify(on_event, "deposit_confirmed",
                    f"Deposit confirmed — {credited:.4f} USDT credited on Binance")
            return credited

        for rec in binance.get_deposit_history("USDT", 5):
            txid = rec.get("txId", "")
            amt  = float(rec.get("amount", 0))
            if txid and txid not in seen_txids and amt >= expected * TOLERANCE:
                seen_txids.add(txid)
                _notify(on_event, "deposit_confirmed",
                        f"Deposit confirmed — txID: {txid}  amount: {amt:.4f} USDT")
                return amt

        _notify(on_event, "waiting",
                f"Waiting for {TRANSFER_NETWORK} arrival… Binance balance: {bal:.4f} USDT")

    raise TimeoutError("Binance deposit not confirmed within 30 minutes")


def _notify(cb, event: str, msg: str):
    if cb:
        cb(event, msg)
