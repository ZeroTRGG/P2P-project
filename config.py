import os

ASSET = "USDT"
FIAT = "UAH"

BINANCE_API_KEY    = os.getenv("BINANCE_API_KEY", "")
BINANCE_API_SECRET = os.getenv("BINANCE_API_SECRET", "")
BYBIT_API_KEY      = os.getenv("BYBIT_API_KEY", "")
BYBIT_API_SECRET   = os.getenv("BYBIT_API_SECRET", "")

MAX_AUTO_TRADE_USDT = 500

TRANSFER_NETWORK  = "BSC"
TRANSFER_FEE_USDT = 0.8

MIN_SPREAD_PCT = 0.5

TRADE_SIZES = [500, 1000, 3000, 5000]

ADS_PER_PAGE = 10

REFRESH_INTERVAL = 30

PAYMENT_FILTERS = {
    "binance": [],
    "bybit":   [],
}

BYBIT_PAYMENT_NAMES = {
    "1":   "PrivatBank",
    "14":  "Bank Transfer",
    "28":  "PrivatBank (Card)",
    "43":  "Monobank",
    "49":  "Sense SuperApp",
    "60":  "PUMB",
    "61":  "OschadBank",
    "64":  "Pravex Bank",
    "69":  "Raiffeisen Bank Aval",
    "75":  "Monobank (Card)",
    "80":  "Ukreximbank",
    "185": "OschadBank (IBAN)",
    "376": "RADABANK",
    "382": "Accordbank",
    "399": "Crystalbank",
    "401": "Idea Bank",
    "409": "Bank Pivdenny",
    "544": "A-Bank",
    "659": "Izibank",
}

MIN_AD_LIQUIDITY_USDT = 50
