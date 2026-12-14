# ⏰ تایم‌پالس | TimePulse

**TimePulse یک پلتفرم پایتونی برای ابزارهای حساب تلگرام است.** نسخهٔ اول یک حساب تلگرام متعلق به مالک را متصل می‌کند و می‌تواند نام خانوادگی پروفایل را خودکار با ساعت فعلی تهران (`Asia/Tehran`) هماهنگ کند.

ربات تلگرام رابط دائمی مدیریت است. فقط برای تکمیل ورود به حساب، یک صفحهٔ HTTPS کوچک و کوتاه‌عمر در مرورگر باز می‌شود. ساختار دیتابیس از همان ابتدا مالکیت کاربران و حساب‌ها را جدا نگه می‌دارد، اما دسترسی عمومی چندکاربره در نسخهٔ اول فعال نیست.

> **وضعیت نسخهٔ اول:** پیاده‌سازی Python در پروژه قرار دارد. ورود واقعی تلگرام و استقرار روی Bot-Hosting هنوز به تنظیم رازهای محیط و یک تست یکپارچه با حساب واقعی نیاز دارند.

## ✨ قابلیت‌های پیاده‌سازی‌شده

- ربات تلگرام با aiogram 3 و Long Polling.
- ورود به حساب با Telethon، شامل کد ورود و رمز دومرحله‌ای اختیاری.
- لینک یک‌بارمصرف و کوتاه‌عمر مرورگر؛ توکن در URL fragment قرار می‌گیرد و با کوکی امن جایگزین می‌شود. صفحه پس از Refresh هم مرحلهٔ جاری ورود را بازیابی می‌کند.
- رمزنگاری سشن‌های Telethon با AES-256-GCM.
- بستهٔ `tzdata` برای اطمینان از وجود اطلاعات منطقهٔ زمانی IANA در میزبان.
- SQLite و aiosqlite، Migration نسخه‌بندی‌شده و جداسازی مالکیت داده‌ها.
- زمان‌بند هماهنگ با Event Loop و سرویس تغییر Last Name بر اساس ساعت تهران.
- سازگاری با Bot-Hosting از طریق `SERVER_PORT` و `0.0.0.0`.
- تست‌های واحد و دیتابیس برای بخش‌های اصلی.

## 🧩 محدودیت‌های نسخهٔ اول

- فقط شناسهٔ `OWNER_TELEGRAM_ID` اجازهٔ استفاده دارد.
- در هر لحظه فقط یک حساب تلگرام متصل پشتیبانی می‌شود.
- سرویس Last Name بعد از اتصال، ابتدا خاموش است و باید از داخل ربات فعال شود.
- ثبت‌نام عمومی، دعوت کاربر، نقش‌های مختلف، سهمیه‌بندی و دسترسی چندکاربره هنوز فعال نیستند.
- شماره، کد ورود و رمز دومرحله‌ای فقط در حافظه می‌مانند و با Restart باطل می‌شوند. اگر تلگرام ورود را پذیرفته باشد، سشن موقت فقط به‌شکل رمزنگاری‌شده و با وضعیت `revocation_pending` ذخیره می‌شود تا اجرای بعدی آن را لغو کند؛ بدون تأیید هویت هرگز فعال نمی‌شود.
- برنامه باید به‌صورت یک پردازش و با یک فایل SQLite محلی و پایدار اجرا شود. اجرای چند نمونه روی یک فایل SQLite پشتیبانی نمی‌شود.

## 🛠 پیش‌نیازها

- Python نسخهٔ 3.11 یا جدیدتر.
- توکن ربات از [@BotFather](https://t.me/BotFather).
- `API_ID` و `API_HASH` از [my.telegram.org/apps](https://my.telegram.org/apps).
- فضای ذخیره‌سازی پایدار و قابل نوشتن.
- برای ورود مرورگری در محیط Production، دامنهٔ عمومی HTTPS از طریق Edge هاست.

## 🚀 اجرای محلی

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

ساخت کلید رمزنگاری تصادفی ۳۲ بایتی:

```bash
python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
```

مقادیر لازم را در `.env` قرار بده:

```env
BOT_TOKEN=
OWNER_TELEGRAM_ID=
API_ID=
API_HASH=
SESSION_ENCRYPTION_KEY=
SESSION_ENCRYPTION_KEY_ID=primary-2026-12
PUBLIC_BASE_URL=https://your-public-https-domain
DATABASE_PATH=data/timepulse.sqlite3
SERVER_PORT=8000
```

فایل `.env` به‌صورت خودکار خوانده نمی‌شود؛ قبل از اجرا متغیرها را وارد محیط شِل کن:

```bash
set -a
. ./.env
set +a
python main.py
```

مسیرهای ورود مرورگری عمداً درخواست HTTP ساده، Host ناشناس یا Origin نامعتبر را رد می‌کنند. برای تست واقعی ورود در محیط محلی باید از تونل HTTPS معتبر یا Reverse Proxy آزمایشی با همان قرارداد `Host` و `X-Forwarded-Proto: https` استفاده شود. بررسی‌های امنیتی Production را برای سازگارکردن با HTTP محلی خاموش نکن.

## ☁️ استقرار مستقیم از GitHub روی Bot-Hosting

**[استقرار MHDLabs/TimePulse روی Bot-Hosting](https://bot-hosting.net/deploy?source=github&repo=MHDLabs/TimePulse&branch=main&name=TimePulse)**

> این لینک فقط زمانی نسخهٔ Python را دریافت می‌کند که پیاده‌سازی حاضر به شاخهٔ عمومی `main` در GitHub ارسال شده باشد. پیش از آن، مخزن عمومی ممکن است هنوز فقط مستندات را داشته باشد؛ چک‌لیست `docs/DEPLOYMENT_CHECKLIST.md` را ملاک قرار بده.

در مراحل ساخت Deployment:

۱. نوع **Application** و منبع **GitHub** را انتخاب کن.
۲. مخزن `MHDLabs/TimePulse` و شاخهٔ `main` را انتخاب کن و Pull خودکار هنگام Restart را روشن بگذار.
۳. Python 3.14 یا نسخهٔ پشتیبانی‌شدهٔ دیگری از Python 3.11 به بالا را انتخاب کن.
۴. فایل ورودی را `main.py` نگه دار. وابستگی‌ها از `requirements.txt` نصب می‌شوند.
۵. متغیرهای محیطی پایین را در بخش Environment تنظیم کن و مقادیر حساس را Secret قرار بده.
۶. دامنهٔ HTTPS را فعال کن و `PUBLIC_BASE_URL` را دقیقاً برابر همان دامنه قرار بده.
۷. مطمئن شو پوشهٔ `data/` روی فضای ذخیره‌سازی پایدار قرار می‌گیرد.
۸. برنامه را اجرا کن و Console را برای خطاهای شروع بررسی کن.

برنامه روی `0.0.0.0:$SERVER_PORT` گوش می‌دهد. Bot-Hosting مقدار `SERVER_PORT` را خودش تعیین می‌کند. TLS عمومی در Edge خاتمه پیدا می‌کند و درخواست HTTP به برنامه می‌رسد. Edge هدرهای استاندارد `Host` و `X-Forwarded-Proto: https` را قرار می‌دهد. ربات با Long Polling خروجی کار می‌کند و به پورت ورودی جداگانه نیاز ندارد.

## 🔐 متغیرهای محیطی

| متغیر | الزامی | توضیح |
|---|---:|---|
| `BOT_TOKEN` | بله | توکن Bot API ربات. |
| `OWNER_TELEGRAM_ID` | بله | شناسهٔ عددی مالک مجاز در نسخهٔ اول. |
| `API_ID` | بله | شناسهٔ API تلگرام برای MTProto. |
| `API_HASH` | بله | مقدار محرمانهٔ API Hash. |
| `SESSION_ENCRYPTION_KEY` | بله | کلید ۳۲ بایتی به شکل URL-safe Base64. |
| `SESSION_ENCRYPTION_KEY_ID` | بله | شناسهٔ غیرمحرمانهٔ کلید فعال. |
| `PUBLIC_BASE_URL` | بله | آدرس اصلی HTTPS بدون مسیر اضافی. |
| `DATABASE_PATH` | خیر | پیش‌فرض `data/timepulse.sqlite3`. |
| `SERVER_PORT` | از هاست | در اجرای محلی پیش‌فرض 8000 است؛ هاست آن را تنظیم می‌کند. |
| `AUTH_LINK_TTL` | خیر | پیش‌فرض ۳۰۰ ثانیه، حداقل ۶۰. |
| `AUTH_MAX_ATTEMPTS` | خیر | پیش‌فرض ۵ تلاش ناموفق. |
| `LOG_LEVEL` | خیر | پیش‌فرض `INFO`. |

مقادیر واقعی را در Git قرار نده. اگر `SESSION_ENCRYPTION_KEY` گم شود، سشن‌های ذخیره‌شده قابل بازیابی نیستند. یک نسخهٔ محافظت‌شده از کلید را جدا از بکاپ دیتابیس نگهداری کن.

## 🧪 اجرای تست‌ها

```bash
pip install -r requirements-dev.txt
pytest -q
```

## 🔒 نکات امنیتی

سشن Telethon دسترسی سطح حساب تلگرام دارد و فقط محدود به تغییر پروفایل نیست. TimePulse هیچ‌وقت کد ورود یا رمز دومرحله‌ای را در چت درخواست نمی‌کند و نباید شماره، کد، رمز یا StringSession را در لاگ بنویسد. دیتابیس و بکاپ‌ها با وجود رمزنگاری سشن همچنان دادهٔ حساس هستند.

برای جزئیات بیشتر: [امنیت](SECURITY.md)، [احراز هویت](docs/AUTHENTICATION.md)، [دیتابیس](docs/DATABASE.md) و [هاستینگ](docs/HOSTING.md).

## 📚 مستندات

- [معماری](docs/ARCHITECTURE.md)
- [طراحی دیتابیس](docs/DATABASE.md)
- [فرآیند احراز هویت](docs/AUTHENTICATION.md)
- [راهنمای توسعه](docs/DEVELOPMENT.md)
- [راهنمای هاستینگ](docs/HOSTING.md)
- [چک‌لیست استقرار نهایی](docs/DEPLOYMENT_CHECKLIST.md)
- [نقشهٔ راه](ROADMAP.md)
- [README انگلیسی](README.md)

## 📄 مجوز

MIT © MHDLabs.
