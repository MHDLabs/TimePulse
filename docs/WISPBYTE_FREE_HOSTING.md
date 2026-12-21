# ⏰ استقرار TimePulse روی پلن رایگان Wispbyte

این راهنما تنظیمات استقرار ثبت‌شدهٔ TimePulse روی پلن رایگان Python در Wispbyte را توضیح می‌دهد. دستور Startup همچنان شاخهٔ main را دریافت می‌کند و رفتار نسخه‌ای را اجرا می‌کند که روی آن شاخه قرار دارد.

> **وضعیت استقرار — ۲۰ دسامبر ۲۰۲۶:** این نمونه با Python 3.14.10 اجرا شده است. طبق گزارش مالک، اتصال حساب تلگرام کاربر دوم و سوم نیز موفق بوده؛ اما فعال‌سازی جداگانهٔ Last Name و بازیابی آن حساب‌ها پس از Restart هنوز مستقلاً تأیید نشده است.

> **محدودهٔ نسخهٔ هدف:** تأیید دستی کاربران، حداکثر پنج کاربر تأییدشده به‌صورت هم‌زمان، امکانات یکسان و بدون پایش منابع. این شاخه فقط مستندات را تغییر می‌دهد؛ رفتار جدید هنوز در کد main یا سرور Wispbyte فعال نشده است. نسخهٔ فعلی main تا زمان پیاده‌سازی و انتشار نسخهٔ جدید، همان رفتار فعلی خود را دارد.

## ۱. ساختار فایل‌ها

نسخهٔ فعلی main شامل Migrationهای 0001 و 0002 است. Migration دوم تنظیمات قبلی ثبت‌نام و سقف اعضا را نگهداری می‌کند. این ساختار بخشی از نسخهٔ فعلی است و به‌تنهایی مدل تأیید دستی و ظرفیت ثابت پنج کاربر را فعال نمی‌کند.

برای مدل هدف، تغییرات دیتابیس باید با Migration جدید و سازگار انجام شوند. Migrationهای منتشرشده را ویرایش نکن. تغییر دسترسی کاربر باید از وضعیت حساب تلگرام جدا باشد تا لغو دسترسی TimePulse باعث حذف ناخواستهٔ Session رمزنگاری‌شده یا خروج از تلگرام نشود.

مخزن باید در ریشهٔ سرور، یعنی /home/container، قرار داشته باشد. فایل‌های اصلی main.py و requirements.txt و پوشه‌های src/ و migrations/ باید در همین مسیر باشند.

فایل خصوصی timepulse.env را خودت در Wispbyte می‌سازی. فایل .timepulse-session-key را Startup Command فقط برای دیتابیس تازه تولید می‌کند. دیتابیس به‌صورت پیش‌فرض در data/timepulse.sqlite3 قرار می‌گیرد.

## ۲. فایل تنظیمات timepulse.env

در قسمت **Files** پنل Wispbyte، در ریشهٔ پروژه فایلی با نام دقیق timepulse.env بساز:

~~~dotenv
BOT_TOKEN=
OWNER_TELEGRAM_ID=

API_ID=
API_HASH=

# Managed by the Startup Command; keep this empty.
SESSION_ENCRYPTION_KEY=
SESSION_ENCRYPTION_KEY_ID=v1

PUBLIC_BASE_URL=https://YOUR-SUBDOMAIN.freesrv.com
SERVER_PORT=YOUR_PRIMARY_PORT

DATABASE_PATH=data/timepulse.sqlite3
AUTH_LINK_TTL=300
AUTH_MAX_ATTEMPTS=5
LOG_LEVEL=INFO
~~~

| متغیر | مقدار |
|---|---|
| BOT_TOKEN | توکن ربات از BotFather |
| OWNER_TELEGRAM_ID | شناسهٔ عددی مالک اصلی ربات؛ سایر افرادی که `/start` می‌زنند با نقش `member` ثبت می‌شوند |
| API_ID | شناسهٔ MTProto از [my.telegram.org/apps](https://my.telegram.org/apps) |
| API_HASH | API Hash از همان صفحه |
| SESSION_ENCRYPTION_KEY_ID | شناسهٔ ثابت و غیرمحرمانهٔ کلید؛ بی‌دلیل عوضش نکن |
| PUBLIC_BASE_URL | مبدأ HTTPS ساب‌دامین فعال Wispbyte، بدون پورت و مسیر |
| SERVER_PORT | Primary Port همان سرور از بخش Address پنل |

### نکته‌های مهم تنظیمات

- در این استقرار، متغیر BOT_TOKEN با وجود تعریف در بخش Startup پنل به پردازش Python نرسید؛ بررسی محیط اجرا MISSING نشان داد. روش تأییدشده برای این سرور، ذخیرهٔ مقادیر در timepulse.env و بارگذاری با source در Startup Command است. این یک مشاهده از همین استقرار است، نه ادعایی دربارهٔ تمام سرورهای Wispbyte.
- فایل باید قالب سازگار با Bash داشته باشد: هر متغیر در یک خط و به‌شکل NAME=value. مقادیر واقعی Secret را هرگز در GitHub قرار نده.
- در این روش SESSION_ENCRYPTION_KEY داخل timepulse.env خالی می‌ماند. Startup Command کلید تصادفی ۳۲ بایتی را فقط یک بار در .timepulse-session-key می‌سازد و پیش از اجرای برنامه Export می‌کند.
- SESSION_ENCRYPTION_KEY_ID الزامی است و باید بعد از ذخیره‌شدن Sessionها ثابت بماند. نمونهٔ بالا مقدار `v1` را نشان می‌دهد؛ در استقرار موجود، همین مقدار را حفظ کن. تغییر Key ID بدون مهاجرت Sessionها باعث می‌شود برنامه Envelopeهای قبلی را با شناسهٔ کلید نامعتبر رد کند.
- PUBLIC_BASE_URL باید مثل https://your-subdomain.freesrv.com باشد. پورت 12682، مسیر /auth، اسلش پایانی، Query یا Fragment را در آن قرار نده.
- SERVER_PORT باید برابر Primary Port همان سرور باشد. در استقرار ثبت‌شده، پورت اصلی 12682 بود؛ روی سرور دیگر مقدار پنل را جایگزین کن.
- ساب‌دامین Wispbyte به Primary Port مسیریابی می‌شود؛ آدرس مرورگر را بدون :12682 باز کن. ساب‌دامین‌ها در Wispbyte با وضعیت Beta ارائه می‌شوند و فعال‌بودنشان به‌تنهایی تضمین‌کنندهٔ سلامت مسیر وب نیست. [راهنمای Subdomains](https://wispbyte.com/kb/subdomains)
- برنامه روی 0.0.0.0:$SERVER_PORT گوش می‌دهد. TLS در لبهٔ سرویس ساب‌دامین خاتمه می‌یابد و درخواست مرورگر باید با Host، Origin و X-Forwarded-Proto: https معتبر به برنامه برسد. از IP و Port مستقیم برای لینک ورود استفاده نکن.
- اطلاعات Wispbyte نیز می‌گوید Subdomain به Primary Port وصل می‌شود و برنامه باید روی 0.0.0.0 و همان پورت گوش دهد. [Server Management](https://wispbyte.com/kb/server-management) · [نمونهٔ مسیریابی Primary Port](https://wispbyte.com/community/t/f3606aab-c89e-4976-aeb1-ad876f10f003)

## ۳. Startup Command با Pull خودکار

این دستور را کامل در **Startup → Startup Command** قرار بده. در هر بار Start، شاخهٔ main را Pull می‌کند؛ اگر مخزن Git وجود نداشته باشد آن را Clone می‌کند؛ وابستگی‌ها را فقط هنگام تغییر ورودی‌ها نصب می‌کند؛ سپس برنامه را اجرا می‌کند.

~~~bash
#!/usr/bin/env bash
set -Eeuo pipefail

APP_DIR="/home/container"
REPO_URL="https://github.com/MHDLabs/TimePulse.git"
ENV_FILE="$APP_DIR/timepulse.env"
KEY_FILE="$APP_DIR/.timepulse-session-key"
DEPS_MARKER="$APP_DIR/.timepulse-deps.sha256"

cd "$APP_DIR"

if [[ ! -f "$ENV_FILE" ]]; then
    echo "[TimePulse] ERROR: timepulse.env not found"
    exit 1
fi

if ! command -v git >/dev/null 2>&1; then
    echo "[TimePulse] ERROR: git is not installed"
    exit 1
fi

if ! git -C "$APP_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "[TimePulse] Git repository not found. Cloning..."
    TMP_DIR="$(mktemp -d)"
    trap 'rm -rf "$TMP_DIR"' EXIT
    git clone --depth 1 --branch main "$REPO_URL" "$TMP_DIR/repo"
    cp -a "$TMP_DIR/repo/." "$APP_DIR/"
    rm -rf "$TMP_DIR"
    trap - EXIT
fi

EXCLUDE_FILE="$APP_DIR/.git/info/exclude"
mkdir -p "$(dirname "$EXCLUDE_FILE")"
touch "$EXCLUDE_FILE"
for ENTRY in "/timepulse.env" "/.timepulse-session-key" "/.timepulse-deps.sha256"; do
    grep -Fqx "$ENTRY" "$EXCLUDE_FILE" || printf '%s\n' "$ENTRY" >> "$EXCLUDE_FILE"
done

git -C "$APP_DIR" remote set-url origin "$REPO_URL"
echo "[TimePulse] Pulling latest changes from main..."
git -C "$APP_DIR" pull --ff-only origin main
git -C "$APP_DIR" log -1 --format='[TimePulse] Version: %h %s'

chmod 600 "$ENV_FILE"
set -a
source "$ENV_FILE"
set +a

export PYTHONUNBUFFERED=1
export PIP_DISABLE_PIP_VERSION_CHECK=1

PY_VERSION="$(/usr/local/bin/python -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
SITE_PACKAGES="$APP_DIR/.local/lib/python${PY_VERSION/site-packages"

DEPS_HASH="$(
    {
        printf '%s\n' "${PY_PACKAGES:-}"
        if [[ -f "$APP_DIR/requirements.txt" ]]; then
            cat "$APP_DIR/requirements.txt"
        fi
    } | sha256sum | awk '{print $1}'
)"

if [[ ! -s "$DEPS_MARKER" || "$(cat "$DEPS_MARKER")" != "$DEPS_HASH" || ! -d "$SITE_PACKAGES" ]]; then
    echo "[TimePulse] Installing Python dependencies..."
    if [[ -n "${PY_PACKAGES:-}" ]]; then
        read -r -a EXTRA_PACKAGES <<< "$PY_PACKAGES"
        if (( ${#EXTRA_PACKAGES[@]} > 0 )); then
            pip install --disable-pip-version-check -U --prefix "$APP_DIR/.local" "${EXTRA_PACKAGES[@]}"
        fi
    fi
    if [[ ! -f "$APP_DIR/requirements.txt" ]]; then
        echo "[TimePulse] ERROR: requirements.txt not found"
        exit 1
    fi
    pip install --disable-pip-version-check --prefix "$APP_DIR/.local" -r "$APP_DIR/requirements.txt"
    printf '%s\n' "$DEPS_HASH" > "$DEPS_MARKER.tmp"
    mv "$DEPS_MARKER.tmp" "$DEPS_MARKER"
else
    echo "[TimePulse] Dependencies unchanged. Skipping installation."
fi

DB_PATH="$(
    /usr/local/bin/python -c 'import os,sys; print(os.path.abspath(os.path.expanduser(sys.argv[1])))' \
    "${DATABASE_PATH:-data/timepulse.sqlite3}"
)"

if [[ ! -e "$KEY_FILE" ]]; then
    if [[ -e "$DB_PATH" ]]; then
        echo "[TimePulse] ERROR: Encryption key missing while database exists."
        echo "[TimePulse] Refusing to generate a replacement key."
        exit 1
    fi
    echo "[TimePulse] Generating persistent encryption key..."
    umask 077
    KEY_TMP="$KEY_FILE.tmp.$$"
    /usr/local/bin/python -c 'import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii"))' > "$KEY_TMP"
    chmod 600 "$KEY_TMP"
    mv "$KEY_TMP" "$KEY_FILE"
elif [[ ! -s "$KEY_FILE" ]]; then
    echo "[TimePulse] ERROR: Encryption key file is empty"
    exit 1
fi

chmod 600 "$KEY_FILE"
export SESSION_ENCRYPTION_KEY="$(cat "$KEY_FILE")"

if ! /usr/local/bin/python -c 'import base64,os,sys; s=os.environ.get("SESSION_ENCRYPTION_KEY", ""); b=base64.b64decode(s.encode("ascii"), altchars=b"-_", validate=True); ok=len(b)==32 and base64.urlsafe_b64encode(b).decode("ascii")==s; print("[TimePulse] Encryption key: " + ("VALID (32 bytes)" if ok else "INVALID")); sys.exit(0 if ok else 1)'
then
    exit 1
fi

if [[ -z "${BOT_TOKEN:-}" ]]; then
    echo "[TimePulse] ERROR: BOT_TOKEN is missing"
    exit 1
fi

echo "[TimePulse] BOT_TOKEN: AVAILABLE"
echo "[TimePulse] Starting application..."
exec /usr/local/bin/python "$APP_DIR/main.py"

~~~

### رفتار این دستور

1. در صورت نبود مخزن Git، شاخهٔ main را Clone می‌کند.
2. در هر Start، git pull --ff-only origin main اجرا می‌شود؛ بنابراین Pull خودکار به AUTO_UPDATE=1 وابسته نیست.
3. فایل تنظیمات، کلید رمزنگاری و نشانگر وابستگی‌ها را در .git/info/exclude محلی قرار می‌دهد تا وارد Commit نشوند.
4. timepulse.env را با source بارگذاری می‌کند.
5. Hash فایل requirements.txt، مقدار PY_PACKAGES و نسخهٔ Python را برای تصمیم نصب وابستگی‌ها بررسی می‌کند.
6. کلید را فقط برای دیتابیس تازه تولید می‌کند. اگر دیتابیس وجود داشته باشد ولی کلید گم شده باشد، Startup متوقف می‌شود و کلید جایگزین نمی‌سازد.
7. کلید را بدون چاپ مقدارش اعتبارسنجی می‌کند و برنامه را با main.py اجرا می‌کند.

## ۴. بررسی اجرا

در Console، پیام‌هایی مشابه این موارد باید دیده شوند:

~~~text
[TimePulse] Pulling latest changes from main...
[TimePulse] Version: <commit> <message>
[TimePulse] Encryption key: VALID (32 bytes)
[TimePulse] BOT_TOKEN: AVAILABLE
Applied database migration 0001_initial.sql
Applied database migration 0002_user_management.sql
Temporary authentication HTTP server listening on port <PRIMARY_PORT>
TimePulse started for configured owner record 1
Start polling
Run polling for bot @YourBot
~~~

مسیر سلامت را از طریق HTTPS و بدون پورت باز کن:

https://YOUR-SUBDOMAIN.freesrv.com/health

پاسخ مورد انتظار:

~~~json
{"status":"ok","service":"timepulse"}
~~~

این مسیر فقط زنده‌بودن وب‌سرور را نشان می‌دهد و سلامت Bot API، MTProto یا ورود مرورگری را به‌تنهایی اثبات نمی‌کند.

## ۵. ورود کاربران در مدل هدف

پس از انتشار نسخه‌ای که تأیید دستی را در کد پیاده‌سازی کرده باشد:

1. فرد در گفت‌وگوی خصوصی ربات، /start را می‌فرستد.
2. ربات درخواست دسترسی را در وضعیت انتظار ثبت می‌کند و مدیر اصلی را مطلع می‌کند.
3. مدیر درخواست را تأیید یا رد می‌کند. فقط شناسهٔ تعیین‌شده در OWNER_TELEGRAM_ID مجاز به تصمیم‌گیری است.
4. حداکثر پنج کاربر عادی می‌توانند تأییدشده باشند. مدیر در این ظرفیت شمرده نمی‌شود و درخواست‌های در انتظار نیز ظرفیت اشغال نمی‌کنند.
5. پس از تأیید، کاربر دکمهٔ اشتراک مخاطب شخصی را می‌زند و فقط Contact متعلق به حساب تلگرام خودش را می‌فرستد.
6. کاربر لینک کوتاه‌عمر را باز می‌کند و کد ورود تلگرام و در صورت درخواست، رمز دومرحله‌ای را فقط در صفحهٔ HTTPS وارد می‌کند.
7. پس از اتصال موفق، کاربر به همان مجموعه امکاناتی دسترسی دارد که سایر کاربران تأییدشده دارند.

**وضعیت فعلی سرور:** تا وقتی نسخهٔ جدید روی main منتشر و توسط Startup دریافت نشده، سرور همچنان رفتار نسخهٔ فعلی main را اجرا می‌کند. تغییر مستندات، ثبت‌نام آزاد فعلی را به تأیید دستی تبدیل نمی‌کند.

مسیر /health فقط زنده‌بودن وب‌سرور را نشان می‌دهد و سلامت Bot API، MTProto یا ورود مرورگری را به‌تنهایی اثبات نمی‌کند.

## ۶. مدیریت سادهٔ کاربران در نسخهٔ هدف

رابط مدیر فقط سه کار دارد:

- نمایش درخواست‌های در انتظار و دکمه‌های تأیید یا رد؛
- نمایش فهرست کاربران تأییدشده؛
- لغو دسترسی یک کاربر.

سیستم پلن، اشتراک، پرداخت، ظرفیت قابل تنظیم، فرمان‌های پیچیده، پایش CPU/RAM/Storage، هشدار منابع و داشبورد مدیریتی وجود ندارد.

با لغو دسترسی، کاربر دیگر نباید بتواند از ربات، حساب متصل یا زمان‌بند استفاده کند. Session رمزنگاری‌شده صرفاً به‌دلیل لغو دسترسی حذف نمی‌شود؛ خروج از حساب تلگرام عملیات جداگانه‌ای است.

این مدل هنوز در کد نسخهٔ فعلی main فعال نشده است. برای فعال شدن آن باید پیاده‌سازی نسخهٔ جدید Merge و سپس توسط Startup دریافت شود.

## ۷. خطاهای مشاهده‌شده و راه‌حل

| پیام یا نشانه | علت مشاهده‌شده | راه‌حل |
|---|---|---|
| Missing required environment variable: BOT_TOKEN | متغیر پنل به محیط پردازش Python نرسیده بود. | بارگذاری صریح timepulse.env با set -a; source ...; set +a. |
| SESSION_ENCRYPTION_KEY must decode to exactly 32 bytes | کلید Base64 معتبرِ ۳۲ بایتی نبود. | تولید کلید دائمی Base64 URL-safe در Startup و Export آن. |
| PUBLIC_BASE_URL must be an absolute HTTPS URL... | URL با قواعد برنامه سازگار نبود. | فقط Origin کامل HTTPS، بدون پورت، مسیر، Query یا Fragment. |
| شمارهٔ Contact با قالب بین‌المللی رد می‌شد | شماره می‌توانست ارقام فارسی/عربی، جداکننده‌ها یا علائم نامرئی داشته باشد. | نرمال‌سازی شماره در auth_service.py به ارقام ASCII و قالب E.164. |
| صفحه پس از تأیید کد، وضعیت نامعتبر نشان می‌داد | وضعیت password_required بک‌اند با نام password در UI هماهنگ نبود. | نگاشت وضعیت در web_auth.py به فرم رمز دومرحله‌ای. |

مقادیر Secret را در Console چاپ نکن. فقط وضعیت‌هایی مانند AVAILABLE یا MISSING را ثبت کن.

## ۸. نگهداری و امنیت

- ظرفیت هدف پنج کاربر تأییدشده است و کاربران باید پیش از اتصال حساب توسط مدیر تأیید شوند. این رفتار تا انتشار نسخهٔ جدید در کد فعال نیست.
- همهٔ کاربران تأییدشده امکانات یکسانی دارند؛ پلن، اشتراک، پرداخت یا قابلیت پولی وجود ندارد.
- پایش منابع سرور، هشدار CPU/RAM/Storage و داشبورد منابع جزو محصول نیستند. محدودیت‌های خود هاست همچنان ممکن است بر پایداری سرویس اثر بگذارند.
- هر کاربر فقط حسابی را می‌تواند متصل کند که شناسهٔ MTProto آن دقیقاً با شناسهٔ تلگرام خودش یکی باشد. هر حساب تلگرام نیز فقط به یک کاربر TimePulse تعلق می‌گیرد.
- فقط یک پردازش برنامه و یک فایل SQLite اجرا کن؛ چند Replica را روی همین دیتابیس فعال نکن.
- فایل‌های timepulse.env، .timepulse-session-key و دیتابیس data/timepulse.sqlite3 را حذف نکن.
- فایل .timepulse-session-key برای رمزگشایی Sessionهای ذخیره‌شده حیاتی است. گم‌شدن آن می‌تواند Sessionهای موجود را غیرقابل‌بازیابی کند؛ تولید کلید جدید جایگزین بازیابی کلید قبلی نیست.
- از .timepulse-session-key و timepulse.env نسخهٔ پشتیبان رمزنگاری‌شده و دسترسی‌محدود تهیه کن. نسخهٔ پشتیبان کلید را جدا از بکاپ دیتابیس نگه دار.
- فایل .timepulse-deps.sha256 فقط نشانگر محلی نصب وابستگی‌هاست؛ اگر حذف شود، وابستگی‌ها در Startup بعدی دوباره نصب می‌شوند.
- Login challenge و وضعیت موقت مرورگر در حافظه‌اند. هنگام ورود سرور را Restart نکن؛ لینک قبلی ممکن است دیگر قابل استفاده نباشد و باید از ربات لینک جدید بگیری.
- لینک ورود را فقط از طریق HTTPS ساب‌دامین فعال باز کن. IP و Port مستقیم، HTTPS عمومی و قرارداد Host/Origin برنامه را فراهم نمی‌کنند.
- Secretها، کد ورود، رمز دومرحله‌ای یا StringSession را در Issue، Commit، پیام یا لاگ قرار نده.
- اگر git pull --ff-only به‌خاطر تغییرات محلی روی فایل‌های تحت Git متوقف شد، تغییرات را کورکورانه Reset نکن؛ ابتدا منبع تغییرات و داده‌های محلی را بررسی کن.

## منابع Wispbyte

- [Server Management](https://wispbyte.com/kb/server-management)
- [Subdomains (Beta)](https://wispbyte.com/kb/subdomains)
- [نمونهٔ مسیریابی ساب‌دامین به Primary Port](https://wispbyte.com/community/t/f3606aab-c89e-4976-aeb1-ad876f10f003)

جزئیات UI، محدودیت‌های پلن رایگان و وضعیت Subdomainها ممکن است تغییر کنند؛ اطلاعات روز را در پنل و Knowledge Base خود Wispbyte بررسی کن.
