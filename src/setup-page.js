const CLIENT_SCRIPT = String.raw`
(function () {
  "use strict";

  var socket = null;
  var currentStep = "phone";
  var completed = false;
  var heartbeat = null;

  function byId(id) { return document.getElementById(id); }
  function show(id) { var node = byId(id); if (node) node.hidden = false; }
  function hide(id) { var node = byId(id); if (node) node.hidden = true; }

  function setError(message) {
    var box = byId("error");
    if (!box) return;
    box.textContent = message;
    box.hidden = !message;
  }

  function setStatus(message) {
    var box = byId("progress");
    if (box) {
      box.textContent = message || "";
      box.hidden = !message;
    }
  }

  function setBusy(busy, buttonId) {
    var button = byId(buttonId);
    if (button) {
      button.disabled = !!busy;
      button.dataset.originalText = button.dataset.originalText || button.textContent;
      button.textContent = busy ? "در حال ارتباط..." : button.dataset.originalText;
    }
  }

  function send(payload) {
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      setError("اتصال برقرار نیست. صفحه را تازه‌سازی کن و دوباره تلاش کن.");
      return;
    }
    socket.send(JSON.stringify(payload));
  }

  function showCodeStep(message) {
    currentStep = "code";
    hide("phone-step");
    hide("password-step");
    show("code-step");
    setStatus(message || "کد ورود ارسال شد. پیام تلگرام را بررسی کن.");
    setError("");
  }

  function showPasswordStep() {
    currentStep = "password";
    hide("phone-step");
    hide("code-step");
    show("password-step");
    setStatus("حساب تو تأیید دومرحله‌ای دارد. رمز آن را وارد کن.");
    setError("");
    byId("password").focus();
  }

  function connectAndSendPhone(phone) {
    completed = false;
    currentStep = "phone";
    setError("");
    setStatus("در حال اتصال امن به تلگرام از طریق Worker...");
    setBusy(true, "send-phone");

    var scheme = location.protocol === "https:" ? "wss://" : "ws://";
    socket = new WebSocket(scheme + location.host + "/auth");

    socket.addEventListener("open", function () {
      send({ type: "phone", phone: phone });
      heartbeat = setInterval(function () {
        if (socket && socket.readyState === WebSocket.OPEN) send({ type: "keepalive" });
      }, 25000);
    });

    socket.addEventListener("message", function (event) {
      var message;
      try {
        message = JSON.parse(event.data);
      } catch (_) {
        setError("پاسخ نامعتبر از سرور دریافت شد.");
        return;
      }

      if (message.type === "pong") return;

      if (message.type === "code_sent") {
        setBusy(false, "send-phone");
        setBusy(false, "send-code");
        showCodeStep(message.text);
        byId("code").focus();
        return;
      }

      if (message.type === "password_required") {
        setBusy(false, "send-code");
        showPasswordStep();
        return;
      }

      if (message.type === "session_ready") {
        completed = true;
        currentStep = "done";
        setBusy(false, "send-code");
        setBusy(false, "send-password");
        hide("phone-step");
        hide("code-step");
        hide("password-step");
        hide("progress");
        setError("");
        byId("session-value").textContent = message.session;
        show("session-result");
        return;
      }

      if (message.type === "auth_error") {
        setBusy(false, "send-phone");
        setBusy(false, "send-code");
        setBusy(false, "send-password");
        setError(message.message || "ورود ناموفق بود. دوباره تلاش کن.");
        if (message.stage === "phone") {
          currentStep = "phone";
          show("phone-step");
        } else if (message.stage === "password") {
          currentStep = "password";
          show("password-step");
        } else {
          currentStep = "code";
          show("code-step");
        }
        setStatus("");
      }
    });

    socket.addEventListener("error", function () {
      if (heartbeat) clearInterval(heartbeat);
      heartbeat = null;
      setBusy(false, "send-phone");
      setBusy(false, "send-code");
      setBusy(false, "send-password");
      setError("ارتباط با Worker برقرار نشد. صفحه را تازه‌سازی کن و دوباره تلاش کن.");
      setStatus("");
    });

    socket.addEventListener("close", function () {
      if (heartbeat) clearInterval(heartbeat);
      heartbeat = null;
      setBusy(false, "send-phone");
      setBusy(false, "send-code");
      setBusy(false, "send-password");
      if (!completed && currentStep !== "phone") {
        setError("اتصال ورود بسته شد. برای امنیت، فرایند را دوباره از ابتدا شروع کن.");
        hide("code-step");
        hide("password-step");
        show("phone-step");
        currentStep = "phone";
      }
      if (!completed) setStatus("");
    });
  }

  var phoneForm = byId("phone-form");
  if (phoneForm) {
    phoneForm.addEventListener("submit", function (event) {
      event.preventDefault();
      var phone = byId("phone").value.trim();
      if (!/^\+?[0-9][0-9\s()-]{6,24}$/.test(phone)) {
        setError("شماره را با کد کشور وارد کن؛ مثال: +98912xxxxxxx");
        return;
      }
      connectAndSendPhone(phone);
    });
  }

  var codeForm = byId("code-form");
  if (codeForm) {
    codeForm.addEventListener("submit", function (event) {
      event.preventDefault();
      var code = byId("code").value.replace(/\s+/g, "");
      if (!/^[0-9]{3,10}$/.test(code)) {
        setError("کد ورود باید فقط شامل اعداد باشد.");
        return;
      }
      setError("");
      setStatus("در حال بررسی کد ورود...");
      setBusy(true, "send-code");
      send({ type: "code", code: code });
      byId("code").value = "";
    });
  }

  var passwordForm = byId("password-form");
  if (passwordForm) {
    passwordForm.addEventListener("submit", function (event) {
      event.preventDefault();
      var password = byId("password").value;
      if (!password) {
        setError("رمز دومرحله‌ای را وارد کن.");
        return;
      }
      setError("");
      setStatus("در حال بررسی رمز دومرحله‌ای...");
      setBusy(true, "send-password");
      send({ type: "password", password: password });
      byId("password").value = "";
    });
  }

  var resend = byId("resend-code");
  if (resend) {
    resend.addEventListener("click", function () {
      setError("");
      setStatus("در حال درخواست ارسال دوبارهٔ کد...");
      send({ type: "resend" });
    });
  }

  document.querySelectorAll("[data-copy]").forEach(function (button) {
    button.addEventListener("click", async function () {
      var value = button.getAttribute("data-copy");
      try {
        await navigator.clipboard.writeText(value);
        var original = button.textContent;
        button.textContent = "کپی شد";
        setTimeout(function () { button.textContent = original; }, 1400);
      } catch (_) {
        setError("کپی خودکار ممکن نیست. نام متغیر را دستی انتخاب و کپی کن.");
      }
    });
  });

  var copySession = byId("copy-session");
  if (copySession) {
    copySession.addEventListener("click", async function () {
      var value = byId("session-value").textContent;
      try {
        await navigator.clipboard.writeText(value);
        copySession.textContent = "کپی شد";
        setTimeout(function () { copySession.textContent = "کپی Session"; }, 1400);
      } catch (_) {
        var selection = window.getSelection();
        var range = document.createRange();
        range.selectNodeContents(byId("session-value"));
        selection.removeAllRanges();
        selection.addRange(range);
        setError("متن Session انتخاب شد؛ آن را دستی کپی کن.");
      }
    });
  }
})();
`;

const SHELL = String.raw`<!doctype html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="dark">
  <meta name="referrer" content="no-referrer">
  <title>TimePulse</title>
  <style>
    :root { color-scheme: dark; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; background: #080b0a; color: #e8f0eb; }
    * { box-sizing: border-box; }
    body { margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 28px 16px; background: radial-gradient(ellipse at 50% -20%, #153b2a 0, #080b0a 52%); }
    main { width: min(100%, 620px); }
    header { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin: 0 0 22px; }
    .brand { display: flex; align-items: center; gap: 12px; font-size: 19px; font-weight: 750; letter-spacing: .02em; }
    .mark { width: 38px; height: 38px; display: grid; place-items: center; border: 1px solid #2d7950; border-radius: 12px; color: #7bf2ad; background: #10251a; font-size: 20px; }
    .muted { color: #94a49a; font-size: 13px; }
    .card { border: 1px solid #26352c; border-radius: 20px; padding: clamp(20px, 5vw, 34px); background: rgba(13, 19, 15, .96); box-shadow: 0 24px 80px #0008; }
    .eyebrow { color: #7bf2ad; font-size: 12px; font-weight: 700; letter-spacing: .12em; }
    h1 { margin: 8px 0 12px; font-size: clamp(23px, 5vw, 30px); line-height: 1.45; }
    p { color: #b6c4bb; line-height: 1.9; margin: 10px 0; }
    a { color: #83eeb0; text-decoration: none; }
    a:hover { text-decoration: underline; }
    .notice { margin: 18px 0; padding: 13px 15px; border: 1px solid #34463a; border-radius: 12px; background: #111b14; color: #c6d6cb; line-height: 1.85; font-size: 13px; }
    .notice.warning { border-color: #6a5428; background: #211a0d; color: #f0d7a1; }
    .notice.success { border-color: #276344; background: #102219; color: #bdf5d0; }
    .secret-list { display: grid; gap: 10px; margin: 20px 0; }
    .secret-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; border: 1px solid #2a3930; border-radius: 12px; background: #0a100c; padding: 13px 14px; }
    .secret-row strong { display: block; direction: ltr; text-align: left; color: #dce9df; font-family: ui-monospace, monospace; font-size: 14px; }
    .secret-row small { display: block; color: #899a8e; font-size: 12px; margin-top: 5px; }
    button { border: 1px solid #34754d; border-radius: 10px; background: #173a25; color: #c6ffda; font: inherit; font-size: 13px; padding: 9px 13px; cursor: pointer; white-space: nowrap; }
    button:hover { background: #205233; }
    button:disabled { opacity: .55; cursor: wait; }
    button.primary { width: 100%; padding: 13px 16px; margin-top: 7px; background: #2ac56c; color: #06140b; border-color: #2ac56c; font-weight: 800; font-size: 15px; }
    button.primary:hover { background: #52dc8a; }
    button.secondary { background: #17231b; border-color: #34473a; }
    .steps { padding-right: 22px; color: #b6c4bb; line-height: 2; }
    .steps li { padding-right: 4px; margin: 3px 0; }
    .field { margin: 17px 0; }
    label { display: block; margin-bottom: 8px; color: #d7e4da; font-weight: 650; font-size: 14px; }
    input { width: 100%; border: 1px solid #35483a; border-radius: 11px; background: #080e0a; color: #f0fff4; padding: 13px 14px; font: inherit; font-size: 16px; direction: ltr; text-align: left; outline: none; }
    input:focus { border-color: #4fd486; box-shadow: 0 0 0 3px #4fd48620; }
    .error { margin: 14px 0; padding: 12px 14px; border-radius: 10px; border: 1px solid #784040; background: #251313; color: #ffc2c2; line-height: 1.8; font-size: 13px; }
    .progress { margin: 14px 0; padding: 12px 14px; border: 1px solid #31533e; border-radius: 10px; background: #102016; color: #aeecc2; line-height: 1.8; font-size: 13px; }
    .session { max-height: 190px; overflow-wrap: anywhere; user-select: all; direction: ltr; text-align: left; white-space: pre-wrap; padding: 14px; border: 1px solid #3c6348; border-radius: 12px; color: #d3ffe0; background: #070e09; font: 12px/1.7 ui-monospace, monospace; }
    .healthy { text-align: center; padding: 22px 4px; }
    .healthy-mark { margin: 0 auto 18px; width: 58px; height: 58px; display: grid; place-items: center; border: 1px solid #26774a; border-radius: 50%; background: #10291b; color: #73f3a5; font-size: 29px; }
    .healthy h1 { color: #baf7ce; }
    [hidden] { display: none !important; }
    footer { margin-top: 16px; text-align: center; color: #718176; font-size: 11px; line-height: 1.8; }
    @media (max-width: 430px) { header { align-items: flex-start; flex-direction: column; } .secret-row { align-items: flex-start; } }
  </style>
</head>
<body>
  <main>
    <header>
      <div class="brand"><div class="mark">◷</div><span>TimePulse</span></div>
      <span class="muted">Telegram · Tehran Time</span>
    </header>
    <section class="card"><!--PANEL--></section>
    <footer>TimePulse یک پروژهٔ مستقل است و وابستگی رسمی به Telegram یا Cloudflare ندارد.</footer>
  </main>
  <script><!--CLIENT_SCRIPT--></script>
</body>
</html>`;

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, function (char) {
    return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char];
  });
}

function copyButton(value, label) {
  return '<button type="button" class="secondary" data-copy="' + escapeHtml(value) + '">' + label + '</button>';
}

function secretRow(name, description, stateLabel) {
  return '<div class="secret-row"><div><strong>' + escapeHtml(name) + '</strong><small>' +
    escapeHtml(description) + (stateLabel ? ' · ' + escapeHtml(stateLabel) : '') +
    '</small></div>' + copyButton(name, 'کپی نام متغیر') + '</div>';
}

function missingPanel(state) {
  const rows = state.missing.map(function (name) {
    const description = name === "API_ID" ? "شناسهٔ عددی برنامهٔ تلگرام" : "کلید ۳۲ کاراکتری برنامه";
    return secretRow(name, description, "تنظیم نشده");
  }).join("");

  return '<div class="eyebrow">01 / CLOUDFLARE SECRETS</div>' +
    '<h1>ابتدا API تلگرام را تنظیم کن</h1>' +
    '<p>برای اتصال TimePulse به اکانت تلگرام، این متغیرها هنوز در تنظیمات Worker ثبت نشده‌اند.</p>' +
    '<div class="secret-list">' + rows + '</div>' +
    '<div class="notice">۱. وارد <a href="https://my.telegram.org/apps" target="_blank" rel="noopener noreferrer">صفحهٔ رسمی Telegram API</a> شو و با شمارهٔ تلگرامت وارد شو.<br>' +
    '۲. یک Application بساز یا اطلاعات برنامهٔ قبلی‌ات را باز کن.<br>' +
    '۳. مقدار API ID و API Hash را بردار.<br>' +
    '۴. در Cloudflare وارد Worker خودت شو: <b>Settings → Variables and Secrets → Add → Secret</b>.<br>' +
    '۵. هر متغیر را با نام دقیق بالا و مقدار مربوطه ثبت کن، Deploy بزن و این صفحه را تازه‌سازی کن.</div>' +
    '<div class="notice warning">API Hash را محرمانه نگه دار؛ طبق راهنمای تلگرام قابل لغو نیست. آن را در GitHub یا چت عمومی قرار نده.</div>';
}

function invalidPanel(state) {
  const rows = state.invalid.map(function (name) {
    const description = name === "API_ID" ? "باید یک عدد صحیح مثبت باشد." : "باید دقیقاً ۳۲ رقم هگزادسیمال باشد.";
    return secretRow(name, description, "مقدار نامعتبر");
  }).join("");

  return '<div class="eyebrow">01 / INVALID SECRET</div>' +
    '<h1>مقدار API معتبر نیست</h1>' +
    '<p>فرمت این متغیرها درست نیست. مقدار را از <a href="https://my.telegram.org/apps" target="_blank" rel="noopener noreferrer">صفحهٔ رسمی Telegram API</a> دوباره بردار و در Cloudflare جایگزین کن.</p>' +
    '<div class="secret-list">' + rows + '</div>' +
    '<div class="notice">پس از اصلاح، از مسیر <b>Settings → Variables and Secrets</b> تغییرات را Deploy کن و صفحه را تازه‌سازی کن.</div>';
}

function loginPanel() {
  return '<div class="eyebrow">02 / TELEGRAM SIGN IN</div>' +
    '<h1>اتصال اکانت تلگرام</h1>' +
    '<p>API ID و API Hash ثبت شده‌اند. شمارهٔ تلفنی را وارد کن که اکانت TimePulse متعلق به آن است.</p>' +
    '<div class="notice success">هر دو Secret پیدا شدند و فرمتشان معتبر است. تلگرام هنگام درخواست کد، اعتبار نهایی آن‌ها را بررسی می‌کند.</div>' +
    '<form id="phone-form"><div id="phone-step"><div class="field"><label for="phone">شماره تلفن با کد کشور</label>' +
    '<input id="phone" name="phone" type="tel" autocomplete="tel" placeholder="+98912xxxxxxx" required></div>' +
    '<button id="send-phone" class="primary" type="submit">ارسال کد ورود</button></div></form>' +
    '<form id="code-form"><div id="code-step" hidden><div class="field"><label for="code">کد ورود تلگرام</label>' +
    '<input id="code" name="code" inputmode="numeric" autocomplete="one-time-code" placeholder="کد دریافتی" required></div>' +
    '<button id="send-code" class="primary" type="submit">تأیید کد</button>' +
    '<button id="resend-code" class="secondary" type="button" style="width:100%;margin-top:9px">ارسال دوبارهٔ کد</button></div></form>' +
    '<form id="password-form"><div id="password-step" hidden><div class="field"><label for="password">رمز تأیید دومرحله‌ای</label>' +
    '<input id="password" name="password" type="password" autocomplete="current-password" placeholder="رمز دومرحله‌ای" required></div>' +
    '<button id="send-password" class="primary" type="submit">تأیید و ساخت Session</button></div></form>' +
    '<div id="error" class="error" role="alert" hidden></div>' +
    '<div id="progress" class="progress" role="status" hidden></div>' +
    '<div id="session-result" hidden><div class="notice success">ورود موفق بود. Session سازگار با TimePulse ساخته شد.</div>' +
    '<p><b>نام متغیر دقیق:</b></p>' + secretRow("TELEGRAM_SESSION", "این نام باید دقیقاً همین باشد.", "") +
    '<div id="session-value" class="session"></div>' +
    '<button id="copy-session" class="primary" type="button">کپی Session</button>' +
    '<div class="notice">۱. مقدار بالا را کپی کن.<br>۲. در Cloudflare به <b>Settings → Variables and Secrets → Add → Secret</b> برو.<br>' +
    '۳. نام را <b>TELEGRAM_SESSION</b> و مقدار را Session بالا قرار بده.<br>' +
    '۴. Deploy بزن و این صفحه را تازه‌سازی کن. پس از تأیید Session، صفحهٔ وضعیت سالم نمایش داده می‌شود.</div></div>' +
    '<div class="notice warning">ورود از طریق اتصال امن به همین Worker انجام می‌شود. شماره، کد و رمز دومرحله‌ای فقط برای انجام ورود در حافظهٔ موقت پردازش می‌شوند و در دیتابیس یا لاگ ذخیره نمی‌شوند. Session نهایی فقط به همین مرورگر برگردانده می‌شود. در طول ورود، پنجره را نبند.</div>' +
    '<p class="muted">اگر اتصال تلگرام برقرار نشد، شبکهٔ خروجی Cloudflare را بررسی کن؛ VPN روی دستگاه تو مسیر خروجی Worker را تغییر نمی‌دهد.</p>';
}

function wasmMissingPanel() {
  return '<div class="eyebrow">01 / CLOUDFLARE WASM RESOURCE</div>' +
    '<h1>ماژول تلگرام بارگذاری نشده است</h1>' +
    '<p>کتابخانهٔ اتصال تلگرام برای رمزنگاری به یک ماژول WebAssembly نیاز دارد. فایل آن باید به‌عنوان Resource به همین Worker متصل شود.</p>' +
    '<div class="notice">۱. فایل <b dir="ltr">mtcute-simd.wasm</b> را از همین Release دانلود کن.<br>' +
    '۲. در Cloudflare وارد <b>Edit Code → Resources</b> شو.<br>' +
    '۳. یک Resource از نوع <b>WebAssembly</b> بساز و نام آن را دقیقاً <b dir="ltr">MTCUTE_WASM</b> قرار بده.<br>' +
    '۴. فایل <b dir="ltr">mtcute-simd.wasm</b> را بارگذاری کن، Save and Deploy بزن و این صفحه را تازه‌سازی کن.</div>' +
    '<div class="notice warning">MTCUTE_WASM یک Resource است، نه Secret یا متغیر متنی. نام آن باید دقیقاً با حروف بزرگ نوشته شود.</div>';
}

function invalidSessionPanel() {
  return '<div class="eyebrow">03 / SESSION INVALID</div>' +
    '<h1>Session تلگرام تأیید نشد</h1>' +
    '<p>Worker نتوانست با Session ثبت‌شده به اکانت تلگرام وصل شود. ممکن است Session اشتباه، منقضی یا از بخش Devices لغو شده باشد.</p>' +
    '<div class="notice warning">در Cloudflare وارد <b>Settings → Variables and Secrets</b> شو، Secret با نام <b>TELEGRAM_SESSION</b> را حذف کن و Deploy بزن. سپس صفحه را تازه‌سازی کن تا فرم ساخت Session دوباره نمایش داده شود.</div>';
}

function checkErrorPanel() {
  return '<div class="eyebrow">VERIFYING</div>' +
    '<h1>فعلاً ارتباط با تلگرام تأیید نشد</h1>' +
    '<p>متغیرها ثبت شده‌اند، اما Worker نتوانست اعتبار Session را از تلگرام بررسی کند. ممکن است ارتباط موقتاً قطع باشد.</p>' +
    '<div class="notice">چند لحظه بعد صفحه را تازه‌سازی کن. اگر مشکل ادامه داشت، لاگ‌های Worker را در Cloudflare بررسی کن.</div>' +
    '<button class="primary" type="button" onclick="location.reload()">بررسی دوباره</button>';
}

function healthyPanel() {
  return '<div class="healthy"><div class="healthy-mark">✓</div>' +
    '<div class="eyebrow">TIMEPULSE / HEALTHY</div><h1>همه‌چیز آماده است</h1>' +
    '<p>اتصال تلگرام و Session معتبر هستند. TimePulse آمادهٔ اجراست.</p>' +
    '<div class="notice success">اگر Cron Trigger را با عبارت <b dir="ltr">* * * * *</b> فعال کرده باشی، نام خانوادگی اکانت هر دقیقه با ساعت تهران به‌روزرسانی می‌شود.</div>' +
    '</div>';
}

export function getSetupState(env = {}) {
  const apiId = String(env.API_ID ?? "").trim();
  const apiHash = String(env.API_HASH ?? "").trim();
  const missing = [];

  if (!apiId) missing.push("API_ID");
  if (!apiHash) missing.push("API_HASH");
  if (missing.length) return { status: "missing", missing };

  const invalid = [];
  if (!/^[0-9]+$/.test(apiId) || !Number.isSafeInteger(Number(apiId)) || Number(apiId) <= 0) {
    invalid.push("API_ID");
  }
  if (!/^[a-f0-9]{32}$/i.test(apiHash)) invalid.push("API_HASH");
  if (invalid.length) return { status: "invalid", invalid };

  if (!String(env.TELEGRAM_SESSION ?? "").trim()) {
    return { status: "needs-session" };
  }

  return { status: "configured" };
}

export function renderSetupPage(state) {
  let panel;
  switch (state.status) {
    case "missing": panel = missingPanel(state); break;
    case "invalid": panel = invalidPanel(state); break;
    case "needs-session": panel = loginPanel(); break;
    case "wasm-missing": panel = wasmMissingPanel(); break;
    case "session-invalid": panel = invalidSessionPanel(); break;
    case "session-check-error": panel = checkErrorPanel(); break;
    case "active": panel = healthyPanel(); break;
    default: panel = '<h1>TimePulse</h1><p>وضعیت Worker مشخص نیست.</p>';
  }

  return SHELL
    .replace("<!--PANEL-->", panel)
    .replace("<!--CLIENT_SCRIPT-->", CLIENT_SCRIPT);
}
