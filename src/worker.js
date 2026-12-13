import { TelegramClient, MemoryStorage, WebCryptoProvider } from "@mtcute/web";
import { mtcuteWasmModulePromise } from "timepulse:mtcute-wasm";
import { getTehranTime, toFancyTime } from "./time.js";
import { getSetupState, renderSetupPage } from "./setup-page.js";
import { createAuthDiagnostic } from "./auth-diagnostics.js";

const JSON_HEADERS = {
  "content-type": "application/json; charset=utf-8",
  "cache-control": "no-store"
};

const HTML_HEADERS = {
  "content-type": "text/html; charset=utf-8",
  "cache-control": "no-store, no-cache, must-revalidate",
  "x-content-type-options": "nosniff",
  "x-frame-options": "DENY",
  "referrer-policy": "no-referrer",
  "x-robots-tag": "noindex, nofollow, noarchive",
  "content-security-policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self' wss:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
};

const AUTH_RATE_WINDOW_MS = 15 * 60 * 1000;
const AUTH_RATE_LIMIT = 4;
const authAttempts = new Map();

async function measureStage(stage, action) {
  const startedAt = performance.now();

  try {
    const result = await action();
    console.log(JSON.stringify({
      event: "timepulse_stage",
      stage,
      status: "ok",
      durationMs: Number((performance.now() - startedAt).toFixed(1))
    }));
    return result;
  } catch (error) {
    console.error(JSON.stringify({
      event: "timepulse_stage",
      stage,
      status: "error",
      durationMs: Number((performance.now() - startedAt).toFixed(1)),
      errorName: String(error?.name ?? "Error")
    }));
    throw error;
  }
}

function json(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: JSON_HEADERS });
}

function requiredSecret(env, name) {
  const value = env[name];
  if (value === undefined || value === null || String(value).trim() === "") {
    throw new Error("Missing required secret: " + name);
  }
  return String(value).trim();
}

async function createTelegramClient(env, logLevel = 0) {
  const wasmModule = await measureStage(
    "wasm_module_ready",
    () => mtcuteWasmModulePromise
  );
  const { apiId, apiHash } = await measureStage(
    "validate_telegram_config",
    () => {
      const apiId = Number(requiredSecret(env, "API_ID"));
      const apiHash = requiredSecret(env, "API_HASH");

      if (!Number.isSafeInteger(apiId) || apiId <= 0) {
        throw new Error("API_ID must be a positive integer");
      }
      if (!/^[a-f0-9]{32}$/i.test(apiHash)) {
        throw new Error("API_HASH must be 32 hexadecimal characters");
      }

      return { apiId, apiHash };
    }
  );

  return measureStage(
    "construct_telegram_client",
    () => new TelegramClient({
      apiId,
      apiHash,
      storage: new MemoryStorage(),
      updates: false,
      logLevel,
      crypto: new WebCryptoProvider({ wasmInput: wasmModule })
    })
  );
}

function isFloodWait(error) {
  const text = String(error?.name ?? "") + " " + String(error?.message ?? "");
  return /FLOOD_WAIT|FLOOD_PREMIUM_WAIT|FloodWait/i.test(text) ||
    Number.isFinite(error?.seconds);
}

function errorFingerprint(error) {
  return [
    error?.name ?? "",
    error?.code ?? "",
    error?.errorMessage ?? "",
    error?.message ?? ""
  ].join(" ").toUpperCase();
}

function authErrorMessage(error, stage) {
  const code = errorFingerprint(error);

  if (code.includes("API_ID_INVALID") || code.includes("API_HASH_INVALID") ||
      code.includes("API_ID_PUBLISHED_FLOOD")) {
    return "تلگرام API_ID یا API_HASH را رد کرد. مقدار هر دو Secret را از my.telegram.org/apps دوباره بررسی و در Cloudflare اصلاح کن.";
  }
  if (code.includes("PHONE_NUMBER_INVALID")) {
    return "شماره تلفن معتبر نیست. آن را با کد کشور وارد کن؛ مثلاً +98912xxxxxxx.";
  }
  if (code.includes("PHONE_NUMBER_BANNED")) {
    return "تلگرام این شماره را مسدود کرده است و ورود با آن ممکن نیست.";
  }
  if (code.includes("PHONE_CODE_INVALID")) {
    return "کد ورود اشتباه است. کد آخرین پیام تلگرام را دوباره وارد کن.";
  }
  if (code.includes("PHONE_CODE_EXPIRED")) {
    return "کد ورود منقضی شده است. گزینهٔ ارسال دوبارهٔ کد را بزن.";
  }
  if (code.includes("PASSWORD_HASH_INVALID")) {
    return "رمز دومرحله‌ای اشتباه است. دوباره واردش کن.";
  }
  if (code.includes("PHONE_CODE_FLOOD") || code.includes("FLOOD_WAIT")) {
    return "تلگرام موقتاً درخواست‌های ورود را محدود کرده است. تا پایان زمان محدودیت دوباره تلاش نکن.";
  }
  if (code.includes("SESSION_PASSWORD_NEEDED")) {
    return "این اکانت به رمز دومرحله‌ای نیاز دارد.";
  }
  if (stage === "phone") {
    return "Worker نتوانست درخواست کد را به تلگرام بفرستد. دسترسی خروجی Cloudflare به تلگرام یا مقدار API ID و API Hash را بررسی کن.";
  }
  if (stage === "password") {
    return "بررسی رمز دومرحله‌ای ناموفق بود. رمز را بررسی و دوباره وارد کن.";
  }
  return "تلگرام کد را نپذیرفت یا اتصال قطع شد. کد را بررسی کن؛ در صورت انقضا، کد تازه بگیر.";
}

async function updateLastName(env) {
  return measureStage("scheduled_total", async () => {
    const session = requiredSecret(env, "TELEGRAM_SESSION");
    const lastName = toFancyTime(getTehranTime());
    const client = await createTelegramClient(env, 1);

    try {
      const me = await measureStage(
        "mtproto_start",
        () => client.start({ session })
      );
      const unchanged = await measureStage(
        "profile_compare",
        () => me.lastName === lastName
      );

      if (unchanged) {
        console.log(JSON.stringify({ event: "unchanged", lastName }));
        return { status: "unchanged", lastName };
      }

      // Only lastName is passed. First name and bio are deliberately untouched.
      await measureStage(
        "profile_update",
        () => client.updateProfile({ lastName })
      );
      console.log(JSON.stringify({ event: "updated", lastName }));
      return { status: "updated", lastName };
    } catch (error) {
      if (isFloodWait(error)) {
        console.warn(JSON.stringify({
          event: "flood_wait",
          seconds: Number.isFinite(error?.seconds) ? error.seconds : null
        }));
      }
      throw error;
    } finally {
      try {
        await measureStage("telegram_disconnect", () => client.disconnect());
      } catch (disconnectError) {
        console.warn("Telegram disconnect warning:", disconnectError?.message ?? "unknown");
      }
    }
  });
}

async function verifyStoredSession(env) {
  let client;

  try {
    client = await createTelegramClient(env);
    await client.start({ session: requiredSecret(env, "TELEGRAM_SESSION") });
    return "active";
  } catch (error) {
    const code = errorFingerprint(error);
    if (/AUTH_KEY_UNREGISTERED|AUTH_KEY_INVALID|SESSION_REVOKED|SESSION_EXPIRED|USER_DEACTIVATED/.test(code)) {
      return "session-invalid";
    }
    return "session-check-error";
  } finally {
    if (client) {
      try {
        await client.destroy();
      } catch {
        // Nothing else to clean up.
      }
    }
  }
}

async function homeResponse(env) {
  const state = getSetupState(env);
  if (state.status === "configured") {
    state.status = await verifyStoredSession(env);
  }
  return new Response(renderSetupPage(state), { status: 200, headers: HTML_HEADERS });
}

function allowAuthAttempt(ip) {
  const now = Date.now();
  const cutoff = now - AUTH_RATE_WINDOW_MS;
  const recent = (authAttempts.get(ip) ?? []).filter((timestamp) => timestamp > cutoff);

  if (recent.length >= AUTH_RATE_LIMIT) return false;

  recent.push(now);
  authAttempts.set(ip, recent);

  if (authAttempts.size > 1000) {
    for (const [key, timestamps] of authAttempts) {
      if (!timestamps.some((timestamp) => timestamp > cutoff)) authAttempts.delete(key);
    }
  }

  return true;
}

function handleAuthSocket(request, env) {
  if (request.headers.get("Upgrade")?.toLowerCase() !== "websocket") {
    return new Response("WebSocket upgrade required", { status: 426 });
  }

  const requestUrl = new URL(request.url);
  const origin = request.headers.get("Origin");
  if (!origin || origin !== requestUrl.origin) {
    return new Response("Forbidden", { status: 403 });
  }

  const setup = getSetupState(env);
  if (setup.status !== "needs-session") {
    return json({ ok: false, error: "Session setup is not currently available" }, 409);
  }

  const ip = request.headers.get("CF-Connecting-IP") ?? "unknown";
  const pair = new WebSocketPair();
  const [clientSocket, serverSocket] = Object.values(pair);

  const state = {
    client: null,
    phone: "",
    phoneCodeHash: "",
    step: "phone",
    codeAttempts: 0,
    passwordAttempts: 0,
    completed: false,
    chain: Promise.resolve(),
    cleanupPromise: null
  };

  function send(data) {
    if (serverSocket.readyState === 1) {
      try {
        serverSocket.send(JSON.stringify(data));
      } catch {
        // The peer may have disconnected.
      }
    }
  }

  function cleanup() {
    if (!state.cleanupPromise) {
      state.cleanupPromise = (async () => {
        if (state.client) {
          const client = state.client;
          state.client = null;
          try {
            await client.destroy();
          } catch {
            // The client may already be disconnected.
          }
        }
      })();
    }
    return state.cleanupPromise;
  }

  async function finishLogin(user) {
    if (user?.isBot) {
      throw new Error("Only personal Telegram accounts are supported");
    }

    const session = await state.client.exportSession();
    state.completed = true;

    send({
      type: "session_ready",
      session
    });

    await cleanup();
    try {
      serverSocket.close(1000, "Session created");
    } catch {
      // The session has already been sent to the browser.
    }
  }

  async function processMessage(raw) {
    if (typeof raw !== "string" || raw.length > 4096) {
      throw new Error("Invalid request");
    }

    let message;
    try {
      message = JSON.parse(raw);
    } catch {
      throw new Error("Invalid request");
    }

    if (!message || typeof message !== "object" || typeof message.type !== "string") {
      throw new Error("Invalid request");
    }

    if (message.type === "keepalive") {
      send({ type: "pong" });
      return;
    }

    if (message.type === "phone") {
      if (state.step !== "phone" || state.client) throw new Error("Invalid login state");
      if (!allowAuthAttempt(ip)) {
        send({
          type: "auth_error",
          stage: "phone",
          message: "درخواست‌های ورود از این اتصال بیش از حد بوده است. ۱۵ دقیقه بعد دوباره تلاش کن."
        });
        return;
      }

      const phone = String(message.phone ?? "").trim();
      if (!/^\+?[0-9][0-9\s()-]{6,24}$/.test(phone)) {
        throw new Error("Invalid phone number");
      }

      state.phone = phone;
      let sent;
      try {
        state.client = await createTelegramClient(env);
        sent = await state.client.sendCode({ phone });
      } catch (error) {
        console.error(JSON.stringify({
          ...createAuthDiagnostic("send_code", error, [
            phone,
            env.API_HASH,
            env.TELEGRAM_SESSION
          ]),
          transport: "mtcute-websocket",
          api_credentials_format_validated: true
        }));
        throw error;
      }
      if (!sent || !sent.phoneCodeHash) {
        throw new Error("Telegram did not return a confirmation code");
      }

      state.phoneCodeHash = sent.phoneCodeHash;
      state.step = "code";
      send({
        type: "code_sent",
        text: "کد ورود از طرف تلگرام ارسال شد. پیام‌های تلگرام را بررسی کن."
      });
      return;
    }

    if (message.type === "resend") {
      if (state.step !== "code" || !state.client || !state.phoneCodeHash) {
        throw new Error("Invalid login state");
      }

      const sent = await state.client.resendCode({
        phone: state.phone,
        phoneCodeHash: state.phoneCodeHash
      });
      state.phoneCodeHash = sent.phoneCodeHash;
      send({
        type: "code_sent",
        text: "درخواست ارسال مجدد ثبت شد. کد تازه را در تلگرام بررسی کن."
      });
      return;
    }

    if (message.type === "code") {
      if (state.step !== "code" || !state.client || !state.phoneCodeHash) {
        throw new Error("Invalid login state");
      }

      const code = String(message.code ?? "").replace(/\s+/g, "");
      if (!/^[0-9]{3,10}$/.test(code)) {
        throw new Error("Invalid confirmation code");
      }

      try {
        const user = await state.client.signIn({
          phone: state.phone,
          phoneCodeHash: state.phoneCodeHash,
          phoneCode: code
        });
        await finishLogin(user);
      } catch (error) {
        if (errorFingerprint(error).includes("SESSION_PASSWORD_NEEDED")) {
          state.step = "password";
          send({ type: "password_required" });
          return;
        }
        state.codeAttempts += 1;
        if (state.codeAttempts >= 5) {
          send({
            type: "auth_error",
            stage: "phone",
            message: "تعداد تلاش‌های ناموفق زیاد شد. برای امنیت، فرایند ورود بسته شد؛ کمی بعد دوباره شروع کن."
          });
          await cleanup();
          try { serverSocket.close(4003, "Too many invalid codes"); } catch {}
          return;
        }
        throw error;
      }
      return;
    }

    if (message.type === "password") {
      if (state.step !== "password" || !state.client) throw new Error("Invalid login state");

      const password = String(message.password ?? "");
      if (!password || password.length > 512) throw new Error("Invalid password");

      try {
        const user = await state.client.checkPassword(password);
        await finishLogin(user);
      } catch (error) {
        state.passwordAttempts += 1;
        if (state.passwordAttempts >= 5) {
          send({
            type: "auth_error",
            stage: "phone",
            message: "تعداد تلاش‌های ناموفق رمز زیاد شد. برای امنیت، ورود بسته شد؛ کمی بعد دوباره شروع کن."
          });
          await cleanup();
          try { serverSocket.close(4003, "Too many password attempts"); } catch {}
          return;
        }
        throw error;
      }
      return;
    }

    throw new Error("Unsupported request");
  }

  serverSocket.accept();

  serverSocket.addEventListener("message", (event) => {
    state.chain = state.chain
      .then(() => processMessage(event.data))
      .catch(async (error) => {
        if (state.completed) return;
        const stage = state.step;
        if (stage === "phone" && state.client) {
          await cleanup();
          state.phone = "";
          state.phoneCodeHash = "";
        }
        send({
          type: "auth_error",
          stage,
          message: authErrorMessage(error, stage)
        });
      });
  });

  serverSocket.addEventListener("close", () => {
    void cleanup();
  });

  serverSocket.addEventListener("error", () => {
    void cleanup();
  });

  return new Response(null, {
    status: 101,
    webSocket: clientSocket
  });
}

export default {
  async scheduled(_controller, env) {
    await updateLastName(env);
  },

  async fetch(request, env) {
    const url = new URL(request.url);

    if (request.method === "GET" && url.pathname === "/") {
      return homeResponse(env);
    }

    if (request.method === "GET" && url.pathname === "/health") {
      const status = getSetupState(env);
      const wasmReady = await mtcuteWasmModulePromise.then(() => true, () => false);
      return json({
        ok: true,
        service: "TimePulse",
        configured: status.status === "configured" && wasmReady,
        wasmReady
      });
    }

    if (request.method === "GET" && url.pathname === "/auth") {
      return handleAuthSocket(request, env);
    }

    if (request.method === "POST" && url.pathname === "/run") {
      const controlToken = env.CONTROL_TOKEN;
      if (!controlToken) {
        return json({ ok: false, error: "Manual execution is disabled" }, 404);
      }

      const authorization = request.headers.get("authorization") ?? "";
      if (authorization !== "Bearer " + controlToken) {
        return json({ ok: false, error: "Unauthorized" }, 401);
      }

      try {
        return json({ ok: true, ...(await updateLastName(env)) });
      } catch (error) {
        console.error("Manual run failed:", error?.message ?? "unknown error");
        return json({ ok: false, error: error?.message ?? "Unknown error" }, 502);
      }
    }

    if (request.method === "GET" && url.pathname === "/favicon.ico") {
      return new Response(null, { status: 204 });
    }

    return json({ ok: false, error: "Not found" }, 404);
  }
};
