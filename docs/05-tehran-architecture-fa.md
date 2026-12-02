# 05 - معماری فنی پیشنهادی سامانه تهران

## اصول طراحی

1. موتور مسیریابی، قواعد GIS، سرویس هشدار و اپلیکیشن از هم جدا باشند.
2. داده مکانی اختصاصی کارفرما منبع حاکم بر ضوابط اختصاصی باشد.
3. قواعد قانونی و محدودیت معابر قطعی و قابل توضیح باشند؛ مدل ML صرفاً مکمل تصمیم باشد.
4. کیفیت GPS و confidence در تمام تصمیم‌های موقعیت‌محور لحاظ شوند.
5. هر رخداد مهم شامل منبع داده، نسخه لایه، زمان، confidence و علت تصمیم باشد.
6. ذخیره اطلاعات مکانی کاربر حداقلی، شفاف و تحت کنترل دسترسی باشد.

## نمای سطح بالا

~~~text
Mobile Web / Android App
  |-- MapLibre map
  |-- GPS & permission manager
  |-- route preview / turn-by-turn
  |-- SOS client and offline outbox
  |
API Gateway / Authentication
  |
  +-- User & Trip Service
  +-- Search / Geocoding Adapter
  +-- Routing Orchestrator
  |     +-- ORS / Valhalla / GraphHopper Adapter
  |     +-- GIS Restriction Compiler
  |     +-- Alternative Route Ranker
  |
  +-- Location Ingestion
  |     +-- GPS Quality Filter
  |     +-- HMM Map Matching
  |     +-- Route Progress / Off-route Detector
  |     +-- Direction & Restriction Rules
  |
  +-- Alert / SOS Service
  +-- GIS Admin & Versioning
  +-- Reporting / Export
  |
PostgreSQL + PostGIS
Redis / Queue
Object Storage for original GIS files
Observability, audit log, metrics
~~~

## فناوری پیشنهادی

| لایه | گزینه شروع | دلیل |
|---|---|---|
| پایگاه داده | PostgreSQL + PostGIS | هندسه، ایندکس مکانی، پرس‌وجوی تقاطع و محدوده |
| API | FastAPI | APIهای دامنه GIS، موقعیت و گزارش |
| Routing | ORS self-hosted یا Valhalla | محاسبه مسیر و مدیریت پروفایل |
| Map Matching | HMM/Viterbi، الهام از HDMap-Lab | اتصال موقعیت GPS به معبر واقعی |
| نقشه | MapLibre | نمایش نقشه و لایه‌های برداری |
| کش و صف | Redis + worker queue | صف رویداد، پردازش async و cache |
| Frontend | React/TypeScript | اپ واکنش‌گرا و پنل مدیریتی |
| پایش | OpenTelemetry و ابزار metrics/logging | رصد تأخیر، خطا و کیفیت سرویس |

این انتخاب‌ها پیشنهاد معماری‌اند، نه ادعای انجام استقرار یا تست کارایی.

## مدل داده مکانی پیشنهادی

### RoadSegment

حداقل فیلدهای مورد نیاز:

- id پایدار و شناسه منبع
- geom از نوع LineString
- source و source_version
- road_class و road_type
- direction / one_way
- access restrictions
- speed_limit و vehicle restrictions
- bridge / tunnel / layer
- turn restrictions
- valid_from و valid_to
- confidence و last_verified_at

### GIS Rule

- id و نام قاعده
- geometry و geometry_type
- rule_type: deny, warn, prefer, speed_limit, direction
- vehicle/mode scope
- time window و calendar
- priority و severity
- source_layer_id و layer_version
- enabled و effective_at

### Location Sample

- trip_id و user_id با شناسه‌های مستعار
- coordinate و timestamp
- accuracy_m
- speed و bearing
- provider/device metadata در حد ضرورت
- accepted/rejected reason
- retention class

### Trip Event

- event_type
- trip_id
- observed_at
- location reference
- road_segment_id
- rule_id و rule_version
- confidence
- notification status
- acknowledgement timestamp

## مسیر و اعمال قواعد GIS

دو نوع محدودیت باید تفکیک شوند:

### محدودیت سخت

نمونه: ورود خودرو به معبر ممنوع، جهت یک‌طرفه، محدودیت نوع وسیله نقلیه یا بسته‌بودن رسمی معبر.

این محدودیت‌ها باید پیش از انتخاب مسیر به graph/edge restriction تبدیل شوند. صرف نمایش Polygon روی نقشه کافی نیست. خروجی مسیر باید با قوانین کنترل شود و اگر موتور مسیر نمی‌تواند قاعده را اعمال کند، لایه Validation مستقل باید مسیر را رد یا اصلاح کند.

### محدودیت نرم

نمونه: ترجیح معبر کم‌ترافیک، مسیر روشن‌تر یا دوری از محدوده‌ای که فقط توصیه به پرهیز دارد.

این عوامل می‌توانند به cost/weight تبدیل شوند، با این شرط که وزن‌دهی هیچ‌گاه محدودیت سخت را خنثی نکند.

### کنترل پس از محاسبه

برای هر مسیر محاسبه‌شده:
1. هندسه را به قطعات معبر نگاشت کنید.
2. تقاطع مسیر با قواعد GIS را بررسی کنید.
3. جهت، turn restriction و دسترسی را کنترل کنید.
4. هشدار/خطای قابل توضیح ایجاد کنید.
5. فقط مسیرهای معتبر را به کاربر نشان دهید.

## Map Matching و کاهش خطای GPS

پیشنهاد: ترکیب candidate search مکانی، HMM و فیلتر کیفیت موقعیت.

Featureهای قابل استفاده:
- فاصله عمودی/عرضی تا معبر
- زاویه حرکت نسبت به bearing معبر
- فاصله شبکه‌ای بین دو candidate
- اختلاف زمانی و سرعت محاسبه‌شده
- جهت مجاز راه
- road class و لایه ارتفاعی
- کیفیت GPS و age نمونه

اگر accuracy ضعیف است یا دو معبر موازی فاصله کمی دارند، confidence باید افت کند. در confidence پایین، هشدار قطعی و پرریسک صادر نشود؛ وضعیت «موقعیت نامطمئن» یا «نیازمند تأیید» نمایش داده شود.

برای جلوگیری از هشدار پرش‌دار:
- hysteresis و چند نمونه متوالی به کار رود.
- تازه‌بودن داده و سرعت حرکت لحاظ شود.
- نزدیک‌ترین خط به‌تنهایی معیار انتخاب نباشد.
- گذر از تونل، چندطبقه بودن معبر و پل/زیرگذر در مدل لحاظ شود.
- هر هشدار همراه confidence و کد دلیل باشد.

## تحلیل تناسب شیوه سفر و هوش مصنوعی

قواعد قطعی برای این موارد مناسب‌ترند:
- یک‌طرفه بودن و جهت مجاز.
- محدودیت نوع خودرو/وسایل نقلیه.
- ورود به محدوده ممنوع.
- تناسب مسیر با حالت اعلامی کاربر در موارد صریح و قابل تشخیص.

ML می‌تواند در این موارد ارزش افزوده داشته باشد:
- تشخیص mode احتمالی از سرعت، شتاب و توالی مکانی.
- تشخیص تفاوت الگوی واقعی حرکت با mode انتخابی.
- شناسایی رفتارهای پرت و کاهش noise در داده پیچیده.
- برآورد confidence برای Map Matching.

پیشنهاد اجرایی: ابتدا rule-based baseline و feature logging ایجاد شود. سپس با داده برچسب‌خورده واقعی، مدل طبقه‌بندی mode آموزش داده و روی داده مستقل ارزیابی شود. مدل نباید تنها عامل هشدار «تخلف» یا «خطر» باشد.

## SOS و حالت قطع اینترنت

چرخه پیشنهادی:

1. کاربر درخواست SOS را ثبت می‌کند.
2. اپ آخرین موقعیت دارای timestamp و accuracy را ضمیمه می‌کند.
3. سرور درخواست را با شناسه یکتا ثبت و به مخاطب تعیین‌شده ارسال می‌کند.
4. وضعیت‌ها تفکیک شوند: queued، submitted، provider-accepted، delivered/acknowledged، failed.
5. اپ فقط پس از پاسخ واقعی سرویس، موفقیت ارسال را اعلام کند.
6. در قطع اینترنت، درخواست رمزگذاری‌شده در outbox محلی صف شود و هنگام اتصال مجدد با idempotency key ارسال شود.
7. اگر GPS در دسترس نیست، آخرین نقطه معتبر با زمان/دقت آن ارسال شود؛ «موقعیت فعلی» جعل یا فرض نشود.
8. fallback پیامکی فقط پس از انتخاب درگاه مجاز، بررسی هزینه و تست تحویل عملیاتی شود.

SOS جایگزین تماس با خدمات امدادی رسمی نیست و باید در رابط کاربری این مرز روشن باشد.

## امنیت و حریم خصوصی

- HTTPS اجباری و token کوتاه‌عمر.
- RBAC برای مدیر GIS، اپراتور و کاربر.
- audit log تغییر لایه، قاعده و دسترسی.
- رمزگذاری داده حساس در انتقال و ذخیره‌سازی.
- retention policy شفاف برای موقعیت سفر.
- قابلیت حذف/ناشناس‌سازی داده مطابق سیاست کارفرما.
- عدم درج مختصات، شماره تماس و API key در log عمومی.
- محدودسازی نرخ و جلوگیری از جعل/تکرار رویداد.
- امضای webhook و ثبت تأیید تحویل.
- تفکیک داده عملیاتی، آزمایشی و تحلیلی.

