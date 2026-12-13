import { TelegramClient, MemoryStorage } from "@mtcute/web";
import { getTehranTime, toFancyTime } from "./time.js";

const JSON_HEADERS = {
  "content-type": "application/json; charset=utf-8",
  "cache-control": "no-store"
};

function json(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: JSON_HEADERS });
}

function requiredSecret(env, name) {
  const value = env[name];
  if (value === undefined || value === null || String(value).trim() === "") {
    throw new Error(`Missing required secret: ${name}`);
  }
  return value;
}

function isFloodWait(error) {
  return /FLOOD_WAIT|FLOOD_PREMIUM_WAIT|FloodWait/i.test(
    `${error?.name ?? ""} ${error?.message ?? ""}`
  ) || Number.isFinite(error?.seconds);
}

async function updateLastName(env) {
  const apiId = Number(requiredSecret(env, "API_ID"));
  const apiHash = requiredSecret(env, "API_HASH");
  const session = requiredSecret(env, "TELEGRAM_SESSION");

  if (!Number.isSafeInteger(apiId) || apiId <= 0) {
    throw new Error("API_ID must be a positive integer");
  }

  const lastName = toFancyTime(getTehranTime());
  const client = new TelegramClient({
    apiId,
    apiHash,
    storage: new MemoryStorage(),
    logLevel: 1
  });

  try {
    await client.start({ session });
    const me = await client.getMe();

    if (me.lastName === lastName) {
      console.log(JSON.stringify({ event: "unchanged", lastName }));
      return { status: "unchanged", lastName };
    }

    // Only lastName is passed. First name and bio are deliberately untouched.
    await client.updateProfile({ lastName });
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
      await client.disconnect();
    } catch (disconnectError) {
      console.warn("Telegram disconnect warning:", disconnectError?.message ?? "unknown");
    }
  }
}

export default {
  async scheduled(_controller, env) {
    await updateLastName(env);
  },

  async fetch(request, env) {
    const url = new URL(request.url);

    if (request.method === "GET" && url.pathname === "/health") {
      return json({ ok: true, service: "TimePulse" });
    }

    if (request.method === "POST" && url.pathname === "/run") {
      const controlToken = env.CONTROL_TOKEN;
      if (!controlToken) {
        return json({ ok: false, error: "Manual execution is disabled" }, 404);
      }

      const authorization = request.headers.get("authorization") ?? "";
      if (authorization !== `Bearer ${controlToken}`) {
        return json({ ok: false, error: "Unauthorized" }, 401);
      }

      try {
        return json({ ok: true, ...(await updateLastName(env)) });
      } catch (error) {
        console.error("Manual run failed:", error?.message ?? "unknown error");
        return json({ ok: false, error: error?.message ?? "Unknown error" }, 502);
      }
    }

    return json({ ok: false, error: "Not found" }, 404);
  }
};
