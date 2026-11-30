
from typing import Any, Dict
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field


app = FastAPI(
    title="SHIBL API",
    version="1.1.0",
    description="SHIBL API - safe trading integration foundation"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class ConnectRequest(BaseModel):
    accountMode: str = "DEMO"


class CommandRequest(BaseModel):
    model_config = {"extra": "allow"}
    type: str = Field(default="UNKNOWN")


@app.get("/")
async def home():
    return {
        "app": "SHIBL",
        "status": "success",
        "message": "SHIBL API is running",
        "mode": "DEMO_ONLY",
        "version": "1.1.0"
    }


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "mode": "DEMO_ONLY",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.get("/api/status")
async def api_status():
    return {
        "server": "online",
        "market_data": "NOT_CONNECTED",
        "quotex": "NOT_CONNECTED",
        "trade_execution": "DISABLED",
        "mode": "DEMO_ONLY"
    }


@app.post("/api/connect")
async def connect(request: ConnectRequest):
    return {
        "status": "success",
        "connected": False,
        "mode": "DEMO_ONLY",
        "accountMode": request.accountMode.upper(),
        "balance": 0,
        "profit": 0,
        "accounts": [],
        "message": "السيرفر يعمل، لكن لم يتم ربط حساب Quotex بعد."
    }


@app.post("/api/command")
async def command(request: CommandRequest):
    payload: Dict[str, Any] = request.model_dump()

    return {
        "status": "rejected",
        "accepted": False,
        "executed": False,
        "mode": "DEMO_ONLY",
        "command": payload.get("type", "UNKNOWN"),
        "message": "التنفيذ معطل حتى إعداد اتصال موثوق واختباره."
    }
