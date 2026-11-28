from typing import Any, Dict
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="SHIBL API", version="1.0.0")

# يسمح لواجهة HTML بالاتصال بهذا السيرفر من المتصفح.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # للإنتاج: استبدلها بعنوان واجهتك فقط
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ConnectRequest(BaseModel):
    accountMode: str = "DEMO"

class CommandRequest(BaseModel):
    # نستقبل أوامر الواجهة، لكن لا ننفذ صفقات حقيقية بهذا الهيكل.
    model_config = {"extra": "allow"}
    type: str = Field(default="UNKNOWN")

@app.get("/")
async def home():
    return {
        "app": "SHIBL",
        "status": "success",
        "message": "API is running",
        "mode": "DEMO_ONLY",
    }

@app.get("/health")
async def health():
    return {"status": "ok", "mode": "DEMO_ONLY"}

@app.post("/api/connect")
async def connect(request: ConnectRequest):
    mode = "REAL" if request.accountMode.upper() == "REAL" else "DEMO"
    return {
        "status": "success",
        "connected": True,
        "mode": "DEMO_ONLY",
        "accountMode": mode,
        "balance": 0,
        "profit": 0,
        "accounts": [],
        "message": "واجهة API متصلة؛ لا يوجد ربط فعلي بحساب Quotex أو تنفيذ صفقات.",
    }

@app.post("/api/command")
async def command(request: CommandRequest):
    payload: Dict[str, Any] = request.model_dump()
    return {
        "status": "received",
        "accepted": False,
        "executed": False,
        "mode": "DEMO_ONLY",
        "command": payload.get("type", "UNKNOWN"),
        "message": "تم استلام الأمر فقط. التنفيذ غير مفعّل حتى إضافة محرك تداول وربطه بمصدر بيانات موثوق.",
    }
