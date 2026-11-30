
"""Unofficial PyQuotex adapter — DEMO market data only."""
import os
import asyncio
from typing import Any

_client = None
_connected = False
_message = "Not connected"
_lock = asyncio.Lock()


async def connect_demo():
    global _client, _connected, _message

    email = os.getenv("QUOTEX_EMAIL", "").strip()
    password = os.getenv("QUOTEX_PASSWORD", "")

    if not email or not password:
        _message = "Missing QUOTEX_EMAIL or QUOTEX_PASSWORD environment variables."
        return False, _message

    try:
        from pyquotex.stable_api import Quotex
        from pyquotex.utils.account_type import AccountType

        async with _lock:
            if _client is None:
                _client = Quotex(
                    email=email,
                    password=password,
                    lang="en",
                    host="quotex.com",
                )

            if not await _client.check_connect():
                _client.account_is_demo = 1
                ok, reason = await _client.connect()
                if not ok:
                    _connected = False
                    _message = str(reason)
                    return False, _message

            await _client.change_account(AccountType.DEMO)
            _connected = True
            _message = "Connected to DEMO account; market data only."
            return True, _message

    except Exception as exc:
        _connected = False
        _message = f"{type(exc).__name__}: {exc}"
        return False, _message


async def get_candles(symbol: str, period: int = 60):
    if not _connected or _client is None:
        raise RuntimeError("Quotex DEMO is not connected.")

    symbol = symbol.strip().upper()
    if not symbol:
        raise ValueError("Missing symbol.")

    async with _lock:
        await _client.start_candles_stream(symbol, period)
        data = await _client.get_realtime_candles(symbol, period)

    if not data:
        return []

    if isinstance(data, dict):
        data = list(data.values())

    result = []
    for candle in data:
        if not isinstance(candle, dict):
            continue

        item = {}
        for key in ("time", "open", "high", "low", "close", "volume"):
            value = candle.get(key)
            if value is not None:
                item[key] = value

        if item:
            result.append(item)

    return result[-500:]


def connection_status():
    return {
        "connected": _connected,
        "source": "PyQuotex unofficial",
        "account_mode": "DEMO",
        "read_only": True,
        "message": _message,
    }


async def close_client():
    global _connected, _client

    if _client is not None:
        await _client.close()
        _client = None

    _connected = False
