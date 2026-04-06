import hashlib
import hmac
import json
import time
import urllib.parse

import requests

from config import (
    BINANCE_API_KEY, BINANCE_API_SECRET,
    BYBIT_API_KEY, BYBIT_API_SECRET,
)

_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)


class BinanceClient:
    API_URL = "https://api.binance.com"
    P2P_URL = "https://p2p.binance.com"

    def __init__(self, api_key: str = "", api_secret: str = ""):
        key = api_key or BINANCE_API_KEY
        sec = api_secret or BINANCE_API_SECRET
        if not key or not sec:
            raise ValueError(
                "Binance API keys missing. "
                "Export BINANCE_API_KEY and BINANCE_API_SECRET, "
                "or copy .env.example to .env and fill in values."
            )
        self._key = key
        self._sec = sec.encode()
        self._s = requests.Session()
        self._s.headers.update({"User-Agent": _UA, "X-MBX-APIKEY": key})

    def _sign_params(self, p: dict) -> dict:
        p["timestamp"] = int(time.time() * 1000)
        qs = urllib.parse.urlencode(p)
        p["signature"] = hmac.new(self._sec, qs.encode(), hashlib.sha256).hexdigest()
        return p

    def get(self, path: str, params: dict = None, base: str = "api") -> dict:
        url = (self.P2P_URL if base == "p2p" else self.API_URL) + path
        r = self._s.get(url, params=self._sign_params(params or {}), timeout=15)
        r.raise_for_status()
        return r.json()

    def post(self, path: str, params: dict = None, base: str = "api") -> dict:
        url = (self.P2P_URL if base == "p2p" else self.API_URL) + path
        r = self._s.post(url, params=self._sign_params(params or {}), timeout=15)
        r.raise_for_status()
        return r.json()

    def post_json(self, path: str, body: dict) -> dict:
        body["timestamp"] = int(time.time() * 1000)
        raw = json.dumps(body, separators=(",", ":"), sort_keys=True)
        body["signature"] = hmac.new(self._sec, raw.encode(), hashlib.sha256).hexdigest()
        r = self._s.post(
            self.P2P_URL + path,
            json=body,
            headers={"Content-Type": "application/json"},
            timeout=15,
        )
        r.raise_for_status()
        d = r.json()
        code = str(d.get("code", "000000"))
        if code != "000000" and not d.get("success", True):
            raise RuntimeError(f"Binance P2P error {code}: {d.get('message', d)}")
        return d

    def get_deposit_address(self, coin: str = "USDT", network: str = "BSC") -> str:
        d = self.get("/sapi/v1/capital/deposit/address",
                     {"coin": coin, "network": network})
        return d["address"]

    def withdraw(self, address: str, amount: float,
                 coin: str = "USDT", network: str = "BSC") -> str:
        d = self.post("/sapi/v1/capital/withdraw/apply", {
            "coin": coin, "network": network,
            "address": address, "amount": str(amount),
            "walletType": 0,
        })
        return d["id"]

    def get_withdraw_record(self, withdraw_id: str) -> dict:
        records = self.get("/sapi/v1/capital/withdraw/history",
                           {"coin": "USDT", "limit": 20})
        for r in records:
            if r.get("id") == withdraw_id:
                return r
        return {}

    def get_deposit_history(self, coin: str = "USDT", limit: int = 5) -> list:
        return self.get("/sapi/v1/capital/deposit/hisrec",
                        {"coin": coin, "limit": limit})

    def get_balance(self, asset: str = "USDT") -> float:
        items = self.post("/sapi/v3/asset/getUserAsset", {"asset": asset})
        for item in (items if isinstance(items, list) else []):
            if item.get("asset") == asset:
                return float(item.get("free", 0))
        return 0.0


class BybitClient:
    BASE = "https://api.bybit.com"
    RW   = "5000"

    def __init__(self, api_key: str = "", api_secret: str = ""):
        key = api_key or BYBIT_API_KEY
        sec = api_secret or BYBIT_API_SECRET
        if not key or not sec:
            raise ValueError(
                "Bybit API keys missing. "
                "Export BYBIT_API_KEY and BYBIT_API_SECRET, "
                "or copy .env.example to .env and fill in values."
            )
        self._key = key
        self._sec = sec.encode()
        self._s = requests.Session()
        self._s.headers.update({"User-Agent": _UA})

    def _sign_headers(self, ts: str, payload: str) -> dict:
        raw = ts + self._key + self.RW + payload
        sig = hmac.new(self._sec, raw.encode(), hashlib.sha256).hexdigest()
        return {
            "X-BAPI-API-KEY":      self._key,
            "X-BAPI-TIMESTAMP":    ts,
            "X-BAPI-SIGN":         sig,
            "X-BAPI-RECV-WINDOW":  self.RW,
        }

    def post(self, path: str, body: dict) -> dict:
        ts  = str(int(time.time() * 1000))
        raw = json.dumps(body)
        h   = {**self._sign_headers(ts, raw), "Content-Type": "application/json"}
        r   = self._s.post(f"{self.BASE}{path}", data=raw, headers=h, timeout=15)
        r.raise_for_status()
        d = r.json()
        if d.get("retCode", 0) != 0:
            raise RuntimeError(f"Bybit error {d['retCode']}: {d.get('retMsg', d)}")
        return d

    def get(self, path: str, params: dict = None) -> dict:
        ts  = str(int(time.time() * 1000))
        qs  = urllib.parse.urlencode(params or {})
        h   = self._sign_headers(ts, qs)
        r   = self._s.get(f"{self.BASE}{path}", params=params, headers=h, timeout=15)
        r.raise_for_status()
        d = r.json()
        if d.get("retCode", 0) != 0:
            raise RuntimeError(f"Bybit error {d['retCode']}: {d.get('retMsg', d)}")
        return d

    def get_deposit_address(self, coin: str = "USDT", chain: str = "BSC") -> str:
        d = self.get("/v5/asset/deposit/query-address",
                     {"coin": coin, "chainType": chain})
        for c in d.get("result", {}).get("chains", []):
            if c["chain"] == chain:
                return c["addressDeposit"]
        raise ValueError(f"No {chain} deposit address found on Bybit")

    def withdraw(self, address: str, amount: float,
                 coin: str = "USDT", chain: str = "BSC") -> str:
        d = self.post("/v5/asset/withdraw/create", {
            "coin": coin, "chain": chain,
            "address": address, "amount": str(amount),
            "timestamp": int(time.time() * 1000),
            "forceChain": 0,
        })
        return d["result"]["id"]

    def get_withdraw_record(self, withdraw_id: str) -> dict:
        d = self.get("/v5/asset/withdraw/query-record", {"withdrawID": withdraw_id})
        rows = d.get("result", {}).get("rows", [])
        return rows[0] if rows else {}

    def get_deposit_history(self, coin: str = "USDT", limit: int = 5) -> list:
        d = self.get("/v5/asset/deposit/query-record",
                     {"coin": coin, "limit": limit})
        return d.get("result", {}).get("rows", [])

    def get_balance(self, coin: str = "USDT") -> float:
        d = self.get("/v5/asset/transfer/query-account-coins-balance",
                     {"accountType": "FUND", "coin": coin})
        for b in d.get("result", {}).get("balance", []):
            if b["coin"] == coin:
                return float(b.get("walletBalance", 0))
        return 0.0
