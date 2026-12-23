# SingerEssam Android App

تطبيق أندرويد (وليس تشغيل بوت تيليجرام) يقدم نفس منطق/ميزات SingerEssam داخل التطبيق:
- إنشاء أغنية من وصف (توليد + حفظ محلي)
- المكتبة وتشغيل/عرض الأغاني والغلاف
- الرصيد والنقاط
- تحويل نقاط بين مستخدمين (محليًا داخل التطبيق حسب ID)
- لوحة إدارة (PIN افتراضي 1234): شحن نقاط، تغيير سعر الأغنية/التعديل، حد التحويل/الرسوم/عدد المقاطع

## المعمارية
- الواجهة: WebView (ملف `app/src/main/assets/index.html`)
- الخلفية المحلية: Python (Chaquopy) يشغّل خادم محلي `127.0.0.1:8765` (`app_backend.py`) ويعيد استخدام منطق `SingerEssamBot.py` للتوليد/DB/الإعدادات.
- الخدمة: `BackendService` Foreground Service.

## البناء
```bash
export ANDROID_HOME=/path/to/android-sdk
echo "sdk.dir=$ANDROID_HOME" > local.properties
./gradlew :app:assembleDebug
```
