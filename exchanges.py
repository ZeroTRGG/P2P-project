import requests
from config import ASSET, FIAT, ADS_PER_PAGE, BYBIT_PAYMENT_NAMES, MIN_AD_LIQUIDITY_USDT

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "application/json",
}

BINANCE_URL = "https://p2p.binance.com/bapi/c2c/v2/friendly/c2c/adv/search"


def _binance_fetch(side: str, pay_types: list[str]) -> list[dict]:
    payload = {
        "asset": ASSET,
        "fiat": FIAT,
        "merchantCheck": False,
        "page": 1,
        "payTypes": pay_types,
        "publisherType": None,
        "rows": ADS_PER_PAGE,
        "side": side,
        "tradeType": side,
    }
    resp = requests.post(BINANCE_URL, json=payload, headers=HEADERS, timeout=10)
    resp.raise_for_status()
    data = resp.json().get("data", [])

    ads = []
    for item in data:
        adv = item.get("adv", {})
        advertiser = item.get("advertiser", {})
        methods = [m.get("tradeMethodName", "") for m in adv.get("tradeMethods", [])]
        ads.append({
            "exchange":   "Binance",
            "side":       side,
            "ad_id":      adv.get("advNo", ""),
            "price":      float(adv.get("price", 0)),
            "available":  float(adv.get("surplusAmount", 0)),
            "min_uah":    float(adv.get("minSingleTransAmount", 0)),
            "max_uah":    float(adv.get("maxSingleTransAmount", 0)),
            "trader":     advertiser.get("nickName", ""),
            "orders":     int(advertiser.get("monthOrderCount", 0)),
            "completion": round(float(advertiser.get("monthFinishRate", 0)) * 100, 1),
            "avg_time":   advertiser.get("avgResponseTimeStampDesc", "—"),
            "payments":   methods,
        })
    return ads


def binance_buy(pay_types: list[str] = None) -> list[dict]:
    return _binance_fetch("BUY", pay_types or [])


def binance_sell(pay_types: list[str] = None) -> list[dict]:
    return _binance_fetch("SELL", pay_types or [])


BYBIT_URL = "https://api2.bybit.com/fiat/otc/item/online"


def _bybit_fetch(side: str, payment_ids: list[str]) -> list[dict]:
    payload = {
        "tokenId": ASSET,
        "currencyId": FIAT,
        "payment": payment_ids,
        "side": side,
        "size": str(ADS_PER_PAGE),
        "page": "1",
        "amount": "",
    }
    resp = requests.post(BYBIT_URL, json=payload, headers=HEADERS, timeout=10)
    resp.raise_for_status()
    result = resp.json().get("result", {})
    items = result.get("items", [])

    ads = []
    for item in items:
        pay_ids = item.get("payments", [])
        pay_names = [BYBIT_PAYMENT_NAMES.get(pid, f"#{pid}") for pid in pay_ids]
        orders = int(item.get("recentOrderNum", 0))
        finish = int(item.get("recentExecuteRate", 0))
        ads.append({
            "exchange":   "Bybit",
            "side":       "BUY" if side == "0" else "SELL",
            "ad_id":      item.get("id", ""),
            "price":      float(item.get("price", 0)),
            "available":  float(item.get("quantity", 0)),
            "min_uah":    float(item.get("minAmount", 0)),
            "max_uah":    float(item.get("maxAmount", 0)),
            "trader":     item.get("nickName", ""),
            "orders":     orders,
            "completion": float(finish),
            "avg_time":   "—",
            "payments":   pay_names,
        })
    return ads


def bybit_buy(payment_ids: list[str] = None) -> list[dict]:
    return _bybit_fetch("0", payment_ids or [])


def bybit_sell(payment_ids: list[str] = None) -> list[dict]:
    return _bybit_fetch("1", payment_ids or [])


def fetch_all(payment_filters: dict = None) -> dict:
    pf = payment_filters or {"binance": [], "bybit": []}
    buy_ads, sell_ads = [], []

    try:
        buy_ads += binance_buy(pf.get("binance", []))
    except Exception as e:
        print(f"[Binance BUY] error: {e}")

    try:
        sell_ads += binance_sell(pf.get("binance", []))
    except Exception as e:
        print(f"[Binance SELL] error: {e}")

    try:
        buy_ads += bybit_buy(pf.get("bybit", []))
    except Exception as e:
        print(f"[Bybit BUY] error: {e}")

    try:
        sell_ads += bybit_sell(pf.get("bybit", []))
    except Exception as e:
        print(f"[Bybit SELL] error: {e}")

    buy_ads  = [a for a in buy_ads  if a["available"] >= MIN_AD_LIQUIDITY_USDT]
    sell_ads = [a for a in sell_ads if a["available"] >= MIN_AD_LIQUIDITY_USDT]

    buy_ads.sort(key=lambda x: x["price"])
    sell_ads.sort(key=lambda x: x["price"], reverse=True)

    return {"buy": buy_ads, "sell": sell_ads}
