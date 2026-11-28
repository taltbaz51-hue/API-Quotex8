import os
import secrets
import threading
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, jsonify, request

app = Flask(__name__)
app.config["JSON_AS_ASCII"] = False

ADMIN_KEY = os.getenv("ADMIN_KEY", "")
_lock = threading.RLock()
_state = {
    "connected": False,
    "running": False,
    "mode": "DEMO",
    "started_at": None,
    "last_command": None,
    "strategies": [{
        "id": "default",
        "name": "Order Block",
        "description": "قالب قابل للتخصيص؛ لا يصدر إشارات قبل ربط مصدر شموع موثوق.",
        "enabled": True,
    }],
    "settings": {
        "timeframe_minutes": 1,
        "risk_per_trade": 1,
        "max_trades": 5,
        "stop_profit": 0,
        "stop_loss": 0,
    },
    "trades": [],
}

def utc_now():
    return datetime.now(timezone.utc).isoformat()

def error(message, status=400):
    return jsonify({"ok": False, "error": message, "timestamp": utc_now()}), status

def require_admin(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        supplied = request.headers.get("X-Admin-Key", "")
        if not ADMIN_KEY:
            return error("ADMIN_KEY غير مضبوط في إعدادات Render.", 503)
        if not secrets.compare_digest(supplied, ADMIN_KEY):
            return error("مفتاح الإدارة غير صحيح.", 401)
        return fn(*args, **kwargs)
    return wrapper

@app.after_request
def cors(response):
    origin = request.headers.get("Origin", "")
    if origin.startswith(("https://", "http://localhost")):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Admin-Key"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, OPTIONS"
    return response

@app.route("/", methods=["OPTIONS"])
@app.route("/<path:path>", methods=["OPTIONS"])
def options_handler(path=None):
    return ("", 204)

@app.get("/")
def home():
    return jsonify({
        "name": "Shibl Trading API",
        "status": "online",
        "health": "/health",
        "api": "/api/status",
        "message": "السيرفر يعمل. الواجهة الأمامية تُقدَّم من index.html.",
    })

@app.get("/health")
@app.get("/api/health")
def health():
    return jsonify({"ok": True, "service": "shibl-api", "timestamp": utc_now()})

@app.get("/api/status")
def status():
    with _lock:
        return jsonify({
            "ok": True,
            "connected": _state["connected"],
            "running": _state["running"],
            "mode": _state["mode"],
            "started_at": _state["started_at"],
            "settings": dict(_state["settings"]),
            "strategy_count": len(_state["strategies"]),
            "timestamp": utc_now(),
        })

@app.post("/api/connect")
@require_admin
def connect():
    payload = request.get_json(silent=True) or {}
    mode = str(payload.get("mode", "DEMO")).upper()
    if mode != "DEMO":
        return error("التشغيل الحقيقي غير مفعّل. استخدم DEMO حتى تتم إضافة تكامل موثوق واختباره.", 403)
    with _lock:
        _state["connected"] = True
        _state["mode"] = "DEMO"
    return jsonify({
        "ok": True, "connected": True, "mode": "DEMO",
        "message": "تم الاتصال بخادم شبل التجريبي.",
        "timestamp": utc_now(),
    })

@app.post("/api/disconnect")
@require_admin
def disconnect():
    with _lock:
        _state["connected"] = False
        _state["running"] = False
        _state["started_at"] = None
    return jsonify({"ok": True, "connected": False, "running": False, "timestamp": utc_now()})

@app.post("/api/command")
@require_admin
def command():
    payload = request.get_json(silent=True) or {}
    action = str(payload.get("action", payload.get("command", ""))).strip().lower()
    if action not in {"start", "stop", "restart", "status"}:
        return error("الأوامر المسموحة: start, stop, restart, status.")
    with _lock:
        if action in {"start", "restart"}:
            if not _state["connected"]:
                return error("اتصل بالسيرفر أولاً عبر /api/connect.", 409)
            _state["running"] = True
            _state["started_at"] = utc_now()
        elif action == "stop":
            _state["running"] = False
            _state["started_at"] = None
        _state["last_command"] = {"action": action, "at": utc_now()}
        return jsonify({
            "ok": True, "action": action, "running": _state["running"],
            "mode": _state["mode"], "timestamp": utc_now(),
        })

@app.get("/api/strategies")
def get_strategies():
    with _lock:
        return jsonify({"ok": True, "strategies": _state["strategies"], "timestamp": utc_now()})

@app.post("/api/strategies")
@require_admin
def save_strategy():
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name", "")).strip()[:80]
    description = str(payload.get("description", "")).strip()[:1000]
    if not name:
        return error("اسم الاستراتيجية مطلوب.")
    strategy = {
        "id": secrets.token_urlsafe(8),
        "name": name,
        "description": description,
        "enabled": bool(payload.get("enabled", True)),
    }
    with _lock:
        _state["strategies"].append(strategy)
    return jsonify({"ok": True, "strategy": strategy}), 201

@app.get("/api/trades")
def get_trades():
    with _lock:
        return jsonify({
            "ok": True, "trades": _state["trades"],
            "count": len(_state["trades"]), "timestamp": utc_now(),
        })

@app.get("/api/signals")
def get_signals():
    # Do not fabricate market prices or trading signals.
    return jsonify({
        "ok": True, "signals": [], "available": False,
        "message": "مصدر الشموع الحية غير مربوط بعد؛ لن يتم اختلاق إشارات.",
        "timestamp": utc_now(),
    })

@app.put("/api/settings")
@require_admin
def update_settings():
    payload = request.get_json(silent=True) or {}
    allowed = {"timeframe_minutes", "risk_per_trade", "max_trades", "stop_profit", "stop_loss"}
    with _lock:
        for key in allowed:
            if key in payload:
                try:
                    value = float(payload[key])
                except (TypeError, ValueError):
                    return error("قيمة إعداد غير صالحة: " + key)
                if value < 0:
                    return error("لا يمكن أن تكون القيمة سالبة: " + key)
                _state["settings"][key] = int(value) if key in {"timeframe_minutes", "max_trades"} else value
        return jsonify({"ok": True, "settings": dict(_state["settings"]), "timestamp": utc_now()})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
