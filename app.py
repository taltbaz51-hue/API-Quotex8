import json
import math
import os
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = Path(__file__).resolve().parent
APP_NAME = "SHIBL Trading API"
DB_PATH = Path(os.getenv("DATABASE_PATH", str(BASE_DIR / "data" / "shibl.db")))
ADMIN_KEY = os.getenv("ADMIN_KEY", "")
ALLOWED_ORIGINS = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "*").split(",") if x.strip()]
MAX_CANDLES = 5000

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["JSON_AS_ASCII"] = False
_db_lock = threading.RLock()

DEFAULT_SETTINGS = {
    "timeframe_minutes": 1,
    "risk_per_trade": 1.0,
    "max_trades": 5,
    "stop_profit": 0.0,
    "stop_loss": 0.0,
    "mode": "DEMO",
    "entry_mode": "both",
    "filter_mode": "strict",
    "engine_mode": "adaptive",
}
DEFAULT_STRATEGY = {
    "id": "order-block",
    "name": "Order Block",
    "description": "كسر هيكل بحركة قوية، ثم إعادة اختبار آخر شمعة معاكسة.",
    "enabled": True,
    "config": {"lookback": 20, "displacement_atr": 1.2, "require_retest": True},
}


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure_db_dir():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def db():
    ensure_db_dir()
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with _db_lock:
            yield conn
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript("""
        CREATE TABLE IF NOT EXISTS kv (
            key TEXT PRIMARY KEY, value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS strategies (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
            enabled INTEGER NOT NULL, config TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS candles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL, timeframe INTEGER NOT NULL, candle_time TEXT NOT NULL,
            open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
            volume REAL NOT NULL DEFAULT 0,
            UNIQUE(symbol, timeframe, candle_time)
        );
        CREATE INDEX IF NOT EXISTS idx_candles_symbol_tf_time
            ON candles(symbol, timeframe, candle_time);
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL, timeframe INTEGER NOT NULL, direction TEXT NOT NULL,
            strategy_id TEXT NOT NULL, entry REAL NOT NULL,
            zone_low REAL NOT NULL, zone_high REAL NOT NULL,
            candle_time TEXT NOT NULL, created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'NEW',
            UNIQUE(symbol, timeframe, strategy_id, candle_time)
        );
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT, signal_id INTEGER,
            symbol TEXT NOT NULL, direction TEXT NOT NULL, entry REAL NOT NULL,
            amount REAL NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL,
            created_at TEXT NOT NULL, closed_at TEXT, result REAL
        );
        """)
        defaults = {
            "connected": False, "running": False, "mode": "DEMO",
            "started_at": None, "last_command": None, "settings": DEFAULT_SETTINGS,
        }
        for key, value in defaults.items():
            con.execute(
                "INSERT OR IGNORE INTO kv(key,value) VALUES(?,?)",
                (key, json.dumps(value, ensure_ascii=False)),
            )
        if con.execute("SELECT COUNT(*) FROM strategies").fetchone()[0] == 0:
            s = DEFAULT_STRATEGY
            con.execute(
                "INSERT INTO strategies VALUES(?,?,?,?,?,?)",
                (s["id"], s["name"], s["description"], 1,
                 json.dumps(s["config"]), utc_now()),
            )


def getv(con, key, fallback=None):
    row = con.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return json.loads(row["value"]) if row else fallback


def setv(con, key, value):
    con.execute(
        """INSERT INTO kv(key,value) VALUES(?,?)
           ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
        (key, json.dumps(value, ensure_ascii=False)),
    )


def fail(message, status=400):
    return jsonify({"ok": False, "error": str(message), "timestamp": utc_now()}), status


def require_admin(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not ADMIN_KEY:
            return fail("ADMIN_KEY غير مضبوط في بيئة السيرفر.", 503)
        supplied = request.headers.get("X-Admin-Key", "")
        if not supplied or not secrets.compare_digest(supplied, ADMIN_KEY):
            return fail("مفتاح الإدارة غير صحيح.", 401)
        return fn(*args, **kwargs)
    return wrapped


@app.after_request
def add_cors_headers(response):
    origin = request.headers.get("Origin", "")
    if "*" in ALLOWED_ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = "*"
    elif origin in ALLOWED_ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Admin-Key"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/", defaults={"path": ""}, methods=["OPTIONS"])
@app.route("/<path:path>", methods=["OPTIONS"])
def options_handler(path):
    return "", 204


@app.get("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")


@app.get("/health")
@app.get("/api/health")
def health():
    try:
        with db() as con:
            con.execute("SELECT 1").fetchone()
        return jsonify({"ok": True, "service": "shibl-api", "database": "ok", "timestamp": utc_now()})
    except Exception:
        app.logger.exception("Health check failed")
        return fail("قاعدة البيانات غير متاحة.", 503)


@app.get("/api/status")
def status():
    with db() as con:
        settings = getv(con, "settings", DEFAULT_SETTINGS)
        return jsonify({
            "ok": True, "name": APP_NAME,
            "connected": getv(con, "connected", False),
            "running": getv(con, "running", False),
            "mode": getv(con, "mode", "DEMO"),
            "started_at": getv(con, "started_at"),
            "settings": settings,
            "strategy_count": con.execute("SELECT COUNT(*) FROM strategies").fetchone()[0],
            "candle_count": con.execute("SELECT COUNT(*) FROM candles").fetchone()[0],
            "signal_count": con.execute("SELECT COUNT(*) FROM signals").fetchone()[0],
            "timestamp": utc_now(),
        })


@app.post("/api/connect")
@require_admin
def connect():
    payload = request.get_json(silent=True) or {}
    if str(payload.get("mode", "DEMO")).upper() != "DEMO":
        return fail("هذه النسخة تدعم وضع DEMO فقط.", 403)
    with db() as con:
        setv(con, "connected", True)
        setv(con, "mode", "DEMO")
    return jsonify({"ok": True, "connected": True, "mode": "DEMO",
                    "message": "تم تفعيل وضع المحاكاة. لا يوجد اتصال تداول حقيقي."})


@app.post("/api/disconnect")
@require_admin
def disconnect():
    with db() as con:
        setv(con, "connected", False)
        setv(con, "running", False)
        setv(con, "started_at", None)
    return jsonify({"ok": True, "connected": False, "running": False})


@app.post("/api/command")
@require_admin
def command():
    payload = request.get_json(silent=True) or {}
    action = str(payload.get("action", "")).strip().lower()
    if action not in {"start", "stop", "restart", "status"}:
        return fail("الأوامر المسموحة: start, stop, restart, status.")
    with db() as con:
        connected = getv(con, "connected", False)
        if action in {"start", "restart"} and not connected:
            return fail("اتصل بوضع DEMO أولاً.", 409)
        running = action in {"start", "restart"} if action != "status" else getv(con, "running", False)
        setv(con, "running", running)
        setv(con, "started_at", utc_now() if running else None)
        setv(con, "last_command", {"action": action, "at": utc_now()})
    return jsonify({
        "ok": True, "action": action, "running": running, "mode": "DEMO",
        "message": "المحرك يستقبل ويحلل بيانات الشموع الفعلية المرسلة إليه فقط؛ لا يرسل أوامر إلى Quotex.",
        "timestamp": utc_now(),
    })


def strategy_to_dict(row):
    return {
        "id": row["id"], "name": row["name"], "description": row["description"],
        "enabled": bool(row["enabled"]), "config": json.loads(row["config"]),
        "created_at": row["created_at"],
    }


@app.get("/api/strategies")
def get_strategies():
    with db() as con:
        rows = con.execute("SELECT * FROM strategies ORDER BY created_at").fetchall()
    return jsonify({"ok": True, "strategies": [strategy_to_dict(r) for r in rows]})


@app.post("/api/strategies")
@require_admin
def add_strategy():
    p = request.get_json(silent=True) or {}
    name = str(p.get("name", "")).strip()[:80]
    if not name:
        return fail("اسم الاستراتيجية مطلوب.")
    config = p.get("config", {})
    if not isinstance(config, dict):
        return fail("config يجب أن يكون كائناً.")
    sid = secrets.token_urlsafe(9)
    description = str(p.get("description", "")).strip()[:1000]
    enabled = bool(p.get("enabled", True))
    with db() as con:
        con.execute(
            "INSERT INTO strategies VALUES(?,?,?,?,?,?)",
            (sid, name, description, int(enabled), json.dumps(config), utc_now()),
        )
    return jsonify({"ok": True, "strategy": {
        "id": sid, "name": name, "description": description,
        "enabled": enabled, "config": config,
    }}), 201


@app.patch("/api/strategies/<strategy_id>")
@require_admin
def edit_strategy(strategy_id):
    p = request.get_json(silent=True) or {}
    with db() as con:
        row = con.execute("SELECT * FROM strategies WHERE id=?", (strategy_id,)).fetchone()
        if not row:
            return fail("الاستراتيجية غير موجودة.", 404)
        name = str(p.get("name", row["name"])).strip()[:80]
        description = str(p.get("description", row["description"])).strip()[:1000]
        config = p.get("config", json.loads(row["config"]))
        if not name or not isinstance(config, dict):
            return fail("اسم أو إعدادات الاستراتيجية غير صالحة.")
        enabled = int(bool(p.get("enabled", bool(row["enabled"]))))
        con.execute(
            "UPDATE strategies SET name=?,description=?,enabled=?,config=? WHERE id=?",
            (name, description, enabled, json.dumps(config), strategy_id),
        )
    return jsonify({"ok": True, "strategy": {
        "id": strategy_id, "name": name, "description": description,
        "enabled": bool(enabled), "config": config,
    }})


@app.delete("/api/strategies/<strategy_id>")
@require_admin
def delete_strategy(strategy_id):
    if strategy_id == "order-block":
        return fail("لا يمكن حذف الاستراتيجية الأساسية؛ يمكن تعطيلها.", 409)
    with db() as con:
        cur = con.execute("DELETE FROM strategies WHERE id=?", (strategy_id,))
        if cur.rowcount == 0:
            return fail("الاستراتيجية غير موجودة.", 404)
    return jsonify({"ok": True, "deleted": strategy_id})


@app.get("/api/settings")
def get_settings():
    with db() as con:
        return jsonify({"ok": True, "settings": getv(con, "settings", DEFAULT_SETTINGS)})


@app.put("/api/settings")
@require_admin
def update_settings():
    p = request.get_json(silent=True) or {}
    if not isinstance(p, dict):
        return fail("أرسل الإعدادات ككائن JSON.")
    choices = {
        "entry_mode": {"both", "candle_start", "wick"},
        "filter_mode": {"strict", "normal", "relaxed"},
        "engine_mode": {"adaptive", "fixed"},
    }
    with db() as con:
        settings = getv(con, "settings", DEFAULT_SETTINGS)
        for key, value in p.items():
            if key not in DEFAULT_SETTINGS:
                continue
            if key == "mode":
                if str(value).upper() != "DEMO":
                    return fail("وضع DEMO فقط متاح في هذه النسخة.", 403)
                settings[key] = "DEMO"
            elif key in choices:
                if value not in choices[key]:
                    return fail("قيمة غير مسموحة للإعداد: " + key)
                settings[key] = value
            else:
                try:
                    number = float(value)
                except (TypeError, ValueError):
                    return fail("قيمة رقمية غير صالحة: " + key)
                if not math.isfinite(number) or number < 0:
                    return fail("القيمة يجب أن تكون رقماً موجباً: " + key)
                if key == "timeframe_minutes" and not 1 <= number <= 1440:
                    return fail("الفريم يجب أن يكون بين 1 و1440 دقيقة.")
                if key == "max_trades" and not 1 <= number <= 100:
                    return fail("عدد الصفقات يجب أن يكون بين 1 و100.")
                if key == "risk_per_trade" and number > 100:
                    return fail("نسبة المخاطرة لا تتجاوز 100.")
                settings[key] = int(number) if key in {"timeframe_minutes", "max_trades"} else number
        setv(con, "settings", settings)
    return jsonify({"ok": True, "settings": settings})


def validate_candle(c):
    if not isinstance(c, dict):
        raise ValueError("كل عنصر شمعة يجب أن يكون كائناً.")
    try:
        o, h, low, close = [float(c[k]) for k in ("open", "high", "low", "close")]
        volume = float(c.get("volume", 0) or 0)
        timeframe = int(c["timeframe"])
        candle_time = str(c["time"]).strip()
        symbol = str(c["symbol"]).strip().upper()
    except (KeyError, TypeError, ValueError):
        raise ValueError("الشمعة تحتاج symbol,timeframe,time,open,high,low,close.")
    values = [o, h, low, close, volume]
    if not all(math.isfinite(x) for x in values):
        raise ValueError("أسعار الشمعة يجب أن تكون أرقاماً صالحة.")
    if not symbol or len(symbol) > 40 or timeframe < 1 or timeframe > 1440 or not candle_time:
        raise ValueError("رمز أو فريم أو وقت الشمعة غير صالح.")
    if min(o, h, low, close, volume) < 0 or h < max(o, close, low) or low > min(o, close, h):
        raise ValueError("قيم OHLC غير منطقية.")
    return symbol, timeframe, candle_time, o, h, low, close, volume


@app.post("/api/candles")
@require_admin
def ingest_candles():
    payload = request.get_json(silent=True)
    items = payload if isinstance(payload, list) else (payload or {}).get("candles", [])
    if not isinstance(items, list) or not 1 <= len(items) <= 500:
        return fail("أرسل من 1 إلى 500 شمعة ضمن candles.")
    try:
        parsed = [validate_candle(item) for item in items]
    except ValueError as exc:
        return fail(str(exc))
    inserted = 0
    with db() as con:
        for item in parsed:
            cur = con.execute(
                """INSERT OR IGNORE INTO candles
                   (symbol,timeframe,candle_time,open,high,low,close,volume)
                   VALUES(?,?,?,?,?,?,?,?)""",
                item,
            )
            inserted += cur.rowcount
        con.execute(
            "DELETE FROM candles WHERE id NOT IN (SELECT id FROM candles ORDER BY id DESC LIMIT ?)",
            (MAX_CANDLES,),
        )
    return jsonify({"ok": True, "received": len(items), "inserted": inserted})


def detect_order_block(candles, config):
    """Conservative OB detector: structure break + displacement + retest."""
    lookback = max(5, min(int(config.get("lookback", 20)), 100))
    displacement = max(0.1, min(float(config.get("displacement_atr", 1.2)), 5.0))
    if len(candles) < max(8, lookback // 2):
        return None
    last = candles[-1]
    # Inspect only recent impulse candidates; use candles before each impulse for structure.
    start = max(1, len(candles) - 5)
    for i in range(len(candles) - 2, start - 1, -1):
        impulse = candles[i]
        previous = candles[i - 1]
        structure = candles[max(0, i - lookback):i]
        if len(structure) < 5:
            continue
        atr_slice = candles[max(0, i - 14):i]
        atr = sum(max(x["high"] - x["low"], 1e-12) for x in atr_slice) / max(1, len(atr_slice))
        body = abs(impulse["close"] - impulse["open"])
        if body < atr * displacement:
            continue
        swing_high = max(x["high"] for x in structure)
        swing_low = min(x["low"] for x in structure)
        if impulse["close"] > impulse["open"] and impulse["close"] > swing_high and previous["close"] < previous["open"]:
            zone_low, zone_high = previous["low"], previous["high"]
            touched = last["low"] <= zone_high and last["high"] >= zone_low
            if touched and last["close"] >= zone_low:
                return {"direction": "CALL", "zone_low": zone_low, "zone_high": zone_high,
                        "entry": last["close"], "candle_time": last["candle_time"]}
        if impulse["close"] < impulse["open"] and impulse["close"] < swing_low and previous["close"] > previous["open"]:
            zone_low, zone_high = previous["low"], previous["high"]
            touched = last["high"] >= zone_low and last["low"] <= zone_high
            if touched and last["close"] <= zone_high:
                return {"direction": "PUT", "zone_low": zone_low, "zone_high": zone_high,
                        "entry": last["close"], "candle_time": last["candle_time"]}
    return None


@app.get("/api/candles")
def get_candles():
    symbol = request.args.get("symbol", "").strip().upper()
    try:
        limit = max(1, min(int(request.args.get("limit", 100)), 500))
    except ValueError:
        return fail("limit غير صالح.")
    with db() as con:
        if symbol:
            rows = con.execute(
                "SELECT * FROM candles WHERE symbol=? ORDER BY id DESC LIMIT ?", (symbol, limit)
            ).fetchall()
        else:
            rows = con.execute("SELECT * FROM candles ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return jsonify({"ok": True, "candles": [dict(r) for r in reversed(rows)], "count": len(rows)})


@app.get("/api/signals")
def get_signals():
    symbol = request.args.get("symbol", "").strip().upper()
    with db() as con:
        query = "SELECT * FROM candles"
        args = []
        if symbol:
            query += " WHERE symbol=?"
            args.append(symbol)
        query += " ORDER BY id DESC LIMIT 500"
        candle_rows = con.execute(query, args).fetchall()
        strategy_rows = con.execute("SELECT * FROM strategies WHERE enabled=1").fetchall()
        settings = getv(con, "settings", DEFAULT_SETTINGS)
    candles = [dict(r) for r in reversed(candle_rows)]
    groups = {}
    for candle in candles:
        groups.setdefault((candle["symbol"], candle["timeframe"]), []).append(candle)
    new_signals = []
    for (sym, tf), series in groups.items():
        for strategy in strategy_rows:
            if strategy["id"] != "order-block" and strategy["name"].lower().replace(" ", "") not in {"orderblock", "orderblockstrategy"}:
                continue
            try:
                result = detect_order_block(series, json.loads(strategy["config"]))
            except (ValueError, TypeError, OverflowError):
                continue
            if not result:
                continue
            with db() as con:
                cur = con.execute(
                    """INSERT OR IGNORE INTO signals
                       (symbol,timeframe,direction,strategy_id,entry,zone_low,zone_high,candle_time,created_at)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (sym, tf, result["direction"], strategy["id"], result["entry"],
                     result["zone_low"], result["zone_high"], result["candle_time"], utc_now()),
                )
                if cur.rowcount:
                    new_signals.append({**result, "symbol": sym, "timeframe": tf, "strategy": strategy["name"]})
    with db() as con:
        rows = con.execute("SELECT * FROM signals ORDER BY id DESC LIMIT 50").fetchall()
    return jsonify({
        "ok": True, "available": bool(candles), "signals": [dict(r) for r in rows],
        "new_signals": new_signals, "mode": settings.get("mode", "DEMO"),
        "message": "التحليل يعتمد على الشموع المستلمة فقط." if candles else "بانتظار مصدر شموع حقيقي؛ لم يتم توليد بيانات وهمية.",
        "timestamp": utc_now(),
    })


@app.get("/api/trades")
def get_trades():
    with db() as con:
        rows = con.execute("SELECT * FROM trades ORDER BY id DESC LIMIT 200").fetchall()
    return jsonify({"ok": True, "trades": [dict(r) for r in rows], "count": len(rows)})


@app.post("/api/demo/trades")
@require_admin
def create_demo_trade():
    p = request.get_json(silent=True) or {}
    try:
        signal_id = int(p["signal_id"])
        amount = float(p.get("amount", 1))
    except (KeyError, TypeError, ValueError):
        return fail("signal_id و amount مطلوبان.")
    if not math.isfinite(amount) or amount <= 0:
        return fail("مبلغ الصفقة يجب أن يكون أكبر من صفر.")
    with db() as con:
        if not getv(con, "connected", False) or not getv(con, "running", False):
            return fail("يجب الاتصال وتشغيل محرك DEMO أولاً.", 409)
        signal = con.execute("SELECT * FROM signals WHERE id=?", (signal_id,)).fetchone()
        if not signal:
            return fail("الإشارة غير موجودة.", 404)
        settings = getv(con, "settings", DEFAULT_SETTINGS)
        opened = con.execute("SELECT COUNT(*) FROM trades WHERE status='OPEN'").fetchone()[0]
        if opened >= int(settings.get("max_trades", 5)):
            return fail("تم بلوغ الحد الأقصى للصفقات المفتوحة.", 409)
        cur = con.execute(
            """INSERT INTO trades(signal_id,symbol,direction,entry,amount,mode,status,created_at)
               VALUES(?,?,?,?,?,'DEMO','OPEN',?)""",
            (signal_id, signal["symbol"], signal["direction"], signal["entry"], amount, utc_now()),
        )
    return jsonify({"ok": True, "trade_id": cur.lastrowid, "mode": "DEMO",
                    "status": "OPEN", "message": "سجل محاكاة فقط؛ لم يتم إرسال أمر إلى Quotex."}), 201


@app.errorhandler(404)
def not_found(_error):
    if request.path.startswith("/api/"):
        return fail("المسار غير موجود.", 404)
    return fail("الصفحة غير موجودة.", 404)


@app.errorhandler(405)
def method_not_allowed(_error):
    return fail("طريقة الطلب غير مسموحة.", 405)


@app.errorhandler(500)
def server_error(_error):
    app.logger.exception("Unhandled server error")
    return fail("حدث خطأ داخلي. راجع سجلات Render للتفاصيل.", 500)


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")), debug=False)
