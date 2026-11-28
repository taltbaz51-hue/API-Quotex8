# SHIBL Trading — Demo Edition

## التشغيل محلياً
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
# Linux/macOS:
export ADMIN_KEY="ضع-مفتاحاً-طويلاً-عشوائياً"
# Windows PowerShell:
# $env:ADMIN_KEY="ضع-مفتاحاً-طويلاً-عشوائياً"
python app.py
```
افتح `http://127.0.0.1:10000`.

## النشر على Render
1. ارفع محتويات المجلد إلى جذر مستودع GitHub.
2. أنشئ Web Service أو استخدم Blueprint من `render.yaml`.
3. بعد النشر، افتح Environment في Render وانسخ قيمة `ADMIN_KEY`.
4. افتح رابط الخدمة وأدخل المفتاح في قسم إعداد الاتصال.
5. افحص `/health` ويجب أن يعيد `ok: true`.

> خطة Render المجانية تستخدم `/tmp` وقاعدة بياناتها مؤقتة وقد تُمسح عند إعادة التشغيل أو إيقاف الخدمة. استخدم قرصاً دائماً وخزّن `DATABASE_PATH` في مسار القرص عند الحاجة إلى حفظ دائم.

## API
- `GET /health`
- `GET /api/status`
- `GET /api/settings` و `PUT /api/settings` (يتطلب المفتاح)
- `GET /api/strategies` و `POST /api/strategies` و `PATCH /api/strategies/<id>`
- `POST /api/connect` و `POST /api/disconnect`
- `POST /api/command` بقيم start / stop / restart
- `POST /api/candles` لإدخال شموع حقيقية من مزود بيانات موثوق
- `GET /api/candles` و `GET /api/signals` و `GET /api/trades`
- `POST /api/demo/trades` لإنشاء سجل محاكاة فقط

مثال إرسال شمعة:
```bash
curl -X POST https://YOUR-SERVICE.onrender.com/api/candles \
  -H "Content-Type: application/json" \
  -H "X-Admin-Key: YOUR_ADMIN_KEY" \
  -d '{"candles":[{"symbol":"EURUSD","timeframe":1,"time":"2026-11-28T12:00:00Z","open":1.05,"high":1.06,"low":1.04,"close":1.055,"volume":100}]}'
```

## حدود النسخة
هذه نسخة تشغيل تجريبي وتحليل بيانات. لا تتصل بحساب Quotex ولا تنفذ صفقات حقيقية، ولا توفر مصدر شموع تلقائياً. يلزم دمج مزود بيانات سوق مرخص ومختبر قبل الاعتماد على الإشارات. لا توجد استراتيجية تضمن الربح.
