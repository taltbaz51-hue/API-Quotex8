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


# ---- Optional unofficial PyQuotex bridge (opt-in: SHIBL_QUOTEX_MODE=pyquotex) ----
import asyncio, inspect, os, time

_off = {n: globals()[n] for n in ("connect_account","get_account","get_assets","switch_asset","get_candles","connection_status","close_client")}
_c = None
_mode = None
_lock = asyncio.Lock()

def bridge_enabled() -> bool:
    return os.getenv("SHIBL_QUOTEX_MODE", "").strip().lower() == "pyquotex"

def real_allowed() -> bool:
    return os.getenv("SHIBL_ALLOW_REAL", "").strip().lower() == "true"

async def _w(value, timeout=45):
    return await asyncio.wait_for(value, timeout) if inspect.isawaitable(value) else value

def _need():
    if _c is None:
        raise RuntimeError("Quotex غير متصل")
    return _c

async def connect_account(account_type="PRACTICE"):
    global _c, _mode
    mode = normalize_mode(account_type)
    if not bridge_enabled():
        return await _off["connect_account"](mode)
    if mode == "REAL" and not real_allowed():
        return False, "REAL مقفول"
    async with _lock:
        try:
            if _c is None:
                from curl_cffi.requests import Response as CurlResponse
                if not hasattr(CurlResponse, "reason_phrase"):
                    CurlResponse.reason_phrase = property(
                        lambda response: f"HTTP {response.status_code}"
                    )
                from pyquotex.stable_api import Quotex
                client = Quotex(email=os.environ["QUOTEX_EMAIL"], password=os.environ["QUOTEX_PASSWORD"], lang="en")
                ok, reason = await _w(client.connect(), 180)
                if not ok:
                    return False, f"فشل دخول Quotex: {reason}"
                _c = client
            await _w(_c.change_account(mode))
            _mode = mode
            return True, f"متصل بـ Quotex ({mode})"
        except Exception as exc:
            import traceback
            traceback.print_exc()
            _c = None
            return False, f"خطأ الجسر: {type(exc).__name__}: {exc}"

async def get_account():
    if not bridge_enabled():
        return await _off["get_account"]()
    return {"balance": await _w(_need().get_balance()), "account_mode": _mode}

async def get_assets(market="STANDARD"):
    if not bridge_enabled():
        return await _off["get_assets"](market)
    category = str(market).strip().upper()
    if category not in ("STANDARD", "OTC"):
        raise ValueError("Market must be STANDARD or OTC.")
    c = _need()
    await _w(c.get_all_assets())
    out = []
    for row in await _w(c.get_all_asset_name()) or []:
        code, name = row[0], row[-1]
        if code.lower().endswith("_otc") != (category == "OTC"):
            continue
        _, info = await _w(c.check_asset_open(code))
        out.append({"symbol": code, "name": name, "is_open": bool(info and info[-1])})
    return sorted(out, key=lambda a: not a["is_open"])

async def get_candles(symbol, period=60):
    if not bridge_enabled():
        return await _off["get_candles"](symbol, period)
    pair = normalize_symbol(symbol)
    rows = await _w(_need().get_candles(pair, time.time(), int(period) * 200, int(period)))
    if len(rows or []) < 40:  # recent call returns too few candles for Waker
        older = await _w(_need().get_historical_candles(pair, amount_of_seconds=int(period) * 200, period=int(period), max_workers=2), 90)
        rows = list(older or []) + list(rows or [])
    out = {}
    for r in rows or []:
        try:
            t = int(r["time"])
            out[t] = {"time": t, "open": float(r["open"]), "close": float(r["close"]),
                      "high": float(r.get("high", r.get("max"))), "low": float(r.get("low", r.get("min")))}
        except (KeyError, TypeError, ValueError):
            continue
    return [out[t] for t in sorted(out)]

async def switch_asset(symbol, period=60):
    if not bridge_enabled():
        return await _off["switch_asset"](symbol, period)
    return await get_candles(symbol, period)

def connection_status():
    if not bridge_enabled():
        return _off["connection_status"]()
    on = _c is not None
    return {"connected": on, "source": "pyquotex", "account_mode": _mode, "read_only": False,
            "account_verified": on, "message": "متصل" if on else "الجسر مفعّل وغير متصل"}

async def close_client():
    global _c, _mode
    if _c is not None:
        try:
            await _w(_c.close(), 10)
        finally:
            _c = _mode = None

async def place_order(symbol, direction, amount, duration):
    if not bridge_enabled():
        raise RuntimeError("Quotex bridge is disabled.")
    side = str(direction).strip().lower()
    amount, duration = float(amount), int(duration)
    if side not in ("call", "put") or not 1 <= amount <= 1000 or not 5 <= duration <= 3600:
        raise ValueError("طلب صفقة غير صالح")
    if _mode == "REAL" and not real_allowed():
        raise ValueError("REAL مقفول")
    ok, info = await _w(_need().buy(amount, normalize_symbol(symbol), side, duration))
    if not ok:
        raise RuntimeError(f"رفض Quotex الصفقة: {info}")
    return info

async def check_result(order_info, timeout=None):
    if not bridge_enabled():
        raise RuntimeError("No server-side Quotex order exists.")
    res = await _w(_need().check_win(order_info["id"]), timeout or 180)
    if isinstance(res, (tuple, list)):
        outcome, profit = str(res[0]).lower(), float(res[1] or 0)
    else:
        outcome, profit = ("win" if res else "loss"), float(await _w(_need().get_profit()) or 0)
    if outcome == "loss":
        return -(abs(profit) or float(order_info.get("amount") or 0))
    return profit

async def platform_time():
    """Quotex server clock (epoch seconds), or None if the library does not provide it."""
    if not bridge_enabled() or _c is None:
        return None
    for read in (lambda: _c.get_server_time(), lambda: _c.api.timesync.server_timestamp):
        try:
            value = float(await _w(read(), 5))
            if abs(value - time.time()) < 86400:
                return value
        except Exception:
            continue
    return None
