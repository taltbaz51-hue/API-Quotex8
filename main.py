
import os
import time
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Optional, Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from pyquotex.stable_api import Quotex


# ==================================================
# SHIBL API
# ==================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)

log = logging.getLogger("SHIBL")

APP_NAME = "SHIBL API"
APP_VERSION = "2.1.0"

QUOTEX_EMAIL = os.getenv("QUOTEX_EMAIL", "").strip()
QUOTEX_PASSWORD = os.getenv("QUOTEX_PASSWORD", "").strip()

DEFAULT_ASSET = os.getenv("DEFAULT_ASSET", "EURUSD_otc")
DEFAULT_PERIOD = int(os.getenv("DEFAULT_PERIOD", "60"))

ALLOWED_PERIODS = {
    5, 15, 30, 60, 120, 300, 600,
    900, 1800, 3600
}

# ==================================================
# GLOBAL STATE
# ==================================================

client: Optional[Any] = None

connected = False
connecting = False
connection_error = None
last_connection_time = None

connection_lock = asyncio.Lock()
candle_lock = asyncio.Lock()

background_task = None


# ==================================================
# QUOTEX CONNECTION
# ==================================================

async def connect_quotex() -> bool:
    global client
    global connected
    global connecting
    global connection_error
    global last_connection_time

    async with connection_lock:

        if connected and client is not None:
            try:
                if await client.check_connect():
                    return True
            except Exception:
                connected = False

        if connecting:
            return False

        connecting = True

        try:

            if not QUOTEX_EMAIL or not QUOTEX_PASSWORD:
                raise RuntimeError(
                    "Missing QUOTEX_EMAIL or QUOTEX_PASSWORD"
                )

            if client is not None:
                try:
                    await client.close()
                except Exception:
                    pass

            client = Quotex(
                email=QUOTEX_EMAIL,
                password=QUOTEX_PASSWORD,
                lang="en"
            )

            # DEMO ACCOUNT ONLY
            client.account_is_demo = 1

            result = await client.connect()

            if not isinstance(result, tuple) or len(result) < 1:
                raise ConnectionError(
                    "Unexpected Quotex connection response"
                )

            success = result[0]

            if not success:
                message = result[1] if len(result) > 1 else "Login failed"
                raise ConnectionError(str(message))

            if not await client.check_connect():
                raise ConnectionError(
                    "Connection was not confirmed"
                )

            connected = True
            connection_error = None
            last_connection_time = time.time()

            log.info("Quotex connected successfully")

            return True

        except Exception as exc:

            connected = False
            connection_error = str(exc)

            log.exception("Quotex connection failed")

            return False

        finally:
            connecting = False



# ==================================================
# CONNECTION MONITOR
# ==================================================

async def connection_monitor():
    global connected, client

    delay = 5

    while True:
        try:
            if not connected:
                success = await connect_quotex()

                if success:
                    delay = 5
                else:
                    delay = min(delay * 2, 60)

            else:
                if client is None:
                    raise ConnectionError("Client unavailable")

                if not await client.check_connect():
                    raise ConnectionError("Connection lost")

                delay = 5

            await asyncio.sleep(delay)

        except asyncio.CancelledError:
            raise

        except Exception as exc:
            connected = False
            log.warning("Connection monitor: %s", exc)

            await asyncio.sleep(5)


# ==================================================
# MARKET DATA
# ==================================================


async def get_market_candles(
    asset: str,
    period: int,
    offset: int = 3600
):

    if not connected or client is None:
        raise HTTPException(
            status_code=503,
            detail="Quotex is disconnected"
        )

    if period not in ALLOWED_PERIODS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported candle period"
        )

    if not asset or len(asset) > 50:
        raise HTTPException(
            status_code=400,
            detail="Invalid asset"
        )

    offset = max(60, min(offset, 86400))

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

            if isinstance(candles, list):
                return candles

            return list(candles)

        except Exception as exc:

            log.exception("Market data error")

            raise HTTPException(
                status_code=502,
                detail=f"Market data error: {str(exc)}"
            )


# ==================================================
# APP LIFESPAN
# ==================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    global background_task

    log.info("Starting SHIBL API")

    background_task = asyncio.create_task(
        connection_monitor()
    )

    yield

    log.info("Stopping SHIBL API")

    if background_task:

        background_task.cancel()

        try:
            await background_task
        except asyncio.CancelledError:
            pass

    if client is not None:

        try:
            await client.close()
        except Exception:
            pass


# ==================================================
# FASTAPI
# ==================================================

app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="Quotex market data API - DEMO only",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ==================================================
# ROOT
# ==================================================

@app.get("/")
async def root():

    return {
        "name": APP_NAME,
        "version": APP_VERSION,
        "status": "online",
        "broker": "Quotex",
        "mode": "DEMO_ONLY"
    }


# ==================================================
# HEALTH
# ==================================================

@app.get("/health")
async def health():

    return {
        "status": "online",
        "connected": connected,
        "connecting": connecting,
        "last_connection": last_connection_time,
        "error": connection_error,
        "mode": "DEMO_ONLY"
    }


# ==================================================
# CONNECTION STATUS
# ==================================================

@app.get("/api/status")
async def api_status():

    return {
        "success": True,
        "connected": connected,
        "connecting": connecting,
        "authenticated": (
            connected and client is not None
        ),
        "broker": "Quotex",
        "mode": os.getenv(
            "QUOTEX_ACCOUNT_TYPE",
            "PRACTICE"
        ).upper(),
        "account_ready": (
            connected and client is not None
        ),
        "error": connection_error
    }


# ==================================================
# MANUAL CONNECTION
# ==================================================

@app.post("/api/connect")
async def api_connect():

    success = await connect_quotex()

    return {
        "success": success,
        "connected": connected,
        "error": connection_error
    }


# ==================================================
# ASSETS
# ==================================================

@app.get("/api/assets")
async def api_assets():

    if not connected or client is None:
        raise HTTPException(
            status_code=503,
            detail="Quotex disconnected"
        )

    try:

        data = await client.get_all_assets()

        if isinstance(data, dict):
            result = list(data.keys())
        elif isinstance(data, list):
            result = data
        else:
            result = []

        return {
            "success": True,
            "source": "Quotex",
            "count": len(result),
            "assets": result
        }

    except Exception as exc:

        raise HTTPException(
            status_code=502,
            detail=str(exc)
        )


# ==================================================
# CANDLES
# ==================================================

@app.get("/api/candles")
async def api_candles(
    asset: str = DEFAULT_ASSET,
    period: int = DEFAULT_PERIOD,
    offset: int = 3600
):

    data = await get_market_candles(
        asset,
        period,
        offset
    )

    return {
        "success": True,
        "source": "Quotex",
        "asset": asset,
        "period": period,
        "count": len(data),
        "timestamp": time.time(),
        "candles": data
    }


# ==================================================
# WEBSOCKET MARKET STREAM
# ==================================================

@app.websocket("/ws/market")
async def websocket_market(
    websocket: WebSocket,
    asset: str = DEFAULT_ASSET,
    period: int = DEFAULT_PERIOD
):

    await websocket.accept()

    try:

        await websocket.send_json({
            "type": "status",
            "connected": connected,
            "source": "Quotex",
            "mode": "DEMO"
        })

        while True:

            if not connected:

                await websocket.send_json({
                    "type": "connection",
                    "connected": False,
                    "error": connection_error
                })

                await asyncio.sleep(3)
                continue

            try:

                data = await get_market_candles(
                    asset,
                    period,
                    3600
                )

                await websocket.send_json({
                    "type": "candles",
                    "connected": True,
                    "source": "Quotex",
                    "asset": asset,
                    "period": period,
                    "timestamp": time.time(),
                    "candles": data
                })

            except HTTPException as exc:

                await websocket.send_json({
                    "type": "error",
                    "code": exc.status_code,
                    "message": exc.detail
                })

            await asyncio.sleep(2)

    except WebSocketDisconnect:
        log.info("WebSocket client disconnected")

    except Exception:
        log.exception("WebSocket error")

    finally:
        log.info("WebSocket closed")


# ==================================================
# DEMO ORDER MODEL
# ==================================================

class DemoOrder(BaseModel):

    asset: str = Field(min_length=1, max_length=50)

    direction: str

    amount: float = Field(
        gt=0,
        le=10000
    )

    duration: int = Field(
        default=60,
        ge=5,
        le=3600
    )

    account_type: str = "PRACTICE"



# ==================================================
# DEMO / LIVE ORDER
# ==================================================

@app.post("/api/demo/order")
async def demo_order(order: DemoOrder):

    direction = order.direction.upper()

    if direction not in ["CALL", "PUT"]:
        raise HTTPException(
            status_code=400,
            detail="Direction must be CALL or PUT"
        )

    if not connected or client is None:
        raise HTTPException(
            status_code=503,
            detail="Quotex account is not connected"
        )

    try:
        result = await asyncio.to_thread(
            client.buy,
            order.amount,
            order.asset,
            direction,
            order.duration
        )

        return {
            "success": True,
            "status": "submitted",
            "executed": True,
            "simulated": False,
            "order": {
                "asset": order.asset,
                "direction": direction,
                "amount": order.amount,
                "duration": order.duration
            },
            "result": result,
            "timestamp": time.time()
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Order failed: {str(e)}"
        ) 

# ==================================================
# API INFORMATION
# ==================================================

@app.get("/api/info")
async def api_info():

    return {
        "name": APP_NAME,
        "version": APP_VERSION,
        "broker": "Quotex",
        "connection": "pyquotex",
        "market_data": "Broker candles when connected",
        "endpoints": {
            "health": "/health",
            "status": "/api/status",
            "connect": "/api/connect",
            "assets": "/api/assets",
            "candles": "/api/candles",
            "websocket": "/ws/market",
            "demo_order": "/api/demo/order",
            "documentation": "/docs"
        },
        "real_trading": False
    }
