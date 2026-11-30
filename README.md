# SHIBL — شبل التداول (نسخة تجريبية)

## الحالة
- تطبيق Android WebView يحمل `app/src/main/assets/index.html`.
- خادم FastAPI في `main.py`.
- `/health` لفحص تشغيل الخادم و`/api/status` لحالة الاتصال.
- `/api/market/candles` يعيد قائمة فارغة ما لم يتم إعداد مزود بيانات موثوق.
- أوامر التداول تسجل محاكاة فقط في الذاكرة.
- الحساب الحقيقي مرفوض من API وزره معطل في الواجهة.
- لا يوجد اتصال بحساب Quotex أو بث شموع حقيقي أو تنفيذ مالي.

## تشغيل API محلياً
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
```
اختبر `http://127.0.0.1:8000/health` ثم `http://127.0.0.1:8000/docs`.

## النشر على Render
اختر New > Blueprint واربط المستودع؛ ملف `render.yaml` يعرّف خدمة API. بعد النشر اختبر `/health`.

## بناء APK
ادفع الملفات إلى فرع `main` ثم افتح GitHub Actions وشغّل **Build SHIBL Demo APK**. بعد النجاح نزّل artifact باسم `SHIBL-DEMO-APK`.

## تنبيه
لا تدخل كلمة مرور Quotex أو SSID. الواجهة الأصلية تختار فرصاً واتجاهات عشوائية للعرض التجريبي، وليست استراتيجية تحليل سوق. لا تستخدمها لاتخاذ قرارات مالية.
