import os
import hmac
import hashlib
from datetime import datetime, timezone
from flask import Flask, jsonify, request
from flask_cors import CORS

app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": os.getenv("FRONTEND_ORIGIN", "*")}})

OWNER_PIN_HASH = os.getenv("OWNER_PIN_HASH", "")
# A real broker adapter must be implemented and configured server-side.
BROKER_ADAPTER = None

def error(message, status=400):
    return jsonify({"accepted": False, "error": message}), status

@app.get("/")
def home():
    return jsonify({"service": "shibl", "status": "online"})

@app.get("/health")
def health():
    return jsonify({"ok": True, "service": "shibl", "time": datetime.now(timezone.utc).isoformat()})

@app.get("/api/status")
def status():
    snapshot = {}
    if BROKER_ADAPTER is not None:
        try:
            snapshot = BROKER_ADAPTER.status() or {}
        except Exception:
            app.logger.exception("Broker status failed")
    account_ready = snapshot.get("account_ready") is True
    market_ready = snapshot.get("market_feed_ready") is True
    return jsonify({
        "service": "shibl",
        "connected": snapshot.get("connected") is True,
        "account_ready": account_ready,
        "market_feed_ready": market_ready,
        "accountMode": snapshot.get("accountMode", "DEMO"),
        "balance": snapshot.get("balance") if account_ready else None,
        "profit": snapshot.get("profit") if account_ready else None,
        "capabilities": snapshot.get("capabilities", {}),
        "message": "Broker adapter is not configured" if BROKER_ADAPTER is None else snapshot.get("message", "")
    })

@app.post("/api/scan")
def scan():
    if BROKER_ADAPTER is None:
        return error("BROKER_ADAPTER_NOT_CONFIGURED; NO SIGNAL GENERATED", 503)
    try:
        result = BROKER_ADAPTER.scan(request.get_json(silent=True) or {})
    except Exception:
        app.logger.exception("Scan failed")
        return error("SCAN_FAILED", 502)
    if not isinstance(result, dict) or result.get("verified") is not True:
        return error("NO_VERIFIED_SIGNAL", 409)
    return jsonify(result)

@app.post("/api/command")
def command():
    if BROKER_ADAPTER is None:
        return error("BROKER_ADAPTER_NOT_CONFIGURED; NO ORDER WAS PLACED", 503)
    body = request.get_json(silent=True) or {}
    if body.get("type") != "EXECUTE_ORDER":
        return error("UNSUPPORTED_COMMAND", 400)
    if body.get("accountMode") != "DEMO":
        return error("REAL_TRADING_DISABLED", 403)
    amount = body.get("fixedAmount")
    if not isinstance(amount, (int, float)) or amount <= 0:
        return error("INVALID_AMOUNT", 400)
    try:
        result = BROKER_ADAPTER.place_demo_order(body)
    except Exception:
        app.logger.exception("Order failed")
        return error("BROKER_ORDER_FAILED", 502)
    if not isinstance(result, dict) or result.get("accepted") is not True or not result.get("order_id"):
        return error("BROKER_DID_NOT_CONFIRM_ORDER", 502)
    return jsonify(result), 202

@app.post("/api/owner/unlock")
def owner_unlock():
    pin = str((request.get_json(silent=True) or {}).get("pin", ""))
    if not OWNER_PIN_HASH:
        return error("OWNER_PIN_NOT_CONFIGURED_ON_SERVER", 503)
    digest = hashlib.sha256(pin.encode()).hexdigest()
    if not hmac.compare_digest(digest, OWNER_PIN_HASH):
        return error("INVALID_OWNER_PIN", 401)
    # Add signed, short-lived session tokens before enabling privileged operations.
    return jsonify({"ok": True, "message": "PIN verified"})

@app.errorhandler(404)
def not_found(_):
    return jsonify({"error": "NOT_FOUND"}), 404

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
