import os
import json
import sqlite3
import secrets
import threading
from datetime import datetime, timezone
from functools import wraps
from contextlib import contextmanager
from flask import Flask, jsonify, request

APP_NAME = "SHIBL Trading API"
DB_PATH = os.getenv("DATABASE_PATH", "shibl.db")
ADMIN_KEY = os.getenv("ADMIN_KEY", "")
ALLOWED_ORIGINS = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "*").split(",") if x.strip()]
app = Flask(__name__)
app.config["JSON_AS_ASCII"] = False
_lock = threading.RLock()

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
DEFAULT_STRATEGIES = [{
    "id": "order-block",
    "name": "Order Block",
    "description": "اكتشاف منطقة آخر شمعة معاكسة قبل حركة كسر هيكل واضحة، ثم انتظار إعادة الاختبار.",
    "enabled": True,
    "config": {"lookback": 20, "displacement_atr": 1.2, "require_retest": True}
}]

def now():
    return datetime.now(timezone.utc).isoformat()

@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS strategies (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
            enabled INTEGER NOT NULL, config TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS candles (
            id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL,
            timeframe INTEGER NOT NULL, candle_time TEXT NOT NULL,
            open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL,
            close REAL NOT NULL, volume REAL, UNIQUE(symbol,timeframe,candle_time)
        );
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL,
            timeframe INTEGER NOT NULL, direction TEXT NOT NULL, strategy_id TEXT NOT NULL,
            entry REAL NOT NULL, zone_low REAL NOT NULL, zone_high REAL NOT NULL,
            candle_time TEXT NOT NULL, created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'NEW'
        );
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT, signal_id INTEGER, symbol TEXT NOT NULL,
            direction TEXT NOT NULL, entry REAL NOT NULL, amount REAL NOT NULL,
            mode TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
            closed_at TEXT, result REAL
        );
        """)
        defaults = {
            "connected": False, "running": False, "mode": "DEMO",
            "started_at": None, "last_command": None, "settings": DEFAULT_SETTINGS,
            "last_candle_at": None
        }
        for key, value in defaults.items():
            con.execute("INSERT OR IGNORE INTO kv(key,value) VALUES(?,?)", (key, json.dumps(value)))
        count = con.execute("SELECT COUNT(*) FROM strategies").fetchone()[0]
        if count == 0:
            for s in DEFAULT_STRATEGIES:
                con.execute("INSERT INTO strategies VALUES(?,?,?,?,?,?)",
                    (s["id"], s["name"], s["description"], 1, json.dumps(s["config"]), now()))

def getv(con, key, fallback=None):
    row = con.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return json.loads(row["value"]) if row else fallback

def setv(con, key, value):
    con.execute("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)))

def fail(message, status=400):
    return jsonify({"ok": False, "error": message, "timestamp": now()}), status

def require_admin(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        supplied = request.headers.get("X-Admin-Key", "")
        if not ADMIN_KEY:
            return fail("ADMIN_KEY غير مضبوط في إعدادات الخادم.", 503)
        if not secrets.compare_digest(supplied, ADMIN_KEY):
            return fail("مفتاح الإدارة غير صحيح.", 401)
        return fn(*args, **kwargs)
    return wrapped

@app.after_request
def cors(resp):
    origin = request.headers.get("Origin", "")
    if "*" in ALLOWED_ORIGINS:
        resp.headers["Access-Control-Allow-Origin"] = "*"
    elif origin in ALLOWED_ORIGINS:
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Vary"] = "Origin"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Admin-Key"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
    return resp

@app.route("/", defaults={"path": ""}, methods=["OPTIONS"])
@app.route("/<path:path>", methods=["OPTIONS"])
def options_handler(path):
    return "", 204

@app.get("/")
def home():
    return jsonify({"name": APP_NAME, "status": "online", "health": "/health",
                    "api": "/api/status", "docs": "راجع README.md"})

@app.get("/health")
@app.get("/api/health")
def health():
    return jsonify({"ok": True, "service": "shibl-api", "timestamp": now()})

@app.get("/api/status")
def status():
    with db() as con:
        return jsonify({"ok": True, "connected": getv(con,"connected",False),
            "running": getv(con,"running",False), "mode": getv(con,"mode","DEMO"),
            "started_at": getv(con,"started_at"), "settings": getv(con,"settings",DEFAULT_SETTINGS),
            "strategy_count": con.execute("SELECT COUNT(*) FROM strategies").fetchone()[0],
            "candle_count": con.execute("SELECT COUNT(*) FROM candles").fetchone()[0],
            "timestamp": now()})

@app.post("/api/connect")
@require_admin
def connect():
    payload = request.get_json(silent=True) or {}
    if str(payload.get("mode","DEMO")).upper() != "DEMO":
        return fail("التداول الحقيقي غير متاح في هذه النسخة. استخدم DEMO.", 403)
    with db() as con:
        setv(con,"connected",True); setv(con,"mode","DEMO")
    return jsonify({"ok":True,"connected":True,"mode":"DEMO","message":"تم الاتصال بوضع المحاكاة."})

@app.post("/api/disconnect")
@require_admin
def disconnect():
    with db() as con:
        setv(con,"connected",False); setv(con,"running",False); setv(con,"started_at",None)
    return jsonify({"ok":True,"connected":False,"running":False,"timestamp":now()})

@app.post("/api/command")
@require_admin
def command():
    p=request.get_json(silent=True) or {}
    action=str(p.get("action",p.get("command",""))).strip().lower()
    if action not in {"start","stop","restart","status"}:
        return fail("الأوامر: start, stop, restart, status.")
    with db() as con:
        connected=getv(con,"connected",False)
        if action in {"start","restart"} and not connected:
            return fail("اتصل بوضع DEMO أولاً عبر /api/connect.",409)
        running = action in {"start","restart"} if action != "status" else getv(con,"running",False)
        setv(con,"running",running)
        setv(con,"started_at",now() if running else None)
        setv(con,"last_command",{"action":action,"at":now()})
    return jsonify({"ok":True,"action":action,"running":running,"mode":"DEMO","timestamp":now(),
                    "note":"المحرك يحلل الشموع الواردة؛ لا يرسل أوامر إلى وسيط خارجي."})

def strategy_dict(row):
    return {"id":row["id"],"name":row["name"],"description":row["description"],
            "enabled":bool(row["enabled"]),"config":json.loads(row["config"]),
            "created_at":row["created_at"]}

@app.get("/api/strategies")
def get_strategies():
    with db() as con:
        rows=con.execute("SELECT * FROM strategies ORDER BY created_at").fetchall()
    return jsonify({"ok":True,"strategies":[strategy_dict(r) for r in rows],"timestamp":now()})

@app.post("/api/strategies")
@require_admin
def add_strategy():
    p=request.get_json(silent=True) or {}
    name=str(p.get("name","")).strip()[:80]
    if not name: return fail("اسم الاستراتيجية مطلوب.")
    sid=secrets.token_urlsafe(9)
    desc=str(p.get("description","")).strip()[:1000]
    config=p.get("config",{})
    if not isinstance(config,dict): return fail("config يجب أن يكون كائناً.")
    with db() as con:
        con.execute("INSERT INTO strategies VALUES(?,?,?,?,?,?)",
                    (sid,name,desc,int(bool(p.get("enabled",True))),json.dumps(config),now()))
    return jsonify({"ok":True,"strategy":{"id":sid,"name":name,"description":desc,
        "enabled":bool(p.get("enabled",True)),"config":config}}),201

@app.patch("/api/strategies/<strategy_id>")
@require_admin
def edit_strategy(strategy_id):
    p=request.get_json(silent=True) or {}
    with db() as con:
        row=con.execute("SELECT * FROM strategies WHERE id=?",(strategy_id,)).fetchone()
        if not row: return fail("الاستراتيجية غير موجودة.",404)
        name=str(p.get("name",row["name"])).strip()[:80]
        desc=str(p.get("description",row["description"])).strip()[:1000]
        enabled=int(bool(p.get("enabled",bool(row["enabled"]))))
        config=p.get("config",json.loads(row["config"]))
        if not isinstance(config,dict): return fail("config يجب أن يكون كائناً.")
        con.execute("UPDATE strategies SET name=?,description=?,enabled=?,config=? WHERE id=?",
                    (name,desc,enabled,json.dumps(config),strategy_id))
    return jsonify({"ok":True,"strategy":{"id":strategy_id,"name":name,"description":desc,
                    "enabled":bool(enabled),"config":config}})

@app.delete("/api/strategies/<strategy_id>")
@require_admin
def delete_strategy(strategy_id):
    if strategy_id=="order-block": return fail("لا يمكن حذف الاستراتيجية الأساسية؛ يمكنك تعطيلها.",409)
    with db() as con:
        cur=con.execute("DELETE FROM strategies WHERE id=?",(strategy_id,))
        if cur.rowcount==0: return fail("الاستراتيجية غير موجودة.",404)
    return jsonify({"ok":True,"deleted":strategy_id})

@app.put("/api/settings")
@require_admin
def update_settings():
    p=request.get_json(silent=True) or {}
    allowed=set(DEFAULT_SETTINGS)
    with db() as con:
        settings=getv(con,"settings",DEFAULT_SETTINGS)
        for key,value in p.items():
            if key not in allowed: continue
            if key=="mode":
                if str(value).upper()!="DEMO": return fail("الوضع المتاح هو DEMO فقط.",403)
                settings[key]="DEMO"; continue
            if key in {"entry_mode","filter_mode","engine_mode"}:
                choices={"entry_mode":{"both","candle_start","wick"},
                         "filter_mode":{"strict","normal","relaxed"},
                         "engine_mode":{"adaptive","fixed"}}
                if value not in choices[key]: return fail("قيمة غير مسموحة للإعداد: "+key)
                settings[key]=value; continue
            try: number=float(value)
            except (TypeError,ValueError): return fail("قيمة رقمية غير صالحة: "+key)
            if number<0: return fail("لا تقبل القيم السالبة: "+key)
            if key=="timeframe_minutes" and (number<1 or number>1440): return fail("الفريم يجب أن يكون بين 1 و1440 دقيقة.")
            if key=="max_trades" and (number<1 or number>100): return fail("max_trades يجب أن يكون بين 1 و100.")
            if key=="risk_per_trade" and number>100: return fail("المخاطرة لا تتجاوز 100%.")
            settings[key]=int(number) if key in {"timeframe_minutes","max_trades"} else number
        setv(con,"settings",settings)
    return jsonify({"ok":True,"settings":settings,"timestamp":now()})

def validate_candle(c):
    try:
        o,h,l,cl=[float(c[k]) for k in ("open","high","low","close")]
        vol=float(c.get("volume",0) or 0)
        ts=str(c["time"])
        symbol=str(c["symbol"]).strip().upper()
        tf=int(c["timeframe"])
    except (KeyError,TypeError,ValueError):
        raise ValueError("كل شمعة تحتاج symbol,timeframe,time,open,high,low,close.")
    if not symbol or len(symbol)>40 or tf<1: raise ValueError("رمز أو فريم غير صالح.")
    if min(o,h,l,cl)<0 or h<max(o,cl,l) or l>min(o,cl,h): raise ValueError("قيم OHLC غير منطقية.")
    return symbol,tf,ts,o,h,l,cl,vol

@app.post("/api/candles")
@require_admin
def ingest_candles():
    p=request.get_json(silent=True) or {}
    items=p if isinstance(p,list) else p.get("candles",[])
    if not isinstance(items,list) or not items or len(items)>500:
        return fail("أرسل من 1 إلى 500 شمعة ضمن candles.")
    inserted=0
    try:
        parsed=[validate_candle(c) for c in items]
    except (ValueError,TypeError) as e:
        return fail(str(e))
    with db() as con:
        for item in parsed:
            cur=con.execute("""INSERT OR IGNORE INTO candles
                (symbol,timeframe,candle_time,open,high,low,close,volume) VALUES(?,?,?,?,?,?,?,?)""",item)
            inserted+=cur.rowcount
        con.execute("""DELETE FROM candles WHERE id NOT IN
            (SELECT id FROM candles ORDER BY id DESC LIMIT 5000)""")
    return jsonify({"ok":True,"received":len(items),"inserted":inserted,
                    "message":"تم حفظ بيانات الشموع. افحص /api/signals للتحليل."})

def detect_order_block(candles, config):
    # Conservative educational detector: break of recent structure after displacement,
    # then retest of the last opposing candle's full range.
    if len(candles)<8: return None
    lookback=max(5,min(int(config.get("lookback",20)),100))
    displacement=max(0.1,float(config.get("displacement_atr",1.2)))
    recent=candles[-(lookback+2):-2]
    if len(recent)<5: return None
    ranges=[max(x["high"]-x["low"],1e-12) for x in candles[-15:]]
    atr=sum(ranges)/len(ranges)
    last=candles[-1]
    prior=candles[-2]
    swing_high=max(x["high"] for x in recent)
    swing_low=min(x["low"] for x in recent)
    # Look for recent displacement candle and preceding opposite candle.
    for i in range(len(candles)-2,max(1,len(candles)-6),-1):
        impulse=candles[i]
        prev=candles[i-1]
        body=abs(impulse["close"]-impulse["open"])
        if body < atr*displacement: continue
        if impulse["close"]>impulse["open"] and impulse["close"]>swing_high and prev["close"]<prev["open"]:
            zl,zh=prev["low"],prev["high"]
            touched=last["low"]<=zh and last["high"]>=zl
            if touched and last["close"]>=zl:
                return {"direction":"CALL","zone_low":zl,"zone_high":zh,"entry":last["close"],"candle_time":last["time"]}
        if impulse["close"]<impulse["open"] and impulse["close"]<swing_low and prev["close"]>prev["open"]:
            zl,zh=prev["low"],prev["high"]
            touched=last["high"]>=zl and last["low"]<=zh
            if touched and last["close"]<=zh:
                return {"direction":"PUT","zone_low":zl,"zone_high":zh,"entry":last["close"],"candle_time":last["time"]}
    return None

@app.get("/api/signals")
def get_signals():
    symbol=request.args.get("symbol","").upper()
    with db() as con:
        q="SELECT * FROM candles"
        args=[]
        if symbol: q+=" WHERE symbol=?"; args.append(symbol)
        q+=" ORDER BY id DESC LIMIT 120"
        rows=con.execute(q,args).fetchall()
        candles=[dict(r) for r in reversed(rows)]
        strategies=con.execute("SELECT * FROM strategies WHERE enabled=1").fetchall()
        existing=con.execute("SELECT * FROM signals ORDER BY id DESC LIMIT 50").fetchall()
    generated=[]
    # Analysis requires an actual candle feed and at least one enabled strategy.
    if candles:
        groups={}
        for c in candles: groups.setdefault((c["symbol"],c["timeframe"]),[]).append(c)
        for (sym,tf),series in groups.items():
            for st in strategies:
                if st["name"].lower().replace(" ","") not in {"orderblock","orderblockstrategy"}: continue
                result=detect_order_block(series,json.loads(st["config"]))
                if not result: continue
                with db() as con:
                    cur=con.execute("""INSERT INTO signals(symbol,timeframe,direction,strategy_id,entry,zone_low,zone_high,candle_time,created_at)
                        SELECT ?,?,?,?,?,?,?,?,? WHERE NOT EXISTS
                        (SELECT 1 FROM signals WHERE symbol=? AND timeframe=? AND candle_time=? AND strategy_id=?)""",
                        (sym,tf,result["direction"],st["id"],result["entry"],result["zone_low"],result["zone_high"],result["candle_time"],now(),
                         sym,tf,result["candle_time"],st["id"]))
                    if cur.rowcount: generated.append({**result,"symbol":sym,"timeframe":tf,"strategy":st["name"]})
    with db() as con:
        rows=con.execute("SELECT * FROM signals ORDER BY id DESC LIMIT 50").fetchall()
    return jsonify({"ok":True,"available":bool(candles),"signals":[dict(r) for r in rows],
        "new_signals":generated,"message":"النتائج مبنية على الشموع المستلمة فقط." if candles else "لا توجد شموع بعد؛ أرسل بيانات عبر POST /api/candles.",
        "timestamp":now()})

@app.get("/api/candles")
def get_candles():
    symbol=request.args.get("symbol","").upper()
    try: limit=max(1,min(int(request.args.get("limit",100)),500))
    except ValueError: return fail("limit غير صالح.")
    with db() as con:
        if symbol:
            rows=con.execute("SELECT * FROM candles WHERE symbol=? ORDER BY id DESC LIMIT ?",(symbol,limit)).fetchall()
        else:
            rows=con.execute("SELECT * FROM candles ORDER BY id DESC LIMIT ?",(limit,)).fetchall()
    return jsonify({"ok":True,"candles":[dict(r) for r in reversed(rows)],"count":len(rows)})

@app.get("/api/trades")
def get_trades():
    with db() as con:
        rows=con.execute("SELECT * FROM trades ORDER BY id DESC LIMIT 200").fetchall()
    return jsonify({"ok":True,"trades":[dict(r) for r in rows],"count":len(rows),"timestamp":now()})

@app.post("/api/demo/trades")
@require_admin
def create_demo_trade():
    p=request.get_json(silent=True) or {}
    try:
        signal_id=int(p["signal_id"]); amount=float(p.get("amount",1))
    except (KeyError,TypeError,ValueError): return fail("signal_id و amount مطلوبان.")
    if amount<=0: return fail("مبلغ الصفقة يجب أن يكون أكبر من صفر.")
    with db() as con:
        if not getv(con,"connected",False) or not getv(con,"running",False):
            return fail("يجب الاتصال وتشغيل المحرك أولاً.",409)
        s=con.execute("SELECT * FROM signals WHERE id=?",(signal_id,)).fetchone()
        if not s: return fail("الإشارة غير موجودة.",404)
        settings=getv(con,"settings",DEFAULT_SETTINGS)
        if con.execute("SELECT COUNT(*) FROM trades WHERE status='OPEN'").fetchone()[0]>=settings["max_trades"]:
            return fail("تم بلوغ الحد الأقصى للصفقات المفتوحة.",409)
        cur=con.execute("""INSERT INTO trades(signal_id,symbol,direction,entry,amount,mode,status,created_at)
            VALUES(?,?,?,?,?,'DEMO','OPEN',?)""",
            (signal_id,s["symbol"],s["direction"],s["entry"],amount,now()))
        tid=cur.lastrowid
    return jsonify({"ok":True,"trade_id":tid,"mode":"DEMO","status":"OPEN",
                    "message":"سجل محاكاة فقط؛ لم يتم إرسال أمر إلى Quotex."}),201

@app.get("/api/settings")
def get_settings():
    with db() as con: settings=getv(con,"settings",DEFAULT_SETTINGS)
    return jsonify({"ok":True,"settings":settings})

@app.errorhandler(404)
def not_found(_): return fail("المسار غير موجود.",404)

@app.errorhandler(405)
def method_not_allowed(_): return fail("طريقة الطلب غير مسموحة.",405)

@app.errorhandler(500)
def server_error(_): return fail("حدث خطأ داخلي في الخادم.",500)

init_db()
if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.getenv("PORT","10000")))
