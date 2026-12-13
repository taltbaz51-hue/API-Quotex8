#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
pkg install -y python unzip
python -m venv .venv 2>/dev/null || true
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m py_compile main.py app.py user_store.py waker_engine.py quotex_client.py
.venv/bin/python -m pytest -q
if [ ! -f .env ]; then
  cat > .env <<'EOF'
SHIBL_DATA_DIR=./data
SHIBL_ALLOW_REGISTRATION=true
SHIBL_REQUIRE_ACTIVATION=true
SHIBL_OWNER_PIN=SHIBL-OWN-7K9P-4M2X
SHIBL_BRIDGE_KEY=CHANGE_ME_TO_A_LONG_RANDOM_SECRET
SHIBL_ADMIN_KEY=CHANGE_ME_TO_ANOTHER_LONG_RANDOM_SECRET
EOF
  BRIDGE="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')"
  ADMIN="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')"
  sed -i "s/CHANGE_ME_TO_A_LONG_RANDOM_SECRET/$BRIDGE/; s/CHANGE_ME_TO_ANOTHER_LONG_RANDOM_SECRET/$ADMIN/" .env
fi
chmod 600 .env
printf '\nنجح فحص الملفات والاختبارات. التشغيل الآن بوضع التحليل فقط.\n'
printf 'افتح http://127.0.0.1:8000 — للإيقاف اضغط CTRL+C.\n'
exec .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
