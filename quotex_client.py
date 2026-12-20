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


# ---------------------------------------------------------------------------
# UNOFFICIAL BRIDGE (pyquotex) — enabled only with SHIBL_QUOTEX_MODE=pyquotex
#
# Uses the community "pyquotex" library, which is NOT an official Quotex API.
# Quotex can ban an account that automates it, and any Quotex change can break
# this bridge. Credentials stay on the SHIBL server (QUOTEX_EMAIL/QUOTEX_PASSWORD)
# and are never sent to the web/Android UI or written to logs.
# Written against pyquotex's public API from knowledge, NOT tested against live
# Quotex in the build environment; test with a DEMO account first.
# ---------------------------------------------------------------------------
import asyncio
import os
import time

_PYQ = {"client": None, "mode": None, "connected": False, "message": _message, "lock": None}


def bridge_enabled() -> bool:
    return os.getenv("SHIBL_QUOTEX_MODE", "").strip().lower() == "pyquotex"


def real_allowed() -> bool:
    return os.getenv("SHIBL_ALLOW_REAL", "").strip().lower() == "true"


def _lock():
    if _PYQ["lock"] is None:
        _PYQ["lock"] = asyncio.Lock()
    return _PYQ["lock"]


def _asset_symbol_for_lib(symbol: str) -> str:
    # normalize_symbol gives EURUSD / EURUSD_otc; pyquotex uses the same style.
    return normalize_symbol(symbol)


async def _pyq_connect(account_type: str):
    mode = normalize_mode(account_type)
    if mode == "REAL" and not real_allowed():
        return False, "REAL مقفول. فعّل SHIBL_ALLOW_REAL=true عمداً بعد نجاح اختبار DEMO."
    email = os.getenv("QUOTEX_EMAIL", "").strip()
    password = os.getenv("QUOTEX_PASSWORD", "")
    if not email or not password:
        return False, "QUOTEX_EMAIL و QUOTEX_PASSWORD غير مضبوطين على السيرفر."
    try:
        from pyquotex.stable_api import Quotex  # lazy: optional dependency
    except Exception:
        return False, "مكتبة pyquotex غير مثبتة. نفّذ: pip install -r requirements-bridge.txt"
    async with _lock():
        try:
            if _PYQ["client"] is not None:
                try:
                    await _pyq_close()
                except Exception:
                    pass
            client = Quotex(email=email, password=password, lang="en")
            ok, reason = await client.connect()
            if not ok:
                _PYQ.update(client=None, connected=False,
                            message="فشل تسجيل الدخول إلى Quotex: " + str(reason)[:200])
                return False, _PYQ["message"]
            changer = getattr(client, "change_account", None) or getattr(client, "set_account_mode", None)
            if changer is None:
                _PYQ.update(client=None, connected=False,
                            message="إصدار pyquotex لا يدعم تبديل الحساب.")
                return False, _PYQ["message"]
            res = changer(mode)
            if asyncio.iscoroutine(res):
                await res
            _PYQ.update(client=client, mode=mode, connected=True,
                        message="متصل بـ Quotex عبر الجسر غير الرسمي (" + mode + ")")
            return True, _PYQ["message"]
        except Exception as exc:
            _PYQ.update(client=None, connected=False,
                        message="خطأ في الجسر: " + type(exc).__name__)
            return False, _PYQ["message"]


async def _pyq_close():
    client = _PYQ["client"]
    _PYQ.update(client=None, connected=False, mode=None, message=_message)
    if client is not None:
        closer = getattr(client, "close", None)
        if closer:
            res = closer()
            if asyncio.iscoroutine(res):
                await res


def _need_client():
    if not _PYQ["connected"] or _PYQ["client"] is None:
        raise RuntimeError(_PYQ["message"])
    return _PYQ["client"]


async def _pyq_account():
    client = _need_client()
    balance = client.get_balance()
    if asyncio.iscoroutine(balance):
        balance = await balance
    return {"mode": _PYQ["mode"], "balance": float(balance), "currency": "USD"}


async def _pyq_assets(market):
    client = _need_client()
    category = str(market).strip().upper()
    raw = None
    for name in ("get_all_assets", "get_instruments"):
        fn = getattr(client, name, None)
        if fn:
            raw = fn()
            if asyncio.iscoroutine(raw):
                raw = await raw
            break
    if raw is None:
        raise RuntimeError("إصدار pyquotex لا يوفر قائمة الأصول.")
    out = []
    for item in raw:
        # instruments rows look like [id, "EURUSD", "EUR/USD", ..., is_open, ...]; dicts are also handled
        if isinstance(item, dict):
            sym = item.get("symbol") or item.get("name") or ""
            is_open = bool(item.get("is_open", item.get("open", False)))
            payout = item.get("payout")
        else:
            try:
                sym = str(item[1])
                is_open = bool(item[14]) if len(item) > 14 else False
                payout = item[5] if len(item) > 5 else None
            except Exception:
                continue
        sym = str(sym)
        otc = sym.lower().endswith("_otc")
        if (category == "OTC") != otc:
            continue
        out.append({"symbol": sym, "name": sym.replace("_otc", " OTC"),
                    "is_open": is_open, "payout": payout, "market": category})
    return out


async def _pyq_candles(symbol, period=60, count=120):
    client = _need_client()
    asset = _asset_symbol_for_lib(symbol)
    fn = getattr(client, "get_candles")
    rows = fn(asset, time.time(), count * period, period)
    if asyncio.iscoroutine(rows):
        rows = await rows
    clean = []
    for r in rows or []:
        try:
            clean.append({
                "time": int(r["time"]), "open": float(r["open"]), "high": float(r["high"]),
                "low": float(r["low"]), "close": float(r["close"]),
            })
        except Exception:
            continue
    clean.sort(key=lambda x: x["time"])
    return clean


async def place_order(symbol, direction, amount, duration):
    """DEMO (PRACTICE) by default. Returns (order_id, info) from the broker; never fabricates."""
    client = _need_client()
    if _PYQ["mode"] == "REAL" and not real_allowed():
        raise RuntimeError("REAL مقفول.")
    direction = str(direction).strip().lower()
    if direction in ("call", "up", "buy"):
        direction = "call"
    elif direction in ("put", "down", "sell"):
        direction = "put"
    else:
        raise ValueError("Direction must be CALL or PUT.")
    amount = float(amount)
    duration = int(duration)
    if amount <= 0 or duration <= 0:
        raise ValueError("Invalid amount or duration.")
    res = client.buy(amount, _asset_symbol_for_lib(symbol), direction, duration)
    if asyncio.iscoroutine(res):
        res = await res
    status, info = res
    if not status:
        raise RuntimeError("Quotex رفض الأمر: " + str(info)[:200])
    return info


async def check_result(order_info, timeout=None):
    client = _need_client()
    oid = order_info.get("id") if isinstance(order_info, dict) else order_info
    res = client.check_win(oid)
    if asyncio.iscoroutine(res):
        res = await asyncio.wait_for(res, timeout) if timeout else await res
    return res


# --- public API: dispatch to the unofficial bridge only when enabled ---------
_orig_connect_account = connect_account
_orig_get_account = get_account
_orig_get_assets = get_assets
_orig_get_candles = get_candles
_orig_switch_asset = switch_asset
_orig_connection_status = connection_status
_orig_close_client = close_client


async def connect_account(account_type="PRACTICE"):
    if bridge_enabled():
        return await _pyq_connect(account_type)
    return await _orig_connect_account(account_type)


async def get_account():
    if bridge_enabled():
        return await _pyq_account()
    return await _orig_get_account()


async def get_assets(market="STANDARD"):
    category = str(market).strip().upper()
    if category not in ("STANDARD", "OTC"):
        raise ValueError("Market must be STANDARD or OTC.")
    if bridge_enabled():
        return await _pyq_assets(category)
    return await _orig_get_assets(market)


async def get_candles(symbol, period=60):
    if bridge_enabled():
        return await _pyq_candles(symbol, period)
    return await _orig_get_candles(symbol, period)


async def switch_asset(symbol, period=60):
    if bridge_enabled():
        normalize_symbol(symbol)
        return {"selected": normalize_symbol(symbol), "period": period}
    return await _orig_switch_asset(symbol, period)


def connection_status():
    if bridge_enabled():
        return {
            "connected": bool(_PYQ["connected"]),
            "source": "pyquotex_unofficial",
            "account_mode": _PYQ["mode"],
            "read_only": False if _PYQ["connected"] else True,
            "account_verified": bool(_PYQ["connected"]),
            "message": _PYQ["message"],
        }
    return _orig_connection_status()


async def close_client():
    if bridge_enabled():
        return await _pyq_close()
    return await _orig_close_client()
