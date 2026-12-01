# Shibl Trading — النسخة المطوّرة

## الملفات
- `frontend/index.html`: الواجهة الأصلية بعد إصلاحات الأمان ومنع التداول الوهمي.
- `server/app.py`: API مبدئي آمن (Fail-Closed).
- `server/requirements.txt`: مكتبات السيرفر.
- `render.yaml`: إعداد Render.

## ما تم تحسينه
- إزالة PIN الافتراضي 0000 وعدم تخزين رمز المالك في localStorage.
- منع تشغيل البوت قبل اتصال الوسيط ومزامنة الحساب والأسعار.
- إزالة اختيار الزوج والاتجاه ونسبة النجاح العشوائية.
- إزالة اختبار الربح الوهمي واستبداله بمعاينة للأسد فقط.
- لا تُسجل نتائج التداول إلا برسالة `TRADE_RESULT` موثقة (`verified: true`).
- تعطيل REAL في هذه النسخة إلى أن يجهز موصل منصة موثوق.
- لا تظهر الأرقام على أنها حقيقية إذا لم تصل من مزامنة الحساب.

## تشغيل السيرفر محلياً
```bash
cd server
python -m venv .venv
# Termux/Linux:
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
اختبر:
```bash
curl http://127.0.0.1:5000/health
curl http://127.0.0.1:5000/api/status
```

## نشر Render
- Root Directory: `server`
- Build: `pip install -r requirements.txt`
- Start: `gunicorn app:app`
- أضف الأسرار من Environment في Render فقط، ولا ترفعها إلى GitHub.
- ارفع `frontend/index.html` إلى الاستضافة الثابتة وضع رابط API في إعدادات الواجهة.

## تنبيه تكامل Quotex
هذه الحزمة لا تحتوي موصل Quotex فعلياً؛ لم أختلق اتصالاً أو أسعاراً أو أوامر تداول. السيرفر سيعرض `connected: false` ويرفض الأوامر حتى يتم تركيب موصل حقيقي واختباره على DEMO. لا تضع كلمة مرور Quotex أو cookies أو session tokens في HTML أو GitHub أو localStorage. استخدم تكاملاً مسموحاً وموثقاً من المنصة؛ مكتبات الطرف الثالث غير الرسمية قد تتوقف أو تخالف شروط الاستخدام.
