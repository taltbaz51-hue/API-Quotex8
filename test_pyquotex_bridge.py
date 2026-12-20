"""Unit tests for the unofficial pyquotex bridge using a fake library (no network, no Quotex)."""
import asyncio
import sys
import time
import types

import quotex_client as qc


class FakeQuotex:
    def __init__(self, email, password, lang="en"):
        self.mode = None
        self.sent = []

    async def connect(self):
        return True, "ok"

    def change_account(self, mode):
        self.mode = mode

    async def get_balance(self):
        return 9876.5

    async def get_all_assets(self):
        return [
            [1, "EURUSD", "EUR/USD", 0, 0, 85, 0, 0, 0, 0, 0, 0, 0, 0, True],
            [2, "EURUSD_otc", "EUR/USD OTC", 0, 0, 80, 0, 0, 0, 0, 0, 0, 0, 0, False],
        ]

    async def get_candles(self, asset, end, offset, period):
        base = int(time.time()) // period * period
        return [{"time": base - period * (60 - i), "open": 1.0, "high": 1.1, "low": 0.9, "close": 1.05}
                for i in range(60)]

    async def buy(self, amount, asset, direction, duration):
        self.sent.append((amount, asset, direction, duration))
        return True, {"id": "abc123"}

    async def check_win(self, oid):
        return True

    async def close(self):
        return None


def _install(monkeypatch):
    pkg = types.ModuleType("pyquotex")
    api = types.ModuleType("pyquotex.stable_api")
    api.Quotex = FakeQuotex
    monkeypatch.setitem(sys.modules, "pyquotex", pkg)
    monkeypatch.setitem(sys.modules, "pyquotex.stable_api", api)
    monkeypatch.setenv("SHIBL_QUOTEX_MODE", "pyquotex")
    monkeypatch.setenv("QUOTEX_EMAIL", "a@b.c")
    monkeypatch.setenv("QUOTEX_PASSWORD", "pw")
    monkeypatch.delenv("SHIBL_ALLOW_REAL", raising=False)
    qc._PYQ.update(client=None, mode=None, connected=False, lock=None)


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def test_default_mode_stays_disabled(monkeypatch):
    monkeypatch.delenv("SHIBL_QUOTEX_MODE", raising=False)
    ok, _ = run(qc.connect_account("PRACTICE"))
    assert ok is False and qc.connection_status()["connected"] is False


def test_demo_connect_assets_candles_order(monkeypatch):
    _install(monkeypatch)
    ok, _ = run(qc.connect_account("PRACTICE"))
    assert ok and qc.connection_status()["account_mode"] == "PRACTICE"
    assert run(qc.get_account())["balance"] == 9876.5
    std = run(qc.get_assets("STANDARD"))
    otc = run(qc.get_assets("OTC"))
    assert [a["symbol"] for a in std] == ["EURUSD"] and std[0]["is_open"] is True
    assert [a["symbol"] for a in otc] == ["EURUSD_otc"] and otc[0]["is_open"] is False
    assert len(run(qc.get_candles("EURUSD", 60))) == 60
    info = run(qc.place_order("EURUSD", "CALL", 5, 60))
    assert info["id"] == "abc123"
    assert qc._PYQ["client"].sent == [(5.0, "EURUSD", "call", 60)]


def test_real_is_locked_by_default(monkeypatch):
    _install(monkeypatch)
    ok, msg = run(qc.connect_account("REAL"))
    assert ok is False and "REAL" in msg


def test_missing_credentials_or_library_fail_closed(monkeypatch):
    _install(monkeypatch)
    monkeypatch.setenv("QUOTEX_PASSWORD", "")
    ok, _ = run(qc.connect_account("PRACTICE"))
    assert ok is False
