# 03 - بررسی فنی Traccar

مخزن: https://github.com/traccar/traccar

Commit ممیزی: 04c7cc82c64f90fcff5633097b2d22e100477136

## جایگاه پروژه

Traccar یک سکوی ردیابی GPS است که برای دریافت موقعیت تجهیزات و دستگاه‌های ردیاب، پردازش داده موقعیت، تولید رویداد و گزارش‌گیری توسعه یافته است. README از پشتیبانی تعداد زیادی پروتکل ردیاب و API مبتنی بر REST صحبت می‌کند.

Traccar برای زیرسامانه ردیابی و مدیریت موقعیت مفید است؛ اما جایگزین موتور ناوبری شهری، گراف معابر یا مسیریابی مبتنی بر قواعد GIS نیست.

## امکانات مرتبط

### 1. دریافت و مدیریت موقعیت

- دریافت پیام از پروتکل‌های مختلف دستگاه‌های GPS.
- نگهداری Position و رویدادهای مرتبط.
- API برای مشاهده موقعیت آخر و موقعیت‌های بازه زمانی.
- پشتیبانی از دیتابیس‌های SQL و پردازش موقعیت‌ها.

### 2. Geofence

فایل‌های اصلی:
- GeofenceResource.java
- GeofenceHandler.java
- GeofenceEventHandler.java
- GeofenceUtil.java

سامانه Geofence برای محدوده‌ها رویداد ورود و خروج تولید می‌کند. در GeofenceEventHandler یک قابلیت مهم وجود دارد: در صورت فعال بودن segment crossing، مسیر مستقیم بین آخرین موقعیت و موقعیت فعلی نیز بررسی می‌شود. این بررسی می‌تواند عبور از یک محدوده باریک را تشخیص دهد، حتی اگر هیچ‌یک از دو نقطه نمونه داخل محدوده نباشند.

این الگو برای هشدار ورود/عبور از محدوده می‌تواند مفید باشد، البته باید با دقت GPS و فاصله زمانی نمونه‌ها ترکیب شود.

### 3. اعلان‌ها

NotificationResource و NotificatorManager برای مدیریت انواع اعلان و ارسال پیام استفاده شده‌اند. این ساختار می‌تواند مرجع مناسبی برای event-to-notification باشد.

### 4. گزارش‌ها و خروجی‌ها

ReportResource و PositionResource قابلیت‌هایی برای بازیابی مسیر و خروجی گرفتن دارند. فایل‌های بررسی‌شده شامل:
- CSV
- GPX
- KML
- گزارش‌های XLSX
- گزارش مسیر، رویداد، Geofence، سفر و خلاصه

دقت شود که وجود خروجی Excel در گزارش‌های Traccar به معنی وجود خروجی GeoJSON آماده برای همه گزارش‌های مورد نیاز پروژه نیست؛ GeoJSON باید به‌صورت جداگانه طراحی شود.

## فایل‌های کلیدی

- src/main/java/org/traccar/api/resource/PositionResource.java
- src/main/java/org/traccar/api/resource/GeofenceResource.java
- src/main/java/org/traccar/api/resource/NotificationResource.java
- src/main/java/org/traccar/api/resource/ReportResource.java
- src/main/java/org/traccar/handler/GeofenceHandler.java
- src/main/java/org/traccar/handler/events/GeofenceEventHandler.java
- src/main/java/org/traccar/helper/model/GeofenceUtil.java
- src/main/java/org/traccar/reports/RouteReportProvider.java
- src/main/java/org/traccar/reports/CsvExportProvider.java
- openapi.yaml

## آنچه برای پروژه تهران نیاز به توسعه دارد

- تبدیل دستگاه/ردیاب به مدل نشست سفر و کاربر اپلیکیشن.
- تطبیق مسیر با گراف معابر و تشخیص جهت خلاف مجاز.
- اعمال ضوابط GIS در محاسبه مسیر، نه فقط بررسی ورود به Fence.
- تعیین confidence و فیلتر GPS قبل از تولید هشدار.
- طراحی SOS شامل ثبت درخواست، ارسال به مخاطب، صف آفلاین و تأیید تحویل.
- خروجی GeoJSON و فیلتر گزارش بر اساس نقطه، خط مسیر و محدوده دلخواه.
- رابط کاربری موبایل و پنل مدیریتی اختصاصی.

## نقاط قوت

- زیرساخت بالغ دریافت و مدیریت موقعیت GPS.
- پیاده‌سازی Geofence و رویدادهای ورود/خروج.
- مدیریت اعلان‌ها و گزارش مسیر.
- API و ساختار داده گسترده.
- مجوز Apache-2.0.

## محدودیت‌ها

- موتور مسیر‌یابی turn-by-turn هسته اصلی این مخزن نیست.
- الگوریتم HMM و تحلیل تناسب روش سفر جزو قابلیت‌های محوری Traccar نیستند.
- مدل دستگاه و خودرو با مدل کاربر/سفر ناوبری مصرف‌کننده متفاوت است.
- برای SOS شخصی، صرفاً وجود Notification کافی نیست؛ وضعیت دریافت و مسیرهای fallback باید طراحی شوند.

## پیشنهاد استفاده

اگر سامانه قرار است ناوگان سازمانی، ردیاب سخت‌افزاری یا تعداد زیادی دستگاه GPS را نیز مدیریت کند، Traccar می‌تواند یک سرویس مستقل قابل بررسی باشد. برای MVP ناوبری شهروندی، بهتر است ابتدا فقط الگوی Geofence، رویداد و گزارش آن مطالعه شود و از وارد کردن کل محصول به معماری اجتناب شود.

منابع:
- https://github.com/traccar/traccar/tree/04c7cc82c64f90fcff5633097b2d22e100477136
- https://github.com/traccar/traccar/blob/04c7cc82c64f90fcff5633097b2d22e100477136/src/main/java/org/traccar/handler/events/GeofenceEventHandler.java
- https://github.com/traccar/traccar/blob/04c7cc82c64f90fcff5633097b2d22e100477136/src/main/java/org/traccar/api/resource/ReportResource.java
- https://github.com/traccar/traccar/blob/04c7cc82c64f90fcff5633097b2d22e100477136/src/main/java/org/traccar/api/resource/PositionResource.java
