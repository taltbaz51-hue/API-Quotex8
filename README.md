# SHIBL — شبل التداول

مشروع Android WebView + FastAPI. هذه النسخة تصلح بنية المشروع وتوفر واجهة API تجريبية فقط.

## الحالة الحالية

- واجهة SHIBL: `index.html`، وتُنسخ تلقائياً إلى أصول تطبيق Android.
- تطبيق Android: `app/src/main/` مع `AndroidManifest.xml` و`MainActivity.java`.
- API: `main.py` مع `/health` و`/api/status` وواجهات السوق التجريبية.
- أوامر `EXECUTE_ORDER` في وضع DEMO تُسجل كسجل محاكاة فقط؛ لا ترسل أوامر إلى منصة.
- اختيار REAL مرفوض من الخادم.
- لا يوجد حالياً مزود شموع حي ولا جلسة Quotex ولا تنفيذ حقيقي. واجهة `/api/market/candles` ترجع قائمة فارغة بدلاً من اختلاق بيانات.

## تشغيل API محلياً

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
```

اختبر: `http://127.0.0.1:8000/health` و`http://127.0.0.1:8000/docs`.

## النشر على Render

1. ارفع محتويات المستودع إلى جذر GitHub.
2. في Render اختر **New > Blueprint** وحدد المستودع؛ سيقرأ `render.yaml`.
3. بعد النشر اختبر `/health` ثم `/api/status`.
4. انسخ عنوان الخدمة إلى حقل رابط API في إعدادات المالك داخل التطبيق.

## بناء APK عبر GitHub Actions

1. ارفع الملفات إلى فرع `main`.
2. افتح تبويب Actions وشغّل **Build SHIBL APK**.
3. نزّل artifact باسم `SHIBL-APK` بعد نجاح البناء.

## تنبيه أمان ووظائف

لا تدخل بيانات دخول Quotex أو SSID في هذا الإصدار. لا توجد مكتبة اتصال Quotex معتمدة ومهيأة هنا. لا يمكن اعتبار إشارات الواجهة أو بيانات المحاكاة بيانات سوق حقيقية. لا تفعّل أموالاً حقيقية؛ يلزم أولاً مصدر بيانات موثوق، وتحقق من شروط المنصة، واختبارات منفصلة قبل أي تكامل.
