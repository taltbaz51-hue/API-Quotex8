ffrom typing import Any, Dict
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(
    title="SHIBL API",
    version="1.0.0"
)


app = FastAPI(
    title="SHIBL API",
    version="1.2.0",
    description="SHIBL demo-only API. No Quotex login or live order execution is implemented.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict to your app domain before public production use.
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class ConnectRequest(BaseModel):
    accountMode: Literal["DEMO", "REAL"] = "DEMO"


class CommandRequest(BaseModel):
    model_config = {"extra": "allow"}
    type: str = Field(default="UNKNOWN", min_length=1, max_length=64)
    accountMode: str = "DEMO"
    pair: str | None = None
    direction: str | None = None
    timeframe: str | None = None
    durationSeconds: int | None = Field(default=None, ge=1, le=86400)
    fixedAmount: float | None = Field(default=None, ge=0, le=100000)


DEMO_ORDERS: list[dict[str, Any]] = []


@app.get("/")
async def home():
    return {
        "app": "SHIBL",
        "status": "online",
        "mode": "DEMO_ONLY",
        "version": app.version,
        "notice": "Quotex is not connected; no real trades are possible.",
    }


@app.get("/health")
async def health():
    return {"status": "ok", "mode": "DEMO_ONLY", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/api/status")
async def api_status():
    return {
        "server": "online",
        "market_data": "NOT_CONNECTED",
        "quotex": "NOT_CONNECTED",
        "trade_execution": "SIMULATION_ONLY",
        "mode": "DEMO_ONLY",
    }


@app.post("/api/connect")
async def connect(request: ConnectRequest):
    if request.accountMode == "REAL":
        raise HTTPException(status_code=403, detail="الحساب الحقيقي معطل. هذا الإصدار تجريبي فقط.")
    return {
        "status": "success",
        "connected": False,
        "mode": "DEMO_ONLY",
        "accountMode": "DEMO",
        "balance": 0,
        "profit": 0,
        "accounts": [],
        "message": "اتصلت بواجهة SHIBL التجريبية فقط؛ لم يتم الاتصال بمنصة Quotex.",
    }


@app.get("/api/market/status")
async def market_status():
    return {"connected": False, "source": None, "status": "UNAVAILABLE", "message": "لا يوجد مزود بيانات سوق موصول حالياً."}


@app.get("/api/market/candles")
async def market_candles(symbol: str = "EURUSD", timeframe: str = "1m", limit: int = Query(default=100, ge=1, le=500)):
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "candles": [],
        "connected": False,
        "message": "لا توجد شموع حقيقية: لم يتم إعداد مصدر بيانات موثوق.",
    }


@app.get("/api/demo/orders")
async def demo_orders():
    return {"mode": "DEMO_ONLY", "orders": DEMO_ORDERS[-100:]}


@app.post("/api/command")
async def command(request: CommandRequest):
    payload: Dict[str, Any] = request.model_dump()
    command_type = payload.get("type", "UNKNOWN").upper()

    if payload.get("accountMode", "DEMO").upper() == "REAL":
        return {
            "status": "rejected", "accepted": False, "executed": False,
            "mode": "DEMO_ONLY", "command": command_type,
            "message": "مرفوض: التداول الحقيقي غير متاح في هذا الإصدار.",
        }

    if command_type == "EXECUTE_ORDER":
        if not payload.get("pair") or payload.get("direction") not in {"BUY", "SELL"}:
            raise HTTPException(status_code=422, detail="بيانات الأمر التجريبي غير مكتملة.")
        order = {
            "id": str(uuid4()),
            "pair": payload["pair"],
            "direction": payload["direction"],
            "timeframe": payload.get("timeframe"),
            "amount": payload.get("fixedAmount", 0),
            "status": "SIMULATED_NOT_SENT",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        DEMO_ORDERS.append(order)
        return {
            "status": "simulated", "accepted": True, "executed": False,
            "simulated": True, "mode": "DEMO_ONLY", "order": order,
            "message": "تم تسجيل أمر محاكاة محلياً فقط؛ لم يُرسل إلى Quotex.",
        }

    return {
        "status": "accepted", "accepted": True, "executed": False,
        "simulated": True, "mode": "DEMO_ONLY", "command": command_type,
        "message": "تم استلام الأمر التجريبي؛@app.websocket("/api/market/stream"}
   
    
    async def market_stream(websocket: WebSocket):   
    await websocket.accept()
    symbol = websocket.query_params.get("symbol", "EURUSD")
    period = int(websocket.query_params.get("timeframe", "60"))

    try:
        while True:
            candles = await quotex_client.get_candles(symbol, period)
            await websocket.send_json({
                "type": "candles",
                "symbol": symbol,
                "timeframe": period,
                "candles": candles,
            })
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        return
    except Exception as exc:
        await websocket.send_json({
            "type": "error",
            "message": str(exc),
        })
        await websocket.close(code=1011) لا يوجد اتصال بحساب Quotex.",
    }
