import time

from auth import BinanceClient, BybitClient

BINANCE_STATUS = {
    "PENDING_PAYMENT":     "Waiting for your payment",
    "BUYER_PAYED":         "Payment sent — awaiting seller release",
    "TRADING":             "In progress",
    "SELL_ADVERT_TRADING": "Matched with ad",
    "COMPLETED":           "Completed ✓",
    "CANCELLED":           "Cancelled",
    "IN_APPEAL":           "In appeal — contact support",
    "ERROR_STATUS":        "Error",
}

BYBIT_STATUS = {
    5:  "Waiting for payment",
    10: "Processing payment",
    20: "Payment confirmed — awaiting release",
    30: "In appeal",
    40: "Cancelled by buyer",
    50: "Completed ✓",
    60: "Cancelled by system",
}

BINANCE_TERMINAL = {"COMPLETED", "CANCELLED", "ERROR_STATUS"}
BYBIT_TERMINAL   = {40, 50, 60}


def binance_create_order(client: BinanceClient, ad_no: str,
                         trade_type: str, amount_usdt: float) -> dict:
    body = {
        "advNo":       ad_no,
        "tradeType":   trade_type,
        "amount":      str(amount_usdt),
        "asset":       "USDT",
        "fiatUnit":    "UAH",
    }
    resp = client.post_json(
        "/bapi/c2c/v2/private/c2c/order-match/createOrder", body
    )
    return resp.get("data", resp)


def binance_get_order(client: BinanceClient, order_no: str) -> dict:
    resp = client.post_json(
        "/bapi/c2c/v2/private/c2c/order-match/getOrder",
        {"orderNo": order_no},
    )
    return resp.get("data", resp)


def binance_mark_paid(client: BinanceClient, order_no: str) -> dict:
    return client.post_json(
        "/bapi/c2c/v2/private/c2c/order-match/markOrderAsPaid",
        {"orderNo": order_no},
    )


def binance_release(client: BinanceClient, order_no: str) -> dict:
    return client.post_json(
        "/bapi/c2c/v2/private/c2c/order-match/releaseAsset",
        {"orderNo": order_no},
    )


def binance_cancel(client: BinanceClient, order_no: str) -> dict:
    return client.post_json(
        "/bapi/c2c/v2/private/c2c/order-match/cancelOrder",
        {"orderNo": order_no},
    )


def binance_poll(client: BinanceClient, order_no: str,
                 target: str, timeout: int = 900,
                 interval: int = 8,
                 on_status=None) -> dict:
    deadline    = time.time() + timeout
    last_status = None
    while time.time() < deadline:
        order = binance_get_order(client, order_no)
        st    = order.get("orderStatus", "UNKNOWN")
        if st != last_status:
            if on_status:
                on_status(st, BINANCE_STATUS.get(st, st))
            last_status = st
        if st == target:
            return order
        if st in BINANCE_TERMINAL and st != target:
            raise RuntimeError(f"Order {order_no} ended unexpectedly: {st}")
        time.sleep(interval)
    raise TimeoutError(
        f"Order {order_no} did not reach '{target}' within {timeout}s"
    )


def binance_payment_info(order: dict) -> dict:
    methods = []
    for m in order.get("tradeMethods", []):
        methods.append({
            "name":    m.get("tradeMethodName", ""),
            "account": m.get("tradeAccount", ""),
            "bank":    m.get("bankName", ""),
            "holder":  m.get("realName", ""),
        })
    return {
        "order_no":    order.get("orderNo", ""),
        "amount_uah":  float(order.get("totalPrice",  0)),
        "amount_usdt": float(order.get("amount",      0)),
        "price":       float(order.get("unitPrice",   0)),
        "counterparty": order.get("targetNickname",   ""),
        "methods":     methods,
        "chat_url":    (
            "https://p2p.binance.com/en/orderDetail"
            f"?orderNo={order.get('orderNo', '')}"
        ),
    }


def bybit_create_order(client: BybitClient, item_id: str,
                       side: str, quantity: float) -> dict:
    resp = client.post("/v5/p2p/order/create", {
        "tokenId":    "USDT",
        "currencyId": "UAH",
        "side":       side,
        "quantity":   str(quantity),
        "itemId":     item_id,
    })
    return resp.get("result", resp)


def bybit_get_order(client: BybitClient, order_id: str) -> dict:
    resp = client.get("/v5/p2p/order/info", {"orderId": order_id})
    return resp.get("result", resp)


def bybit_mark_paid(client: BybitClient, order_id: str) -> dict:
    return client.post("/v5/p2p/order/pay", {"orderId": order_id})


def bybit_release(client: BybitClient, order_id: str) -> dict:
    return client.post("/v5/p2p/order/finish", {"orderId": order_id})


def bybit_cancel(client: BybitClient, order_id: str) -> dict:
    return client.post("/v5/p2p/order/cancel", {"orderId": order_id})


def bybit_poll(client: BybitClient, order_id: str,
               target: int, timeout: int = 900,
               interval: int = 8,
               on_status=None) -> dict:
    deadline    = time.time() + timeout
    last_status = None
    while time.time() < deadline:
        order = bybit_get_order(client, order_id)
        st    = int(order.get("status", 0))
        if st != last_status:
            if on_status:
                on_status(st, BYBIT_STATUS.get(st, str(st)))
            last_status = st
        if st == target:
            return order
        if st in BYBIT_TERMINAL and st != target:
            raise RuntimeError(f"Order {order_id} ended unexpectedly: status {st}")
        time.sleep(interval)
    raise TimeoutError(
        f"Order {order_id} did not reach status {target} within {timeout}s"
    )
