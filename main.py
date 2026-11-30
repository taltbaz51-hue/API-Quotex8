
import os
import time
import json
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from pyquotex.stable_api import Quotex

# ==========================================
# SHIBL API - QUOTEX MARKET DATA SERVER
# ==========================================

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("SHIBL")

EMAIL = os.getenv("QUOTEX_EMAIL", "").strip()
PASSWORD = os.getenv("QUOTEX_PASSWORD", "").strip()

DEFAULT_ASSET = os.getenv("DEFAULT_ASSET", "EURUSD_otc")
DEFAULT_PERIOD = int(os.getenv("DEFAULT_PERIOD", "60"))

client: Optional[Quotex] = None
connected = False
connecting = False
connection_error = None

connection_lock = asyncio.Lock()
candle_lock = asyncio.Lock()
websocket_clients = set()

# ==========================================
# CONNECTION
# ==========================================

async def connect_quotex():
    global client, connected, connecting, connection_error

    async with connection_lock:
        if connected and client:
            try:
                if await client.check_connect():
                    return True
            except Exception:
                pass

        if connecting:
            return False

        connecting = True

        try:
            if not EMAIL or not PASSWORD:
                raise RuntimeError(
                    "QUOTEX_EMAIL or QUOTEX_PASSWORD is missing"
                )

            if client:
                try:
                    await client.close()
                except Exception:
                    pass

            client = Quotex(
                email=EMAIL,
                password=PASSWORD,
                lang="en",
                user_data_dir="/tmp/shibl_browser"
            )

            # DEMO ACCOUNT ONLY
            client.account_is_demo = 1

            ok, message = await client.connect()

            if not ok:
                raise ConnectionError(str(message))

            connected = await client.check_connect()

            if not connected:
                raise ConnectionError(
                    "Quotex authentication was not confirmed"
                )

            connection_error = None
            log.info("Quotex DEMO connection established")

            return True

        except Exception as exc:
            connected = False
            connection_error = str(exc)
            log.exception("Quotex connection failed")
            return False

        finally:
            connecting = False


async def connection_worker():
    delay = 5

    while True:
        try:
            if not connected:
                success = await connect_quotex()
                delay = 5 if success else min(delay * 2, 60)
            else:
                try:
                    if not await client.check_connect():
                        raise ConnectionError("Connection lost")
                except Exception:
                    global connected
                    connected = False

            await asyncio.sleep(delay)

        except asyncio.CancelledError:
            raise

        except Exception:
            log.exception("Connection worker error")
            await asyncio.sleep(10)


# ==========================================
# MARKET DATA
# ==========================================

async def fetch_candles(
    asset: str,
    period: int,
    offset: int = 3600
):
    if not client or not connected:
        raise HTTPException(
            status_code=503,
            detail="Quotex is not connected"
        )

    if period not in [5, 15, 30, 60, 120, 300, 900, 1800, 3600]:
        raise HTTPException(400, "Unsupported candle period")

    async with candle_lock:
        try:
            candles = await client.get_candles(
                asset,
                time.time(),
                offset,
                period
            )

            if candles is None:
                return []

            return candles

        except Exception as exc:
            log.exception("Candle retrieval failed")
            raise HTTPException(502, str(exc))


# ==========================================
# APPLICATION LIFECYCLE
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(connection_worker())

    yield

    task.cancel()

    try:
        await task
    except asyncio.CancelledError:
        pass

    if client:
        try:
            await client.close()
        except Exception:
            pass


app = FastAPI(
    title="SHIBL API",
    version="2.0.0",
    description="Quotex market data API - DEMO only",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# HEALTH
# ==========================================

@app.get("/")
async def home():
    return {
        "server": "SHIBL API",
        "status": "online",
        "mode": "DEMO_ONLY"
    }


@app.get("/health")
async def health():
    return {
        "server": "SHIBL",
        "connected": connected,
        "authenticated": connected,
        "mode": "DEMO_ONLY",
        "error": connection_error
    }


@app.get("/api/status")
async def status():
    return {
        "connected": connected,
        "connecting": connecting,
        "mode": "DEMO",
        "error": connection_error
    }


# ==========================================
# ASSETS
# ==========================================

@app.get("/api/assets")
async def assets():
    if not connected or not client:
        raise HTTPException(503, "Quotex disconnected")

    try:
        data = await client.get_all_assets()

        return {
            "success": True,
            "source": "Quotex",
            "assets": list(data.keys()) if isinstance(data, dict) else data
        }

    except Exception as exc:
        raise HTTPException(502, str(exc))


# ==========================================
# CANDLES
# ==========================================

@app.get("/api/candles")
async def candles(
    asset: str = DEFAULT_ASSET,
    period: int = DEFAULT_PERIOD,
    offset: int = 3600
):
    data = await fetch_candles(asset, period, offset)

    return {
        "success": True,
        "source": "Quotex",
        "asset": asset,
        "period": period,
        "count": len(data),
        "candles": data
    }


# ==========================================
# WEBSOCKET LIVE DATA
# ==========================================

@app.websocket("/ws/market")
async def market_stream(
    websocket: WebSocket,
    asset: str = DEFAULT_ASSET,
    period: int = DEFAULT_PERIOD
):
    await websocket.accept()
    websocket_clients.add(websocket)

    try:
        await websocket.send_json({
            "type": "connection",
            "status": "connected",
            "source": "Quotex",
            "mode": "DEMO"
        })

        while True:
            if not connected:
                await websocket.send_json({
                    "type": "status",
                    "connected": False,
                    "error": connection_error
                })
                await asyncio.sleep(3)
                continue

            data = await fetch_candles(asset, period, 3600)

            await websocket.send_json({
                "type": "candles",
                "source": "Quotex",
                "asset": asset,
                "period": period,
                "timestamp": time.time(),
                "candles": data
            })

            await asyncio.sleep(2)

    except WebSocketDisconnect:
        pass

    except Exception as exc:
        log.warning("WebSocket closed: %s", exc)

    finally:
        websocket_clients.discard(websocket)


# ==========================================
# DEMO ORDER SIMULATOR
# ==========================================

class DemoOrder(BaseModel):
    asset: str
    direction: str
    amount: float = Field(gt=0, le=10000)
    duration: int = Field(default=60, ge=5, le=3600)


@app.post("/api/demo/order")
async def demo_order(order: DemoOrder):

    if order.direction.upper() not in ["CALL", "PUT"]:
        raise HTTPException(400, "Direction must be CALL or PUT")

    return {
        "success": True,
        "status": "simulated",
        "accepted": True,
        "executed": False,
        "simulated": True,
        "mode": "DEMO_ONLY",
        "order": order.model_dump(),
        "timestamp": time.time(),
        "message": "Local simulation only. No order was sent to Quotex."
    }


# ==========================================
# STARTUP MESSAGE
# ==========================================

@app.get("/api/info")
async def info():
    return {
        "name": "SHIBL",
        "version": "2.0.0",
        "broker": "Quotex",
        "market_data": "Quotex connection",
        "stream": "/ws/market",
        "candles": "/api/candles",
        "assets": "/api/assets",
        "orders": "DEMO_SIMULATION_ONLY",
        "real_orders_enabled": False
    }
