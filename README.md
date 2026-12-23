# Singer Essam — تطبيق أندرويد أصلي

تطبيق أندرويد مستقل بالكامل بلغة Java، **بدون بايثون وبدون Chaquopy وبدون نقاط**.

## المميزات
- إنشاء أغنية من وصف + قوالب جاهزة عبر محرك التوليد
- مكتبة محلية: تشغيل، غلاف، حذف
- إعدادات بسيطة: عدد المقاطع (1-4)، حفظ الغلاف، مسح المكتبة

## البناء
```bash
export ANDROID_HOME=/path/to/android-sdk
echo "sdk.dir=$ANDROID_HOME" > local.properties
./gradlew :app:assembleDebug
```
