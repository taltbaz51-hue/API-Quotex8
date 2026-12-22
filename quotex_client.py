"""SHIBL browser-first Quotex adapter.

Server-side Quotex credentials and PyQuotex login are disabled.
Market/account data must come through a separately authenticated,
authorized browser bridge. No data is fabricated here.
"""

_message = (
    "Quotex browser bridge is not paired. "
    "Server-side login is disabled."
)


def normalize_mode(mode: str) -> str:
    value = str(mode).strip().upper()
    if value in ("DEMO", "PRACTICE"):
        return "PRACTICE"
    if value in ("REAL", "LIVE"):
        return "REAL"
    raise ValueError("Account type must be PRACTICE or REAL")


def normalize_symbol(symbol: str) -> str:
    value = str(symbol or "").strip().upper()
    is_otc = value.endswith(" OTC") or value.endswith("_OTC")

    if is_otc:
        value = value[:-4].strip()

    value = value.replace("/", "").replace(" ", "")
    prefix = "#" if value.startswith("#") else ""
    body = value[1:] if prefix else value
    if not body or not body.isalnum():
        raise ValueError("Invalid market symbol.")
    return prefix + body + ("_otc" if is_otc else "")


async def connect_account(account_type="PRACTICE"):
    normalize_mode(account_type)
    return False, _message


async def get_account():
    raise RuntimeError(_message)


async def get_assets(market="STANDARD"):
    category = str(market).strip().upper()
    if category not in ("STANDARD", "OTC"):
        raise ValueError("Market must be STANDARD or OTC.")
    raise RuntimeError(_message)


async def switch_asset(symbol, period=60):
    normalize_symbol(symbol)
    raise RuntimeError(_message)


async def get_candles(symbol, period=60):
    normalize_symbol(symbol)
    raise RuntimeError(_message)


def connection_status():
    return {
        "connected": False,
        "source": "browser_bridge",
        "account_mode": None,
        "read_only": True,
        "account_verified": False,
        "message": _message,
    }


async def close_client():
    return None


# SHIBL browser-only mode: server-side Quotex bridge permanently disabled.
def bridge_enabled() -> bool:
    return False


def real_allowed() -> bool:
    return False


async def place_order(symbol, direction, amount, duration):
    raise RuntimeError("Quotex browser login is not a server-side trading connection.")


async def check_result(order_info, timeout=None):
    raise RuntimeError("No server-side Quotex order exists.")
