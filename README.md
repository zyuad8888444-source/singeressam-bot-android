# SingerEssamBot Android (APK)

تطبيق أندرويد يشغّل بوت تيليجرام `SingerEssamBot.py` داخل الهاتف عبر خدمة أمامية (Foreground Service) + Chaquopy.

## التشغيل
1. ثبت APK.
2. افتح التطبيق.
3. تأكد من التوكن/آيدي الأدمن/الدعم.
4. اضغط **تشغيل البوت**.
5. امنح صلاحية الإشعارات، واستثنِ التطبيق من توفير البطارية.

## البناء محليًا
```bash
export ANDROID_HOME=/path/to/android-sdk
echo "sdk.dir=$ANDROID_HOME" > local.properties
./gradlew :app:assembleDebug
```
الخرج: `app/build/outputs/apk/debug/app-debug.apk`

## GitHub Actions
Workflow: `.github/workflows/build-apk.yml` يبني APK debug ويرفعه Artifact وأيضًا يمكن تنزيله من Actions.

## ملاحظات
- البيانات تُحفظ داخل: `Android/data/com.mh.singeressambot/files/botdata/`
- إيقاف البوت من زر الإيقاف أو من إشعار الخدمة.
